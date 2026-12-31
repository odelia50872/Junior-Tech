"""
job_extractor.py
~~~~~~~~~~~~~~~~
Task #58 – LLM-based job requirement extraction from a URL.

This module is responsible for:
  1. Custom exception hierarchy.
  2. The Pydantic output model (JobDetails).
  3. Building the Gemini prompt.
  4. Fetching and cleaning HTML from a URL.
  5. Calling the Gemini REST API and returning raw response text.
  6. Orchestrating the full pipeline: URL → JobDetails.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Optional

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, ValidationError as PydanticValidationError


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class ExtractionError(Exception):
    """Base class for all job-extraction errors."""


class ScrapingError(ExtractionError):
    """
    Raised when the target URL cannot be fetched.

    Attributes
    ----------
    url        : the URL that was attempted.
    status_code: HTTP status returned by the server, or None on network error.
    """

    def __init__(self, url: str, status_code: Optional[int] = None, detail: str = ""):
        self.url = url
        self.status_code = status_code
        self.detail = detail
        msg = f"Could not fetch '{url}'"
        if status_code:
            msg += f" (HTTP {status_code})"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


class InsufficientContentError(ExtractionError):
    """
    Raised when the scext is too short to be a real job posting.
    Prevents wasting Gemini quota on essentially empty pages.

    Attributes
    ----------
    char_count: number of characters actually found.
    minimum   : the minimum we require.
    """

    MIN_CHARS = 200

    def __init__(self, char_count: int):
        self.char_count = char_count
        self.minimum = self.MIN_CHARS
        super().__init__(
            f"Page text is too short ({char_count} chars; minimum {self.MIN_CHARS}). "
            "This does not look like a job posting."
        )


class LLMError(ExtractionError):
    """
    Raised when the Gemini API returns an unexpected HTTP status or an
    empty / malformed response body.

    Attributes
    ----------
    status_code: HTTP status from Gemini, or None if a network error occurred.
    """

    def __init__(self, status_code: Optional[int] = None, detail: str = ""):
        self.status_code = status_code
        self.detail = detail
        msg = "Gemini API error"
        if status_code:
            msg += f" (HTTP {status_code})"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


class ParseError(ExtractionError):
    """
    Raised when the LLM response cannot be parsed as valid JSON after all
    cleanup attempts.

    Attributes
    ----------
    raw_response: the string that failed to parse (truncated for safety).
    """

    def __init__(self, raw_response: str):
        # Keep at most 500 chars to avoid huge log lines.
        self.raw_response = raw_response[:500]
        super().__init__(
            f"LLM response is not valid JSON. First 500 chars: {self.raw_response!r}"
        )


class ValidationError(ExtractionError):
    """
    Raised when the parsed JSON is missing one or more required fields.

    Attributes
    ----------
    missing_fields: list of field names that were absent or null.
    """

    def __init__(self, missing_fields: list[str]):
        self.missing_fields = missing_fields
        super().__init__(
            f"LLM response is missing required fields: {', '.join(missing_fields)}"
        )


# ---------------------------------------------------------------------------
# Output model
# ---------------------------------------------------------------------------

class JobDetails(BaseModel):
    """
    Structured representation of a job posting.

    Required fields must be present and non-null in the LLM response.
    Optional fields default to None when the information is absent.
    """

    # --- Required ---
    title: str
    """Job title, kept in the original language of the posting."""

    company: str
    """Company or organisation name."""

    location: str
    """City, country, or 'Remote'."""

    job_type: str
    """e.g. 'Full-time', 'Part-time', 'Freelance', 'Internship'."""

    experience_required: Optional[str] = None
    """e.g. '0–2 years', 'No experience required', 'Student'. None if not stated."""

    description_summary: str
    """
    2–3 sentence summary of the role, written in Hebrew regardless of the
    original posting language.
    """

    requirements: list[str]
    """Hard requirements / must-have skills (non-empty list)."""

    nice_to_have: list[str]
    """Preferred but not mandatory skills. Empty list if none mentioned."""

    # --- Optional ---
    salary_range: Optional[str] = None
    """e.g. '15,000–20,000 ₪' or '$80k–$100k'. None if not stated."""

    application_deadline: Optional[str] = None
    """ISO-8601 date string if mentioned, otherwise None."""

    contact_email: Optional[str] = None
    """Recruiter / HR e-mail if present in the posting."""


# Fields that must appear in the LLM response (non-null).
REQUIRED_FIELDS: list[str] = [
    "title",
    "company",
    "location",
    "job_type",
    "description_summary",
    "requirements",
    "nice_to_have",
]


# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------

_SYSTEM_INSTRUCTION = """\
You are a precise job-posting parser that outputs structured JSON in Hebrew.
Your task is to extract structured information from raw job-posting text.

