"""Read-only tools the assistant may ask for (Module 21). The model asks; our code checks the arguments and runs them.

Every tool only reads: it cannot change a ticket, so a tricked model can at worst read what a viewer may read.
"""
from decimal import Decimal
from functools import cached_property
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.llm.chunking import build_chunks
from app.llm.search import Retriever

STATUSES = ("new", "in_progress", "pending", "resolved", "closed")
RECORD_FIELDS = ("ticket_id", "customer", "status", "estimate_hours", "opened_on")


def plain(value):
    """A JSON-safe value: dates as ISO text, decimals as numbers (the database gives both)."""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


class CountArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["new", "in_progress", "pending", "resolved", "closed"]


class RecordArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=r"^T-\d{3,6}$")


class SearchArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=2, max_length=500)


TOOL_HELP = {
    "count_by_status": '{"status": one of new, in_progress, pending, resolved, closed}: how many tickets have that status',
    "get_record": '{"key": a ticket ID such as "T-101"}: one ticket\'s customer, status, estimate and opening date',
    "search_handbook": '{"query": words}: the 3 best handbook extracts, each with an id such as "sd-02-sla#1"',
}


class Toolbox:
    """The three tools, over the app's ticket store (Store or SqlRepository) and the handbook."""

    def __init__(self, store, retriever: Retriever | None = None):
        self.store = store
        self._retriever = retriever
        self.tools = {
            "count_by_status": (CountArgs, self.count_by_status),
            "get_record": (RecordArgs, self.get_record),
            "search_handbook": (SearchArgs, self.search_handbook),
        }

    @cached_property
    def retriever(self) -> Retriever:
        return self._retriever or Retriever(build_chunks())

    def names(self) -> list[str]:
        return list(self.tools)

    def run(self, name: str, args: dict) -> dict:
        """Check the arguments with Pydantic, then run the tool. Problems come back as {"error": ...}, never raised."""
        if name not in self.tools:
            return {"error": f"unknown tool {name!r}; the tools are {', '.join(self.tools)}"}
        model, fn = self.tools[name]
        try:
            checked = model.model_validate(args if isinstance(args, dict) else {})
        except ValidationError as err:
            return {"error": f"bad arguments for {name}: {err.errors()[0]['msg']}"}
        return fn(checked)

    def count_by_status(self, args: CountArgs) -> dict:
        return {"status": args.status, "count": len(self.store.list(args.status))}

    def get_record(self, args: RecordArgs) -> dict:
        row = self.store.get(args.key)
        if row is None:
            return {"found": False, "key": args.key}
        return {"found": True, "record": {k: plain(row[k]) for k in RECORD_FIELDS if k in row}}

    def search_handbook(self, args: SearchArgs) -> dict:
        return {"results": [{"id": c.id, "text": c.text} for c in self.retriever.search(args.query, k=3)]}
