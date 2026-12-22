"""Tracing and prompt versions (Module 21, given): one JSON line per assistant request.

Each line says which prompt version, which models, how many tokens, what it cost, how long it took,
which tools ran and what the guardrails did, so a bad answer can be explained later. Hosted tools such as
Langfuse store the same kind of record; Module 28's OpenTelemetry traces can carry it too.
"""
import hashlib
import json
import os
import time
import uuid
from pathlib import Path

TRACES = Path(os.environ.get("LLM_TRACE_FILE", "logs/llm_traces.jsonl"))
PROMPTS = Path("prompts")


def load_prompt(version: str | None = None) -> tuple[str, str, str]:
    """The agent's system prompt from prompts/agent_<version>.txt: (text, version, short hash)."""
    version = version or os.environ.get("PROMPT_VERSION", "v1")
    text = (PROMPTS / f"agent_{version}.txt").read_text(encoding="utf-8")
    return text, version, hashlib.sha256(text.encode()).hexdigest()[:8]


def new_trace_id() -> str:
    return uuid.uuid4().hex[:12]


def record(entry: dict, path: Path | None = None) -> None:
    """Append one trace line (no personal data: questions are stored after redaction)."""
    path = path or TRACES
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **entry}) + "\n")


def read(path: Path | None = None) -> list[dict]:
    path = path or TRACES
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