Language rules — apply these to every field:
- Write the following fields in NATURAL, CONCISE HEBREW, even when the \
source posting is in English:
    description_summary, requirements, nice_to_have, location, job_type, \
experience_required.
- Keep the following in their ORIGINAL LANGUAGE (do not translate):
    title, company.
  Also keep in their original language inside any Hebrew text: programming \
languages, tools, libraries, frameworks, file formats, academic degrees, \
and technical acronyms (e.g. Python, Perl, TCL, SQL, C++, .NET, React, \
DFT, ATPG, ASIC, HW, FW, SW, B.Sc., M.Sc., API, CI/CD, AWS, GCP, Azure).
- Do NOT invent information that is not present in the posting.
- Use Hebrew letters and standard English/ASCII characters ONLY — never insert characters from any other script (such as Thai, Cyrillic, Arabic, or Chinese).
- For the words "firmware", "hardware", "software" (and their abbreviations \
FW, HW, SW): keep them in English (e.g. "FW engineer") OR use the exact \
Hebrew word "קושחה" for firmware — never transliterate (do NOT write \
"פירמוור", "הארדוור", "סופטוור" or any phonetic approximation).

Format rules:
- Reply with valid JSON ONLY — no markdown, no code fences, no explanation.
- Do not add fields that are not listed below.
- If a field value cannot be found, use null for strings or [] for lists.
- All text fields must be clean, concise plain text (no HTML, no extra \
whitespace).\
"""

_FIELD_SPEC = """\
Extract exactly these fields:
  - title               (string) – job title, in its original language
  - company             (string) – company name, in its original language
  - location            (string) – city / country / "מרחוק" — write in Hebrew
  - job_type            (string) – e.g. "משרה מלאה", "חלקית", "סטאז'" — write in Hebrew
  - experience_required (string | null) – e.g. "0–2 שנים", "ללא ניסיון נדרש", null if not stated — write in Hebrew
  - description_summary (string) – 2-3 sentence summary written in Hebrew
  - requirements        (array of strings) – hard must-have skills, each item written in Hebrew (keep tool/language names in English)
  - nice_to_have        (array of strings) – preferred but not mandatory skills, each item written in Hebrew (keep tool/language names in English)
  - salary_range        (string | null) – as it appears in the posting, or null
  - application_deadline(string | null) – ISO-8601 date if available, or null
  - contact_email       (string | null) – as it appears in the posting, or null\
