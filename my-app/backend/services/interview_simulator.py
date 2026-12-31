"""
interview_simulator.py
~~~~~~~~~~~~~~~~~~~~~~
Tasks #75/#76 – AI Interview Simulator service (US 4.1.1 / US 4.1.2).

Stateless two-call Gemini flow:
  1. generate_tailored_questions / generate_general_questions  → 5 questions
  2. generate_interview_feedback                               → structured feedback

call_gemini and LLMError are imported from services.job_extractor so unit
tests can mock services.interview_simulator.call_gemini without touching the
extractor.  _contains_foreign_scripts is a private implementation detail of
job_extractor and is intentionally NOT imported; a local equivalent is defined
here using the same regex so the boundary stays clean.
"""

from __future__ import annotations

import json
import random
import re
from typing import Literal, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError as PydanticValidationError, field_validator

from services.job_extractor import call_gemini, LLMError  # noqa: F401


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class InterviewError(Exception):
    """Base class for all interview-simulator errors."""


class InterviewParseError(InterviewError):
    """
    Raised when the LLM response cannot be parsed as valid JSON, or when
    disallowed foreign-script characters persist after a retry.
    """


class InterviewValidationError(InterviewError):
    """
    Raised when the parsed JSON does not match the expected schema
    (wrong question count, empty required fields, etc.).
    """


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ALLOWED_DOMAINS: tuple[str, ...] = ("Frontend", "Backend", "QA", "Fullstack")
QUESTION_COUNT: int = 5
MAX_CONTEXT_CHARS: int = 6000
MAX_ANSWER_CHARS: int = 2000

# Temperature values — kept as named constants to avoid magic numbers.
# _TEMPERATURE_QUESTIONS is set to 0.75: high enough to produce varied
# question phrasing and subtopic selection across repeated calls while still
# low enough that Gemini reliably returns valid JSON (hallucination risk
# rises steeply above ~0.9 for structured output).
_TEMPERATURE_QUESTIONS: float = 0.75
_TEMPERATURE_FEEDBACK: float = 0.2
_MAX_OUTPUT_TOKENS: int = 2048

# ---------------------------------------------------------------------------
# Domain subtopics for general interview question variety
# ---------------------------------------------------------------------------

# Used by generate_general_questions() to randomly sample concrete subtopics
# per call so that repeated general interviews surface different questions.
# Each domain has 10–12 junior-level technical subtopics.
# BEHAVIORAL_THEMES is shared across all domains.

GENERAL_SUBTOPICS: dict[str, list[str]] = {
    "Frontend": [
        "HTML semantics and accessibility (ARIA)",
        "CSS layout: Flexbox and Grid",
        "JavaScript event loop and asynchronous code (Promises, async/await)",
        "React component lifecycle and hooks (useState, useEffect)",
        "State management basics (Context API, Redux concepts)",
        "REST API consumption and fetch/axios",
        "Browser rendering and the DOM",
        "Responsive design and media queries",
        "Web performance basics (lazy loading, code splitting)",
        "Version control with Git (branching, merge conflicts)",
        "Unit testing with Jest and React Testing Library",
        "TypeScript fundamentals for React",
    ],
    "Backend": [
        "RESTful API design and HTTP methods",
        "SQL queries: JOINs, aggregations, and indexes",
        "Authentication and authorisation (JWT, sessions)",
        "Object-Relational Mapping (ORM) basics",
        "Database transactions and ACID properties",
        "Asynchronous programming (async/await, task queues)",
        "Error handling and logging best practices",
        "Docker basics: images, containers, and Compose",
        "Environment configuration and secrets management",
        "Unit testing and mocking in Python/Node.js",
        "Big-O complexity and common algorithm patterns",
        "Caching strategies (in-memory, Redis basics)",
    ],
    "QA": [
        "Test pyramid: unit, integration, and end-to-end tests",
        "Writing effective test cases and test plans",
        "Selenium / Playwright for browser automation",
        "API testing with Postman or REST Assured",
        "Bug lifecycle and defect tracking (Jira)",
        "Regression testing and smoke testing",
        "Boundary value analysis and equivalence partitioning",
        "CI/CD pipeline integration for automated tests",
        "Performance testing concepts (load, stress)",
        "Mobile testing basics (Android/iOS emulators)",
        "Test data management and environment setup",
        "Accessibility testing tools and WCAG guidelines",
    ],
    "Fullstack": [
        "HTTP request/response cycle and status codes",
        "React component design and hooks",
        "RESTful API design and JSON contracts",
        "SQL vs NoSQL trade-offs",
        "Authentication flow: JWT end-to-end",
        "Git branching strategies (feature branches, PRs)",
        "Docker basics for local development",
        "State management on the frontend",
        "Database schema design for a simple feature",
        "Debugging across the stack (browser DevTools + server logs)",
        "Writing testable code: separation of concerns",
        "Deployment basics (environment variables, build pipelines)",
    ],
}

