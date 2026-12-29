"""
Load test: N concurrent logged-in users loading the jobs board.

    docker compose exec api python loadtest/load_test.py

Every user has their own token, and sends the next request as
soon as the previous one is answered, so N requests are always in flight.
--think adds a pause between a user's requests, as a real reader would.

Exits with 1 if the mean response time is not under --target seconds, or if
any request fails.
"""
import argparse
import asyncio
import os
import random
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx
from jose import jwt

DOMAINS = ["frontend", "backend", "fullstack", "qa", "data"]
SCOPES = ["full_time", "part_time", "internship"]
LOCATIONS = ["תל אביב", "ירושלים", "חיפה"]


def board_request() -> tuple[str, dict]:
    """A mix of what people do on the board: browse, page, filter, search."""
    r = random.random()
    if r < 0.40:
        return "first page", {"page": 1}
    if r < 0.60:
        return "other page", {"page": random.randint(2, 200)}
    if r < 0.90:
        return "filters", {"domain": random.choice(DOMAINS), "scope": random.choice(SCOPES),
                           "location": random.choice(LOCATIONS)}
    return "search", {"search": random.choice(["React", "Backend", "Company 12", "Analyst"])}


async def user(n: int, args, stop_at: float, samples: list, errors: list):
    # A client per user, like a browser each. One client for everybody would
    # scan all 500 connections on every request and slow down the measurement.
    # verify=False: the target is plain http, and loading certificates is slow.
    # keepalive_expiry: uvicorn closes idle connections after 5 s; dropping them
    # earlier avoids sending a request on one that is just being closed.
    async with httpx.AsyncClient(base_url=args.url, timeout=30, trust_env=False, verify=False,
                                 limits=httpx.Limits(keepalive_expiry=3)) as client:
        await browse(n, client, args, stop_at, samples, errors)


async def browse(n: int, client, args, stop_at: float, samples: list, errors: list):
    token = jwt.encode(
        {"sub": f"00000000-0000-0000-0000-{n:012d}", "role": "junior",
         "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        os.environ["JWT_SECRET"], algorithm="HS256")
    headers = {"Authorization": f"Bearer {token}"}
    await asyncio.sleep(random.random())          # users arrive within one second
    while time.perf_counter() < stop_at:
        kind, params = board_request()
        started = time.perf_counter()
        try:
            res = await client.get("/api/jobs", params=params, headers=headers)
            took = time.perf_counter() - started
            if res.status_code != 200:
                errors.append(f"HTTP {res.status_code}: {res.text[:120]}")
            elif len(res.json()["jobs"]) > 20:
                errors.append("more than 20 jobs in one page")
            else:
                samples.append((kind, took))
        except httpx.HTTPError as e:
            errors.append(repr(e))
        if args.think:
            await asyncio.sleep(random.uniform(0.5, 1.5) * args.think)


async def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--users", type=int, default=500)
    p.add_argument("--seconds", type=float, default=20)
    p.add_argument("--think", type=float, default=0, help="mean pause between requests")
    p.add_argument("--target", type=float, default=1.5)
    args = p.parse_args()

    samples, errors = [], []
    started = time.perf_counter()
    await asyncio.gather(*(user(n, args, started + args.seconds, samples, errors)
                           for n in range(1, args.users + 1)))
    elapsed = time.perf_counter() - started

    print(f"{args.users} concurrent users, think {args.think}s, {elapsed:.0f}s: "
          f"{len(samples)} ok, {len(errors)} failed, {len(samples) / elapsed:.0f} req/s")
    for e in sorted(set(errors))[:5]:
        print("  error:", e)
    if not samples:
        return 1

    def line(name, values):
        values = sorted(values)
        print(f"  {name:<11} n={len(values):<6} mean={statistics.mean(values):.2f}s  "
              f"p95={values[int(len(values) * .95)]:.2f}s  max={values[-1]:.2f}s")

    for kind in sorted({k for k, _ in samples}):
        line(kind, [t for k, t in samples if k == kind])
    line("ALL", [t for _, t in samples])

    mean = statistics.mean(t for _, t in samples)
    ok = mean < args.target and not errors
    print(f"{'PASS' if ok else 'FAIL'}: mean {mean:.2f}s, target under {args.target}s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
