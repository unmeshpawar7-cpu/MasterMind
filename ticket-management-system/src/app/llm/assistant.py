"""The assistant service (Module 21): guardrails in, the agent through the gateway, guardrails out, and a trace.

Every question leaves one JSON line in the trace file (ASSISTANT_TRACE_FILE, default logs/assistant_traces.jsonl):
the prompt version and hash, the tools used, every model call (route, cached, tokens, cost, latency) and the
guardrails' results. The question is stored redacted, so personal data never reaches the log.
"""
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.config import load_dotenv
from app.llm.agent import PROMPT_HASH, PROMPT_VERSION, SYSTEM, run_agent
from app.llm.gateway import BudgetExceeded, Gateway, route_for
from app.llm.guardrails import check_output, looks_like_injection, redact_pii
from app.llm.tools import Toolbox

REFUSED = "Question refused: possible prompt injection"


class QuestionRefused(Exception):
    """The question looked like a prompt injection."""


class Tracer:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    @classmethod
    def from_env(cls) -> "Tracer":
        load_dotenv()
        return cls(Path(os.environ.get("ASSISTANT_TRACE_FILE", "logs/assistant_traces.jsonl")))

    def write(self, trace: dict) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(trace, ensure_ascii=False) + "\n")


class Assistant:
    def __init__(self, toolbox: Toolbox, gateway: Gateway, tracer: Tracer):
        self.toolbox, self.gateway, self.tracer = toolbox, gateway, tracer

    @classmethod
    def from_env(cls, store) -> "Assistant":
        return cls(Toolbox(store), Gateway.from_env(), Tracer.from_env())

    def ask(self, question: str, user: str) -> dict:
        """The answer for a person, or QuestionRefused / BudgetExceeded. Always traced."""
        trace = {"trace_id": uuid.uuid4().hex[:12], "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "user": user, "prompt_version": PROMPT_VERSION, "prompt_hash": PROMPT_HASH}
        clean, redacted = redact_pii(question)
        trace.update(question=clean, guardrails={"redacted": redacted})
        if looks_like_injection(question):
            self.tracer.write({**trace, "outcome": "refused", "tools": [], "calls": [],
                               "guardrails": {"redacted": redacted, "input": "refused: possible prompt injection"}})
            raise QuestionRefused(trace["trace_id"])
        route = route_for(clean)
        try:
            result = run_agent(clean, self.toolbox, self.gateway, route)
        except BudgetExceeded:
            self.tracer.write({**trace, "outcome": "budget_exceeded", "route": route, "tools": [], "calls": []})
            raise
        answer, problem = check_output(result["answer"], SYSTEM)
        calls = result["calls"]
        self.tracer.write({**trace, "outcome": result["outcome"], "route": route, "tools": result["tools"],
                           "calls": calls, "guardrails": {"redacted": redacted, "output_check": problem or "ok"}})
        return {"answer": answer, "sources": result["sources"], "tools": result["tools"], "redacted": redacted,
                "trace_id": trace["trace_id"], "prompt_version": PROMPT_VERSION, "route": route,
                "cached": bool(calls) and all(c["cached"] for c in calls),
                "cost": round(sum(c["cost"] for c in calls), 8), "outcome": result["outcome"]}
