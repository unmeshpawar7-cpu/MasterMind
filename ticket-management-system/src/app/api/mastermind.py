"""Local chat alongside the original Module 21 read-only assistant."""
import asyncio
import json

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool

from app.api.deps import SignedIn
from app.api.services.chat import Message, respond
from app.api.services.chat_actions import execute
from app.llm import ollama_chat

router = APIRouter(tags=["assistant"])


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=10, max_length=14000)
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value):
        if not value:
            raise ValueError("Confirmation required")
        return value


@router.get("/health")
async def health(user: SignedIn):
    return await ollama_chat.health()


@router.post("/confirm")
def confirm(body: Confirmation, request: Request, user: SignedIn):
    return execute(request.app.state.engine, user, body.token)


def event(**data):
    return json.dumps(data) + "\n"


@router.post("/chat")
async def chat(body: Message, request: Request, user: SignedIn):
    result = await run_in_threadpool(respond, request.app.state.engine, user, body)
    generate = result.pop("_generate", None)

    async def stream():
        yield event(result=result)
        if generate:
            issue, refs = generate
            produced = False
            slots = getattr(request.app.state, "chat_slots", None)
            if slots is None:
                slots = request.app.state.chat_slots = asyncio.Semaphore(1)
            try:
                if slots.locked():
                    yield event(delta="The local model is busy. Try again shortly.\n")
                else:
                    async with slots:
                        async for step in ollama_chat.suggestions(issue, refs):
                            produced = True
                            yield event(delta=step)
            except (TimeoutError, httpx.HTTPError, httpx.InvalidURL, ValueError, TypeError, AttributeError):
                yield event(delta="Local AI unavailable or timed out. Ticket tools still work.\n", offline=True)
            if not produced:
                yield event(delta="1. Note the exact error and time.\n2. Check if others are affected.\n"
                                  "3. Save your work and retry once. If it persists, raise a ticket.\n")
            if refs:
                yield event(delta="\nFrom the handbook: " + refs[0])
        yield event(done=True)

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
