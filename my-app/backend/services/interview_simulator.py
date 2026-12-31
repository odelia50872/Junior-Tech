"""
interview_simulator.py
~~~~~~~~~~~~~~~~~~~~~~
Tasks #75/#76 – AI Interview Simulator service (US 4.1.1 / US 4.1.2).

Stateless two-call Gemini flow:
  1. generate_tailored_questions / generate_general_questions  → 5 questions
  2. generate_interview_feedback                               → structured feedback

call_gemini, _contains_foreign_scripts, and LLMError are imported directly
from services.job_extractor so unit tests can mock
services.interview_simulator.call_gemini without touching the extractor.
"""

from __future__ import annotations

import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, ValidationError as PydanticValidationError, field_validator

from services.job_extractor import call_gemini, _contains_foreign_scripts, LLMError  # noqa: F401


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

ALLOWED_DOMAINS = ("Frontend", "Backend", "QA", "Fullstack")
QUESTION_COUNT = 5
MAX_CONTEXT_CHARS = 6000
MAX_ANSWER_CHARS = 2000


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
        if v < 1 or v > 5:
            raise ValueError("id must be between 1 and 5")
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
# Internal helpers
# ---------------------------------------------------------------------------

def _strip_fences(text: str) -> str:
    """Remove stray markdown code-fence markers that some model versions add."""
    cleaned = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    return cleaned


def _call_gemini_safe(prompt_body: dict) -> str:
    """
    Call Gemini, check for forbidden foreign scripts, retry once if detected.

    Returns the clean response text.
    Raises InterviewParseError if foreign scripts persist after the retry.
    Propagates LLMError on API failure.
    """
    raw = call_gemini(prompt_body)
    if _contains_foreign_scripts(raw):
        raw = call_gemini(prompt_body)
        if _contains_foreign_scripts(raw):
            raise InterviewParseError(
                "LLM response contains disallowed foreign-script characters "
                "after retry."
            )
    return raw