# Behavioral focus themes shared across all domains.
_BEHAVIORAL_THEMES: list[str] = [
    "debugging a hard-to-reproduce bug under time pressure",
    "collaborating on a code review (giving and receiving feedback)",
    "learning a completely new tool or framework quickly",
    "handling unclear or changing requirements mid-task",
    "prioritising multiple tasks when deadlines conflict",
    "working in a team where communication broke down",
    "asking for help vs. solving a problem independently",
    "recovering from a mistake that reached production",
]

# Regex matching scripts that must never appear in LLM output.
# Identical coverage to job_extractor._FOREIGN_SCRIPT_RE; defined locally to
# avoid importing a private symbol across module boundaries.
_FOREIGN_SCRIPT_RE: re.Pattern[str] = re.compile(
    r"[\u0E00-\u0E7F"   # Thai
    r"\u0400-\u04FF"    # Cyrillic
    r"\u0600-\u06FF"    # Arabic
    r"\u4E00-\u9FFF]"   # CJK Unified Ideographs
)


def _contains_foreign_scripts(text: str) -> bool:
    """Return True if *text* contains a character from a disallowed script."""
    return bool(_FOREIGN_SCRIPT_RE.search(text))


# ---------------------------------------------------------------------------
# Pydantic output models
# ---------------------------------------------------------------------------

class InterviewQuestion(BaseModel):
    id: int
    text: str
    type: Literal["technical", "behavioral"]

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: int) -> int:
        if v < 1 or v > QUESTION_COUNT:
            raise ValueError(f"id must be between 1 and {QUESTION_COUNT}")
        return v

    @field_validator("text")
    @classmethod
    def validate_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("text must not be empty")
        return v