"""


def build_prompt(job_text: str) -> dict:
    """
    Returns the request body dict (contents + generationConfig) ready to be
    sent to the Gemini REST endpoint.

    Parameters
    ----------
    job_text : cleaned plain-text body of the job posting page.

    Returns
    -------
    dict suitable for json.dumps() and passing as the POST body to Gemini.
    """
    user_message = (
        f"{_FIELD_SPEC}\n\n"
        "Job posting text:\n"
        "---\n"
        f"{job_text}\n"
        "---"
    )

    return {
        "system_instruction": {
            "parts": [{"text": _SYSTEM_INSTRUCTION}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user_message}]
            }
        ],
        "generationConfig": {
            # Ask Gemini to return JSON directly — avoids markdown wrapping.
            "responseMimeType": "application/json",
            "temperature": 0.0,   # deterministic output for structured JSON extraction
            "maxOutputTokens": 1024,
        },
    }


# ---------------------------------------------------------------------------
# HTML fetching and cleaning
# ---------------------------------------------------------------------------

# Tags whose entire subtree we discard before extracting text.
_NOISE_TAGS = [
    "script", "style", "noscript", "header", "footer",
    "nav", "aside", "form", "iframe", "svg", "img",
    "button", "input", "select", "textarea", "meta", "link",
]

# Maximum characters we pass to the LLM (keep cost and latency in check).
_MAX_TEXT_CHARS = 8_000

# httpx timeout: connect 10 s, read 20 s.
_SCRAPE_TIMEOUT = httpx.Timeout(connect=10.0, read=20.0, write=5.0, pool=5.0)


def fetch_and_clean(url: str) -> str:
    """
    Downloads the page at *url*, strips HTML noise, and returns plain text.

    Steps
    -----
    1. GET the URL with a browser-like User-Agent (some job boards block bots).
    2. Raise ``ScrapingError`` on HTTP errors or network failures.
    3. Remove noise tags (scripts, navbars, etc.) with BeautifulSoup.
    4. Collapse whitespace and normalise Unicode.
    5. Raise ``InsufficientContentError`` if the result is too short.
    6. Truncate to ``_MAX_TEXT_CHARS`` to cap LLM input size.

    Parameters
    ----------
    url : the job-posting URL supplied by the user.

    Returns
    -------
    Clean plain-text string, ready to be inserted into the prompt.
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "he,en;q=0.9",
    }

    try:
        response = httpx.get(url, headers=headers, timeout=_SCRAPE_TIMEOUT, follow_redirects=True)
    except httpx.TimeoutException as exc:
        raise ScrapingError(url, detail=f"Request timed out: {exc}") from exc
    except httpx.RequestError as exc:
        raise ScrapingError(url, detail=f"Network error: {exc}") from exc

    if response.status_code != 200:
        raise ScrapingError(url, status_code=response.status_code)

    # --- Parse HTML ---
    soup = BeautifulSoup(response.text, "html.parser")

    # Remove noise subtrees in-place.
    for tag in soup.find_all(_NOISE_TAGS):
        tag.decompose()

    # Extract visible text.
    raw_text: str = soup.get_text(separator="\n")

    # --- Normalise ---
    # 1. Unicode NFKC: normalises different space characters, ligatures, etc.
    raw_text = unicodedata.normalize("NFKC", raw_text)
    # 2. Collapse runs of whitespace / blank lines to single newline.
    raw_text = re.sub(r"[ \t]+", " ", raw_text)
    raw_text = re.sub(r"\n{3,}", "\n\n", raw_text)
    raw_text = raw_text.strip()

    if len(raw_text) < InsufficientContentError.MIN_CHARS:
        raise InsufficientContentError(len(raw_text))

    # Truncate to keep LLM input bounded.
    return raw_text[:_MAX_TEXT_CHARS]


# ---------------------------------------------------------------------------
# Gemini API call
# ---------------------------------------------------------------------------

# Gemini model to use for extraction.
_GEMINI_MODEL = "gemini-3.5-flash-lite"

# REST endpoint template — key is appended as a query parameter.
_GEMINI_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "{model}:generateContent?key={api_key}"
)

# Separate timeout for the LLM call (network can be slow on first token).
_LLM_TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=5.0)