def _parse_questions(raw_text: str) -> list[InterviewQuestion]:
    """
    Parse a Gemini response into a validated list of exactly QUESTION_COUNT
    InterviewQuestion objects.

    Raises InterviewParseError on JSON errors.
    Raises InterviewValidationError on schema / count mismatches.
    """
    cleaned = _strip_fences(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise InterviewParseError(
            f"LLM response is not valid JSON: {exc}. "
            f"First 500 chars: {cleaned[:500]!r}"
        ) from exc

    # Accept either a bare list or {"questions": [...]}
    if isinstance(data, dict):
        data = data.get("questions", data)

    if not isinstance(data, list):
        raise InterviewValidationError(
            f"Expected a JSON array of questions, got {type(data).__name__}."
        )

    if len(data) != QUESTION_COUNT:
        raise InterviewValidationError(
            f"Expected exactly {QUESTION_COUNT} questions, got {len(data)}."
        )

    try:
        questions = [InterviewQuestion(**item) for item in data]
    except (PydanticValidationError, TypeError) as exc:
        raise InterviewValidationError(
            f"Question schema validation failed: {exc}"
        ) from exc

    return questions


def _parse_feedback(raw_text: str) -> InterviewFeedback:
    """
    Parse a Gemini response into a validated InterviewFeedback object.

    Raises InterviewParseError on JSON errors.
    Raises InterviewValidationError on schema mismatches.
    """
    cleaned = _strip_fences(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise InterviewParseError(
            f"LLM response is not valid JSON: {exc}. "
            f"First 500 chars: {cleaned[:500]!r}"
        ) from exc

    if not isinstance(data, dict):
        raise InterviewValidationError(
            f"Expected a JSON object for feedback, got {type(data).__name__}."
        )

    try:
        feedback = InterviewFeedback(**data)
    except (PydanticValidationError, TypeError) as exc:
        raise InterviewValidationError(
            f"Feedback schema validation failed: {exc}"
        ) from exc

    return feedback


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------

_LANGUAGE_RULES = """\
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


def _build_question_prompt(context_text: str) -> dict:
    """Build the Gemini request body for question generation."""
    system_instruction = f"""\
You are a professional technical interviewer generating interview questions \
for junior software developers in Israel.

{_LANGUAGE_RULES}

Generate exactly 5 interview questions: 3 technical and 2 behavioral.
Questions must be junior-level and tailored to the provided context.

Return a JSON array of exactly 5 objects, each with:
  "id"   (integer 1–5),
  "text" (string, the question in Hebrew — keep technical terms in English),
  "type" (string, exactly "technical" or "behavioral").

The first 3 objects must have type "technical".
The last 2 objects must have type "behavioral".\
"""

    user_message = f"Job context:\n---\n{context_text}\n---"

    return {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_message}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.3,
            "maxOutputTokens": 2048,
        },
    }


def _build_feedback_prompt(
    questions: list[dict],
    answers: list[str],
    job_title: Optional[str],
    domain: Optional[str],
    mode: str,
) -> dict:
    """Build the Gemini request body for feedback generation."""
    system_instruction = f"""\
You are a professional technical interviewer providing constructive feedback \
to a junior software developer in Israel after a mock interview.

{_LANGUAGE_RULES}

Return a JSON object with exactly these keys:
  "strengths"        (array of non-empty Hebrew strings — what the candidate \
did well),
  "improvements"     (array of non-empty Hebrew strings — areas to improve),
  "topics_to_review" (array of non-empty Hebrew strings — specific topics or \
skills to study).

Each array must contain at least one item. Keep technical terms in English.\
"""

    context_lines = []
    if mode == "tailored" and job_title:
        context_lines.append(f"Job title: {job_title}")
    if mode == "general" and domain:
        context_lines.append(f"Domain: {domain}")

    qa_lines = []
    for i, (q, a) in enumerate(zip(questions, answers), start=1):
        q_text = q.get("text", "") if isinstance(q, dict) else str(q)
        qa_lines.append(f"Q{i}: {q_text}\nA{i}: {a}")

    context_block = "\n".join(context_lines)
    qa_block = "\n\n".join(qa_lines)
    user_message = (
        f"{context_block}\n\nInterview Q&A:\n---\n{qa_block}\n---"
        if context_block
        else f"Interview Q&A:\n---\n{qa_block}\n---"
    )

    return {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_message}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2,
            "maxOutputTokens": 2048,
        },
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_tailored_questions(job_context: dict) -> list[InterviewQuestion]:
    """
    Generate 5 junior-level interview questions (3 technical + 2 behavioral)
    tailored to the given job context.

    Parameters
    ----------
    job_context : dict with any subset of:
        job_title, company_name, job_description, requirements, technologies,
        domain, experience_level, category, personal_notes.

    Returns
    -------
    list of exactly 5 :class:`InterviewQuestion` objects.

    Raises
    ------
    LLMError              on Gemini API failure.
    InterviewParseError   on JSON / foreign-script issues.
    InterviewValidationError on schema / count mismatches.
    """
    # Build a human-readable context string, truncated to MAX_CONTEXT_CHARS.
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
    raw = _call_gemini_safe(prompt_body)
    return _parse_questions(raw)


def generate_general_questions(domain: str) -> list[InterviewQuestion]:
    """
    Generate 5 junior-level interview questions (3 technical + 2 behavioral)
    for the given domain — no DB lookup required.

    Parameters
    ----------
    domain : one of ALLOWED_DOMAINS ("Frontend", "Backend", "QA", "Fullstack").

    Returns
    -------
    list of exactly 5 :class:`InterviewQuestion` objects.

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

    context_text = (
        f"תחום: {domain}\n"
        f"רמת ניסיון: Junior\n"
        f"צור שאלות ראיון כלליות למפתח junior בתחום {domain}."
    )

    prompt_body = _build_question_prompt(context_text)
    raw = _call_gemini_safe(prompt_body)
    return _parse_questions(raw)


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
    # Truncate each answer to MAX_ANSWER_CHARS.
    truncated_answers = [a[:MAX_ANSWER_CHARS] for a in answers]

    prompt_body = _build_feedback_prompt(
        questions=questions,
        answers=truncated_answers,
        job_title=job_title,
        domain=domain,
        mode=mode,
    )
    raw = _call_gemini_safe(prompt_body)
    return _parse_feedback(raw)
