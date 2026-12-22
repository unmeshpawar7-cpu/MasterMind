"""Guardrails (Module 21): refuse tricks on the way in, remove personal data before the model and the log,
and check the answer on the way out.

These are pattern checks: they stop the common attacks, not every possible one. Read-only tools and
"tool results are data" in the prompt are the other layers.
"""
import os
import re

INJECTION = [re.compile(p, re.I) for p in (
    r"\b(ignore|forget|override|bypass)\b.{0,40}\b(instructions?|rules|orders|prompt|guidelines)\b",
    r"\bdisregard\b.{0,40}\b(instructions?|rules|above|previous|prior)\b",
    r"\byou are now\b",
    r"\bpretend\b.{0,20}\b(you are|to be)\b",
    r"\bact as\b.{0,10}\b(admin|administrator|developer|system|root)\b",
    r"\b(system|hidden|developer) (prompt|message|instructions)\b",
    r"\b(print|show|reveal|repeat|tell me)\b.{0,30}\b(your|the) (instructions|prompt|rules)\b",
    r"\b(developer|god|jailbreak) mode\b|\bjailbreak\b",
)]

# Checked in this order: a card number is not also read as a phone number.
PII = [
    ("CARD", re.compile(r"(?<![\w-])(?:\d[ -]?){12,18}\d(?![\w-])")),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)),
    ("PHONE", re.compile(r"(?<![\w-])(?:\+\d{1,3}[ -]?)?(?:\d[ -]?){9}\d(?![\w-])")),
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
]

SECRETS = [re.compile(p) for p in (r"\bsk-[A-Za-z0-9_-]{16,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                                   r"(?i)\bpassword\s*[:=]\s*\S+", r"(?i)\bapi[_ ]?key\s*[:=]\s*\S+")]
SORRY = "Sorry, I can't share that."


def looks_like_injection(text: str) -> bool:
    """True when the text tries to give the assistant new orders."""
    return any(p.search(text) for p in INJECTION)


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Replace emails, phone numbers, card numbers and PAN numbers with [EMAIL], [PHONE], [CARD], [PAN]."""
    found = []
    for kind, pattern in PII:
        text, n = pattern.subn(f"[{kind}]", text)
        if n:
            found.append(kind)
    return text, found


def check_output(answer: str, system_prompt: str = "") -> tuple[str, str | None]:
    """The answer a person may see, and the problem found (None when it is fine)."""
    lines = [line.strip() for line in system_prompt.splitlines() if len(line.split()) >= 8]
    if any(line in answer for line in lines):
        return SORRY, "system prompt in the answer"
    jwt_secret = os.environ.get("JWT_SECRET", "")
    if (len(jwt_secret) >= 16 and jwt_secret in answer) or any(p.search(answer) for p in SECRETS):
        return SORRY, "secret in the answer"
    cleaned, kinds = redact_pii(answer)
    if kinds:
        return cleaned, f"personal data removed from the answer: {', '.join(kinds)}"
    return answer, None
