"""The handbook assistant in the live app (Module 21): POST /api/v1/assistant/ask, for logged-in users.

In order: guard the input, hide personal data, run the agent through the gateway, check the output,
write a trace, answer. Every request leaves one trace line, even when it is refused.
"""
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.limits import SafeText
from app.api.mastermind import router as chat_router
from app.api.security import require_role
from app.llm.agent import OfflineAgentLLM, run
from app.llm.chunking import build_chunks
from app.llm.client import LLMUnavailable
from app.llm.gateway import BudgetExceeded, Gateway, from_env
from app.llm.guardrails import check_input, check_output, redact_pii
from app.llm.search import Retriever
from app.llm.tools import Toolbox
from app.llm.tracing import load_prompt, new_trace_id, record

router = APIRouter(tags=["assistant"])
router.include_router(chat_router, prefix="/api/v1/assistant")  # MasterMind AI chat (from main)


class AskIn(SafeText):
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


@lru_cache(maxsize=2)
def retriever(local_only: bool = False) -> Retriever:
    return Retriever(build_chunks(), local_only=local_only)


def local_gateway() -> Gateway:
    """Two offline stand-ins that never leave this machine, whatever LLM_PROVIDER says (MasterMind AI, local_only)."""
    small, strong = OfflineAgentLLM(), OfflineAgentLLM()
    small.name, strong.name = "local-small", "local-strong"
    return Gateway(small, strong)


def gateway_for(app, local_only: bool = False) -> Gateway:
    """One gateway per app, so the cache and the budget are shared by all requests (given)."""
    name = "local_gateway" if local_only else "gateway"
    if getattr(app.state, name, None) is None:
        setattr(app.state, name, local_gateway() if local_only else from_env())
    return getattr(app.state, name)


@router.post("/api/v1/assistant/ask", response_model=AskOut, dependencies=[Depends(require_role("viewer"))])
def ask_assistant(body: AskIn, request: Request, local_only: bool = False) -> dict:
    """Ask about tickets or the support handbook. local_only=true keeps the models and the search on this machine."""
    trace_id = new_trace_id()
    gateway = gateway_for(request.app, local_only)
    verdict = check_input(body.question)
    if not verdict.allowed:
        record({"trace_id": trace_id, "outcome": "refused", "reason": verdict.reason})
        raise HTTPException(status_code=400, detail=f"Question refused: {verdict.reason}")
    question, redacted = redact_pii(body.question)
    template, version, prompt_hash = load_prompt()
    calls: list[dict] = []        # only this request's calls, however many others run at the same time
    try:
        result, _ = run(question, Toolbox(request.app.state.store, retriever(local_only)), gateway.recording(calls), template=template)
    except BudgetExceeded as err:
        record({"trace_id": trace_id, "outcome": "over budget", "question": question})
        raise HTTPException(status_code=429, detail=str(err)) from None
    except LLMUnavailable as err:
        record({"trace_id": trace_id, "outcome": "model unavailable", "reason": str(err), "question": question})
        raise HTTPException(status_code=503, detail=f"Assistant unavailable: {err}") from None
    answer, out_verdict = check_output(result.answer, template)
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