def call_gemini(prompt_body: dict) -> str:
    """
    POSTs *prompt_body* to the Gemini generateContent REST endpoint and
    returns the raw text of the first candidate's first part.

    Parameters
    ----------
    prompt_body : dict produced by :func:`build_prompt`.

    Returns
    -------
    str – the text content returned by Gemini (expected to be JSON).

    Raises
    ------
    LLMError
        - If ``GEMINI_API_KEY`` is not set in the environment.
        - If Gemini responds with any non-200 HTTP status.
        - If the response body is missing the expected candidates structure.
        - On network timeout or connection failure.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise LLMError(
            detail="GEMINI_API_KEY is not set. Add it to your .env file."
        )

    url = _GEMINI_URL_TEMPLATE.format(model=_GEMINI_MODEL, api_key=api_key)

    try:
        response = httpx.post(
            url,
            json=prompt_body,
            timeout=_LLM_TIMEOUT,
        )
    except httpx.TimeoutException as exc:
        raise LLMError(detail=f"Request to Gemini timed out: {exc}") from exc
    except httpx.RequestError as exc:
        raise LLMError(detail=f"Network error reaching Gemini: {exc}") from exc

    if response.status_code == 401 or response.status_code == 403:
        raise LLMError(
            status_code=response.status_code,
            detail="Invalid or unauthorised API key. Check GEMINI_API_KEY.",
        )
    if response.status_code == 429:
        raise LLMError(
            status_code=429,
            detail="Gemini rate limit reached. Wait a moment and try again.",
        )
    if response.status_code != 200:
        # Include the first 300 chars of the body for diagnosability.
        snippet = response.text[:300]
        raise LLMError(
            status_code=response.status_code,
            detail=f"Unexpected response: {snippet}",
        )

    # --- Extract text from response structure ---
    # Expected shape:
    # { "candidates": [ { "content": { "parts": [ { "text": "..." } ] } } ] }
    try:
        data = response.json()
        text: str = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError) as exc:
        snippet = response.text[:300]
        raise LLMError(
            status_code=200,
            detail=f"Unexpected response structure ({exc}): {snippet}",
        ) from exc

    if not text or not text.strip():
        raise LLMError(status_code=200, detail="Gemini returned an empty response.")

    return text.strip()


# ---------------------------------------------------------------------------
# Full extraction pipeline
# ---------------------------------------------------------------------------

# Regex that matches any character from scripts that must never appear in the
# LLM output: Thai, Cyrillic, Arabic, CJK Unified Ideographs.
_FOREIGN_SCRIPT_RE = re.compile(
    r"[\u0E00-\u0E7F"   # Thai
    r"\u0400-\u04FF"    # Cyrillic
    r"\u0600-\u06FF"    # Arabic
    r"\u4E00-\u9FFF]"   # CJK Unified Ideographs
)


def _contains_foreign_scripts(text: str) -> bool:
    """Return True if *text* contains a character from a disallowed script."""
    return bool(_FOREIGN_SCRIPT_RE.search(text))


def extract_job_details(url: str) -> JobDetails:
    """
    End-to-end pipeline: URL → structured :class:`JobDetails`.

    Steps
    -----
    1. ``fetch_and_clean(url)``  – scrape and clean the job page.
    2. ``build_prompt(text)``    – assemble the Gemini request body.
    3. ``call_gemini(body)``     – call the LLM, get raw text back.
       If the response contains characters from a disallowed script (Thai,
       Cyrillic, Arabic, CJK), one automatic retry is performed before
       raising :exc:`ParseError`.
    4. ``json.loads(text)``      – parse JSON; raise :exc:`ParseError` on failure.
    5. Check required fields     – raise :exc:`ValidationError` if any are missing.
    6. ``JobDetails(**data)``    – validate types with Pydantic.

    Parameters
    ----------
    url : publicly accessible URL of a job posting.

    Returns
    -------
    :class:`JobDetails` – fully validated structured job data.

    Raises
    ------
    ScrapingError
        The page could not be fetched.
    InsufficientContentError
        The page has too little text to be a real job posting.
    LLMError
        The Gemini API call failed.
    ParseError
        The LLM response is not valid JSON, or contained foreign-script
        characters on both the first attempt and the retry.
    ValidationError
        Required fields are missing or null in the parsed JSON.
    """
    # Step 1 – scrape (raises ScrapingError / InsufficientContentError).
    job_text = fetch_and_clean(url)

    # Step 2 – build prompt.
    prompt_body = build_prompt(job_text)

    # Step 3 – call LLM (raises LLMError).
    # If the response contains characters from a disallowed script, retry once.
    raw_text = call_gemini(prompt_body)
    if _contains_foreign_scripts(raw_text):
        raw_text = call_gemini(prompt_body)
        if _contains_foreign_scripts(raw_text):
            raise ParseError(
                raw_text + "  [foreign-script characters detected after retry]"
            )

    # Step 4 – parse JSON.
    # Gemini with responseMimeType="application/json" should return clean JSON,
    # but we apply a defensive regex strip for stray code-fence markers just in
    # case an older model version or a network proxy adds them.
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw_text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    try:
        data: dict = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ParseError(cleaned) from exc

    # Step 5 – check required fields are present and not null.
    missing = [
        field for field in REQUIRED_FIELDS
        if data.get(field) is None or data.get(field) == ""
    ]
    if missing:
        raise ValidationError(missing)

    # Step 6 – validate types with Pydantic.
    # Wrap Pydantic's own ValidationError so callers only need to handle ours.
    try:
        return JobDetails(**data)
    except PydanticValidationError as exc:
        # Surface which fields Pydantic rejected.
        bad_fields = [str(e["loc"][0]) for e in exc.errors() if e.get("loc")]
        raise ValidationError(bad_fields) from exc