class InterviewFeedback(BaseModel):
    strengths: list[str]
    improvements: list[str]
    topics_to_review: list[str]

    @field_validator("strengths", "improvements", "topics_to_review")
    @classmethod
    def validate_non_empty_list(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("list must not be empty")
        return v


# ---------------------------------------------------------------------------
# Language rules — single source of truth for all prompts
# ---------------------------------------------------------------------------

_LANGUAGE_RULES: str = """\
Language rules:
- Write all output in natural, concise Hebrew.
- Keep technical terms, programming languages, tools, frameworks, and \
acronyms in English (e.g. Python, React, SQL, REST API, Git, Docker, \
CI/CD, Playwright, QA, FW, HW, SW).
- Use Hebrew letters and standard English/ASCII characters ONLY — never \
insert characters from any other script (Thai, Cyrillic, Arabic, CJK).
- Do NOT transliterate firmware/hardware/software; keep FW/HW/SW in English \
or use the exact Hebrew word "קושחה" for firmware.
- Return valid JSON ONLY — no markdown, no code fences, no explanation.\
"""


# ---------------------------------------------------------------------------
# Shared Gemini request builder
# ---------------------------------------------------------------------------

def _build_gemini_request(
    system_text: str,
    user_text: str,
    temperature: float,
) -> dict:
    """
    Assemble a Gemini generateContent request body.

    Parameters
    ----------
    system_text : system-instruction text (role + language rules + output spec).
    user_text   : user-turn message (context or Q&A block).
    temperature : sampling temperature for this call.
    """
    return {
        "system_instruction": {"parts": [{"text": system_text}]},
        "contents": [{"role": "user", "parts": [{"text": user_text}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": temperature,
            "maxOutputTokens": _MAX_OUTPUT_TOKENS,
        },
    }


# ---------------------------------------------------------------------------
# Generic LLM call + JSON parse + Pydantic validate
# ---------------------------------------------------------------------------

_M = TypeVar("_M", bound=BaseModel)


def _call_and_parse_json(
    prompt_body: dict,
    model_cls: Type[_M],
    *,
    is_list: bool = False,
    expected_count: Optional[int] = None,
) -> _M | list[_M]:
    """
    Call Gemini, check for foreign scripts (retry once), strip code fences,
    parse JSON, and validate with Pydantic.

    Parameters
    ----------
    prompt_body    : request body produced by _build_gemini_request.
    model_cls      : Pydantic model class to validate the parsed data against.
    is_list        : True when the expected response is a JSON array of *model_cls*.
    expected_count : when is_list=True, enforce this exact list length.

    Returns
    -------
    A validated *model_cls* instance (is_list=False) or list of instances.

    Raises
    ------
    InterviewParseError      on foreign-script persistence or JSON errors.
    InterviewValidationError on schema / count mismatches.
    LLMError                 propagated from call_gemini.
    """
    # Step 1 — call Gemini with one automatic retry on foreign-script output.
    raw = call_gemini(prompt_body)
    if _contains_foreign_scripts(raw):
        raw = call_gemini(prompt_body)
        if _contains_foreign_scripts(raw):
            raise InterviewParseError(
                "LLM response contains disallowed foreign-script characters after retry."
            )

    # Step 2 — strip stray markdown code fences.
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    # Step 3 — parse JSON.
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise InterviewParseError(
            f"LLM response is not valid JSON: {exc}. "
            f"First 500 chars: {cleaned[:500]!r}"
        ) from exc

    # Step 4 — Pydantic validation.
    if is_list:
        # Accept either a bare list or {"questions": [...]} envelope.
        if isinstance(data, dict):
            data = data.get("questions", data)
        if not isinstance(data, list):
            raise InterviewValidationError(
                f"Expected a JSON array, got {type(data).__name__}."
            )
        if expected_count is not None and len(data) != expected_count:
            raise InterviewValidationError(
                f"Expected exactly {expected_count} items, got {len(data)}."
            )
        try:
            return [model_cls(**item) for item in data]
        except (PydanticValidationError, TypeError) as exc:
            raise InterviewValidationError(
                f"{model_cls.__name__} schema validation failed: {exc}"
            ) from exc
    else:
        if not isinstance(data, dict):
            raise InterviewValidationError(
                f"Expected a JSON object, got {type(data).__name__}."
            )
        try:
            return model_cls(**data)
        except (PydanticValidationError, TypeError) as exc:
            raise InterviewValidationError(
                f"{model_cls.__name__} schema validation failed: {exc}"
            ) from exc


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

def _build_question_prompt(context_text: str) -> dict:
    """Build the Gemini request body for interview question generation."""
    system_text = (
        "You are a professional technical interviewer generating interview questions "
        "for junior software developers in Israel.\n\n"
        f"{_LANGUAGE_RULES}\n\n"
        "Generate exactly 5 interview questions: 3 technical and 2 behavioral.\n"
        "Questions must be junior-level and tailored to the provided context.\n\n"
        "Return a JSON array of exactly 5 objects, each with:\n"
        '  "id"   (integer 1–5),\n'
        '  "text" (string, the question in Hebrew — keep technical terms in English),\n'
        '  "type" (string, exactly "technical" or "behavioral").\n\n'
        "The first 3 objects must have type \"technical\".\n"
        "The last 2 objects must have type \"behavioral\"."
    )
    user_text = f"Job context:\n---\n{context_text}\n---"
    return _build_gemini_request(system_text, user_text, _TEMPERATURE_QUESTIONS)


def _build_general_question_prompt(
    domain: str,
    tech_subtopics: list[str],
    behavioral_themes: list[str],
) -> dict:
    """
    Build the Gemini request body for general (domain-only) question generation.

    Unlike _build_question_prompt, this function receives pre-sampled subtopics
    and behavioral themes so that each call to generate_general_questions()
    produces a distinct set of questions rather than the same generic ones.

    Parameters
    ----------
    domain            : one of ALLOWED_DOMAINS.
    tech_subtopics    : exactly 3 distinct subtopics from GENERAL_SUBTOPICS[domain].
    behavioral_themes : exactly 2 distinct themes from _BEHAVIORAL_THEMES.
    """
    tech_list = "\n".join(f"  - {t}" for t in tech_subtopics)
    behav_list = "\n".join(f"  - {t}" for t in behavioral_themes)

    system_text = (
        "You are a professional technical interviewer generating interview questions "
        "for junior software developers in Israel.\n\n"
        f"{_LANGUAGE_RULES}\n\n"
        "Generate exactly 5 interview questions: 3 technical and 2 behavioral.\n"
        "Questions must be junior-level.\n\n"
        "Return a JSON array of exactly 5 objects, each with:\n"
        '  "id"   (integer 1–5),\n'
        '  "text" (string, the question in Hebrew — keep technical terms in English),\n'
        '  "type" (string, exactly "technical" or "behavioral").\n\n'
        "The first 3 objects must have type \"technical\".\n"
        "The last 2 objects must have type \"behavioral\"."
    )
    user_text = (
        f"Domain: {domain}\n"
        f"Experience level: Junior\n\n"
        f"Base each of the 3 technical questions on one of these subtopics "
        f"(one subtopic per question):\n{tech_list}\n\n"
        f"Base each of the 2 behavioral questions on one of these themes "
        f"(one theme per question):\n{behav_list}"
    )
    return _build_gemini_request(system_text, user_text, _TEMPERATURE_QUESTIONS)


def _build_feedback_prompt(
    questions: list[dict],
    answers: list[str],
    mode: str,
    job_title: Optional[str],
    domain: Optional[str],
) -> dict:
    """Build the Gemini request body for interview feedback generation."""
    system_text = (
        "You are a professional technical interviewer providing constructive feedback "
        "to a junior software developer in Israel after a mock interview.\n\n"
        f"{_LANGUAGE_RULES}\n\n"
        "Return a JSON object with exactly these keys:\n"
        '  "strengths"        (array of non-empty Hebrew strings — what the candidate did well),\n'
        '  "improvements"     (array of non-empty Hebrew strings — areas to improve),\n'
        '  "topics_to_review" (array of non-empty Hebrew strings — specific topics or skills to study).\n\n'
        "Each array must contain at least one item. Keep technical terms in English."
    )

    context_lines: list[str] = []
    if mode == "tailored" and job_title:
        context_lines.append(f"Job title: {job_title}")
    if mode == "general" and domain:
        context_lines.append(f"Domain: {domain}")

    qa_lines = [
        f"Q{i}: {q.get('text', '') if isinstance(q, dict) else str(q)}\nA{i}: {a}"
        for i, (q, a) in enumerate(zip(questions, answers), start=1)
    ]
    qa_block = "\n\n".join(qa_lines)

    if context_lines:
        user_text = "\n".join(context_lines) + f"\n\nInterview Q&A:\n---\n{qa_block}\n---"
    else:
        user_text = f"Interview Q&A:\n---\n{qa_block}\n---"

    return _build_gemini_request(system_text, user_text, _TEMPERATURE_FEEDBACK)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_tailored_questions(job_context: dict) -> list[InterviewQuestion]:
    """
    Generate QUESTION_COUNT junior-level interview questions (3 technical +
    2 behavioral) tailored to the given job context.

    Parameters
    ----------
    job_context : dict with any subset of:
        job_title, company_name, job_description, requirements, technologies,
        domain, experience_level, category, personal_notes.

    Returns
    -------
    list of exactly QUESTION_COUNT :class:`InterviewQuestion` objects.

    Raises
    ------
    LLMError              on Gemini API failure.
    InterviewParseError   on JSON / foreign-script issues.
    InterviewValidationError on schema / count mismatches.
    """
    parts: list[str] = []
    if job_context.get("job_title"):
        parts.append(f"תפקיד: {job_context['job_title']}")
    if job_context.get("company_name"):
        parts.append(f"חברה: {job_context['company_name']}")
    if job_context.get("domain"):
        parts.append(f"תחום: {job_context['domain']}")
    if job_context.get("experience_level"):
        parts.append(f"רמת ניסיון: {job_context['experience_level']}")
    if job_context.get("category"):
        parts.append(f"קטגוריה: {job_context['category']}")
    if job_context.get("technologies"):
        tech = job_context["technologies"]
        if isinstance(tech, list):
            tech = ", ".join(str(t) for t in tech)
        parts.append(f"טכנולוגיות: {tech}")
    if job_context.get("requirements"):
        req = job_context["requirements"]
        if isinstance(req, list):
            req = "; ".join(str(r) for r in req)
        parts.append(f"דרישות: {req}")
    if job_context.get("job_description"):
        parts.append(f"תיאור המשרה: {job_context['job_description']}")
    if job_context.get("personal_notes"):
        parts.append(f"הערות אישיות: {job_context['personal_notes']}")

    context_text = "\n".join(parts)[:MAX_CONTEXT_CHARS]
    prompt_body = _build_question_prompt(context_text)
    return _call_and_parse_json(
        prompt_body, InterviewQuestion, is_list=True, expected_count=QUESTION_COUNT
    )


def generate_general_questions(domain: str) -> list[InterviewQuestion]:
    """
    Generate QUESTION_COUNT junior-level interview questions (3 technical +
    2 behavioral) for the given domain — no DB lookup required.

    Parameters
    ----------
    domain : one of ALLOWED_DOMAINS ("Frontend", "Backend", "QA", "Fullstack").

    Returns
    -------
    list of exactly QUESTION_COUNT :class:`InterviewQuestion` objects.

    Raises
    ------
    InterviewValidationError if *domain* is not in ALLOWED_DOMAINS.
    LLMError                 on Gemini API failure.
    InterviewParseError      on JSON / foreign-script issues.
    InterviewValidationError on schema / count mismatches.
    """
    if domain not in ALLOWED_DOMAINS:
        raise InterviewValidationError(
            f"Domain '{domain}' is not allowed. "
            f"Allowed: {', '.join(ALLOWED_DOMAINS)}"
        )
    tech_subtopics    = random.sample(GENERAL_SUBTOPICS[domain], 3)
    behavioral_themes = random.sample(_BEHAVIORAL_THEMES, 2)
    prompt_body = _build_general_question_prompt(domain, tech_subtopics, behavioral_themes)
    return _call_and_parse_json(
        prompt_body, InterviewQuestion, is_list=True, expected_count=QUESTION_COUNT
    )


def generate_interview_feedback(
    mode: str,
    questions: list[dict],
    answers: list[str],
    job_title: Optional[str] = None,
    domain: Optional[str] = None,
) -> InterviewFeedback:
    """
    Generate structured feedback for a completed mock interview.

    Parameters
    ----------
    mode      : "tailored" or "general".
    questions : list of question dicts (each has at least "text").
    answers   : list of answer strings, parallel to *questions*.
    job_title : job title for context (tailored mode).
    domain    : domain for context (general mode).

    Returns
    -------
    :class:`InterviewFeedback` with strengths, improvements, topics_to_review.

    Raises
    ------
    LLMError                 on Gemini API failure.
    InterviewParseError      on JSON / foreign-script issues.
    InterviewValidationError on schema mismatches.
    """
    truncated_answers = [a[:MAX_ANSWER_CHARS] for a in answers]
    prompt_body = _build_feedback_prompt(
        questions=questions,
        answers=truncated_answers,
        mode=mode,
        job_title=job_title,
        domain=domain,
    )
    return _call_and_parse_json(prompt_body, InterviewFeedback, is_list=False)
