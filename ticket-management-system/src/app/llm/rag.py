"""Ask the handbook (Module 20): retrieve, prompt, call the LLM, and get a structured answer back."""
import json
import re

from pydantic import BaseModel, ValidationError

from app.llm.chunking import Chunk
from app.llm.client import Reply


class Answer(BaseModel):
    answer: str
    sources: list[str]
    confident: bool


SYSTEM = (
    "You answer questions from the team using ONLY the handbook extracts you are given.\n"
    "Rules: quote numbers and names exactly as written; never use outside knowledge; if the extracts don't "
    "answer the question, say so and set confident to false.\n"
    'Reply with JSON only, no other text: {"answer": "...", "sources": ["<extract id>", ...], "confident": true}'
)
FALLBACK = Answer(answer="Sorry, I couldn't answer that. Please check the handbook or ask your lead.", sources=[], confident=False)


def build_prompt(question: str, chunks: list[Chunk]) -> str:
    """The user message: numbered extracts, then the question."""
    # TODO 3: lines = ["Handbook extracts:"] + [f"[{c.id}] {c.text}" for c in chunks]
    #   then an empty line, then f"Question: {question}"; join with "\n" and return.
    lines = ["Handbook extracts:"] + [f"[{c.id}] {c.text}" for c in chunks]
    return "\n".join(lines + ["", f"Question: {question}"])


def parse_answer(text: str, allowed: set[str]) -> Answer:
    """JSON text -> Answer; strips ``` fences; keeps only sources that were really given (given)."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    answer = Answer.model_validate_json(cleaned)
    answer.sources = [s for s in answer.sources if s in allowed]
    return answer


def ask(question: str, retriever, llm, k: int = 3) -> tuple[Answer, Reply | None, list[Chunk]]:
    """Retrieve k chunks, ask the LLM, parse its JSON. One retry if the JSON is broken; then a safe fallback."""
    chunks = retriever.search(question, k=k)
    allowed = {c.id for c in chunks}
    prompt = build_prompt(question, chunks)
    # TODO 4: reply = llm.complete(SYSTEM, prompt); try parse_answer(reply.text, allowed) and return (answer, reply, chunks).
    #   On ValidationError: try once more with prompt + "\n\nYour last reply was not valid JSON. Reply with JSON only."
    #   If that fails too, return (FALLBACK, reply, chunks).
    reply = None
    for attempt in (prompt, prompt + "\n\nYour last reply was not valid JSON. Reply with JSON only."):
        reply = llm.complete(SYSTEM, attempt)
        try:
            return parse_answer(reply.text, allowed), reply, chunks
        except ValidationError:
            continue
    return FALLBACK, reply, chunks


def to_json(answer: Answer) -> str:
    return json.dumps(answer.model_dump(), ensure_ascii=False)
