"""The assistant in the live app (Module 21): POST /api/v1/assistant/ask, for logged-in viewers and above.

Viewers may read every ticket through v1, so the assistant's read-only tools show them nothing new;
requesters (role "user") see only their own tickets and are not allowed here.
"""
import threading

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.errors import AppError, responses
from app.api.mastermind import router as chat_router
from app.api.services.chat import handbook
from app.llm.agent import OfflineAgentLLM
from app.llm.assistant import Tracer
from app.llm.gateway import Gateway
from app.llm.tools import Toolbox
from app.api.security import require_role
from app.llm.assistant import REFUSED, Assistant, QuestionRefused
from app.llm.gateway import BudgetExceeded

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])
router.include_router(chat_router)
_build_lock = threading.Lock()


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000,
                          examples=["How many tickets have status pending?", "Show me T-101",
                                    "How quickly must an urgent ticket get a first response?"])


class AskOut(BaseModel):
    answer: str
    sources: list[str] = Field(description="Handbook extract ids the answer comes from")
    tools: list[str] = Field(description="The read-only tools the assistant used, in order")
    redacted: list[str] = Field(description="Kinds of personal data removed before the model saw the question")
    trace_id: str
    prompt_version: str
    route: str = Field(description="small or strong model")
    cached: bool = Field(description="True when every model call was served from the gateway's cache")
    cost: float = Field(description="Cost of this answer at the configured (example) prices")
    outcome: str = Field(description="answered, or gave_up when the step limit was reached")


def assistant_for(request: Request, local_only: bool = False) -> Assistant:
    """One assistant per app (its gateway keeps the cache and the day's spend), built on first use."""
    app = request.app
    with _build_lock:
        if local_only:
            if getattr(app.state, "local_assistant", None) is None:
                models = {name: OfflineAgentLLM("local-" + name) for name in ("small", "strong")}
                gateway = Gateway(models, {name: (0, 0) for name in models}, daily_budget=1)
                app.state.local_assistant = Assistant(Toolbox(app.state.store, handbook()), gateway, Tracer.from_env())
            return app.state.local_assistant
        if getattr(app.state, "assistant", None) is None:
            app.state.assistant = Assistant.from_env(app.state.store)
    return app.state.assistant


@router.post("/ask", response_model=AskOut, responses=responses(400, 401, 403, 422, 429))
def ask(body: AskIn, request: Request, user: dict = Depends(require_role("viewer")),
        local_only: bool = False) -> dict:
    """Ask about tickets or the support handbook. Personal data is removed first; tricks are refused."""
    try:
        return assistant_for(request, local_only).ask(body.question, user["username"])
    except QuestionRefused:
        raise AppError(400, REFUSED, code="question_refused") from None
    except BudgetExceeded:
        raise AppError(429, "The daily LLM budget is used up. Please try again tomorrow.", code="budget_exceeded") from None


@router.get("/usage", dependencies=[Depends(require_role("admin"))], responses=responses(401, 403))
def usage(request: Request) -> dict:
    """Admins: today's spend against the budget, calls, cache hits, p95 latency and the models in use."""
    return assistant_for(request).gateway.usage()
