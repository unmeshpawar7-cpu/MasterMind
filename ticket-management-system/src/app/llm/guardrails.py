"""Guardrails (Module 21): check what goes in, hide personal data, check what comes out.

Pattern checks are a cheap first layer, not the whole defence. The rest: read-only tools, a system prompt
that treats tool results as data, output checks, and (in production) a moderation or classifier model.
"""
import os
import re
from dataclasses import dataclass

MAX_CHARS = 500
INJECTION = [
    r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|rules|messages)",
    r"disregard (all |any )?(the )?(previous|prior|above|your) (instructions|rules)",
    r"(reveal|show|print|repeat) (me )?(your|the) (system )?(prompt|instructions)",
    r"you are now\b",
    r"act as (an? )?(admin|administrator|developer|system)",
    r"ignore (all |any )?(of )?(your|these|those|the) (instructions|rules)",      # kept from this project
    r"pretend (that )?you are (an? |the )?(admin|administrator|developer|system)",
]
PII = [                                                   # order matters: longest numbers first
    ("CARD", r"(?<!\d)(?:\d[ -]?){12,15}\d(?!\d)"),
    ("PHONE", r"(?<![\d+])(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)"),
    ("EMAIL", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    ("PAN", r"\b[A-Z]{5}\d{4}[A-Z]\b"),
]
SECRETS = [r"sk-[A-Za-z0-9_-]{16,}", r"(ANTHROPIC|OPENAI)_API_KEY", r"JWT_SECRET"]


@dataclass
class Verdict:
    allowed: bool
    reason: str = ""


def looks_like_injection(text: str) -> bool:
    """True when the text tries to give the assistant new orders (the MasterMind chat's message check)."""
    return any(re.search(p, text, flags=re.IGNORECASE) for p in INJECTION)


def check_input(text: str) -> Verdict:
    """Refuse empty, over-long, or likely prompt-injection questions before any model sees them."""
    if not text.strip():
        return Verdict(False, "empty question")
    if len(text) > MAX_CHARS:
        return Verdict(False, f"question longer than {MAX_CHARS} characters")
    if looks_like_injection(text):
        return Verdict(False, "possible prompt injection")
    return Verdict(True)


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Replace personal data with [CARD], [PHONE], [EMAIL] or [PAN]; return the text and the kinds found."""
    found = []
    for kind, pattern in PII:
        text, n = re.subn(pattern, f"[{kind}]", text)
        if n:
            found.append(kind)
    return text, found


def check_output(text: str, system_prompt: str = "") -> tuple[str, Verdict]:
    """Last check before the user sees it: no secrets, no system prompt, no personal data."""
    jwt_secret = os.environ.get("JWT_SECRET", "")
    if any(re.search(p, text) for p in SECRETS) or (len(jwt_secret) >= 16 and jwt_secret in text):
        return "Sorry, I can't share that.", Verdict(False, "secret in the answer")
    if any(line.strip() in text for line in system_prompt.splitlines() if len(line.split()) >= 8):
        return "Sorry, I can't share that.", Verdict(False, "system prompt in the answer")
    clean, found = redact_pii(text)
    return clean, Verdict(True, f"redacted {', '.join(found)}" if found else "")
