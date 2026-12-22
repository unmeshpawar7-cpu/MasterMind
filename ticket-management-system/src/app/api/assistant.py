"""The handbook assistant in the live app (Module 21): POST /api/v1/assistant/ask, for logged-in users.

In order: guard the input, hide personal data, run the agent through the gateway, check the output,
write a trace, answer. Every request leaves one trace line, even when it is refused.
"""
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.security import require_role
from app.llm.agent import run
from app.llm.chunking import build_chunks
from app.llm.gateway import BudgetExceeded, Gateway, from_env
from app.llm.guardrails import check_input, check_output, redact_pii
from app.llm.search import Retriever
from app.llm.tools import Toolbox
from app.llm.tracing import load_prompt, new_trace_id, record

router = APIRouter(tags=["assistant"])


class AskIn(BaseModel):
    question: str = Field(max_length=2000)


class AskOut(BaseModel):
    answer: str
    sources: list[str]
    tools: list[str]
    redacted: list[str]
    trace_id: str
    model: str
    prompt_version: str
    cached: bool
    cost: float
    latency_ms: int


@lru_cache(maxsize=1)
def retriever() -> Retriever:
    return Retriever(build_chunks())


def gateway_for(app) -> Gateway:
    """One gateway per app, so the cache and the budget are shared by all requests (given)."""
    if getattr(app.state, "gateway", None) is None:
        app.state.gateway = from_env()
    return app.state.gateway


@router.post("/api/v1/assistant/ask", response_model=AskOut, dependencies=[Depends(require_role("viewer"))])
def ask_assistant(body: AskIn, request: Request) -> dict:
    trace_id = new_trace_id()
    gateway = gateway_for(request.app)
    verdict = check_input(body.question)
    if not verdict.allowed:
        record({"trace_id": trace_id, "outcome": "refused", "reason": verdict.reason})
        raise HTTPException(status_code=400, detail=f"Question refused: {verdict.reason}")
    question, redacted = redact_pii(body.question)
    template, version, prompt_hash = load_prompt()
    first = len(gateway.calls)
    try:
        result, _ = run(question, Toolbox(request.app.state.store, retriever()), gateway, template=template)
    except BudgetExceeded as err:
        record({"trace_id": trace_id, "outcome": "over budget", "question": question})
        raise HTTPException(status_code=429, detail=str(err)) from None
    answer, out_verdict = check_output(result.answer, template)
    calls = gateway.calls[first:]
    cost = round(sum(c["cost"] for c in calls), 6)
    latency = sum(c["latency_ms"] for c in calls)
    tools = [s["tool"] for s in result.steps]
    record({"trace_id": trace_id, "outcome": "answered", "question": question, "redacted": redacted,
            "prompt_version": version, "prompt_hash": prompt_hash, "tools": tools, "calls": calls,
            "cost": cost, "latency_ms": latency, "output_check": out_verdict.reason})
    return {"answer": answer, "sources": result.sources, "tools": tools, "redacted": redacted, "trace_id": trace_id,
            "model": calls[-1]["model"] if calls else "", "prompt_version": version,
            "cached": bool(calls) and all(c["cached"] for c in calls), "cost": cost, "latency_ms": latency}


@router.get("/api/v1/assistant/usage", dependencies=[Depends(require_role("admin"))])
def assistant_usage(request: Request) -> dict:
    """Admins: today's spend against the budget, calls, cache hits, p95 latency and the models in use."""
    return gateway_for(request.app).usage()
