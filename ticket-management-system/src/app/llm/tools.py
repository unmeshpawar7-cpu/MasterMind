"""Tools the assistant may call (Module 21): read-only, with checked arguments.

Each tool has a name, a description and a Pydantic model for its arguments. The model sees the
descriptions and asks for a tool; OUR code checks the arguments and runs it. Tools never change data.
"""
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.api.store import ID

# Version 2 added pending and closed, and new tickets get 4-digit IDs (T-1000 and up): the tools know both.
STATUSES = ("new", "in_progress", "pending", "resolved", "closed")
ID_PATTERN = r"^T-\d{3,6}$"


class CountArgs(BaseModel):
    status: Literal["new", "in_progress", "pending", "resolved", "closed"]


class RecordArgs(BaseModel):
    key: str = Field(pattern=ID_PATTERN)

    @field_validator("key", mode="before")
    @classmethod
    def capitals(cls, value):
        return value.strip().upper() if isinstance(value, str) else value      # people also write t-101


class SearchArgs(BaseModel):
    query: str = Field(min_length=3, max_length=300)


class Toolbox:
    """The tools, bound to the app's store and the handbook retriever (given, except run())."""

    def __init__(self, store, retriever):
        self.store, self.retriever = store, retriever
        self.specs = {
            "count_by_status": ("How many tickets have one status.", CountArgs, self.count_by_status),
            "get_record": ("One ticket by its ID, e.g. T-101.", RecordArgs, self.get_record),
            "search_handbook": ("The best handbook extracts for a policy or how-to question.", SearchArgs, self.search_handbook),
        }

    def describe(self) -> str:
        """The tool list for the prompt: name, description, JSON schema of the arguments."""
        import json
        return "\n".join(f"- {name}: {desc} Arguments: {json.dumps(model.model_json_schema()['properties'])}"
                         for name, (desc, model, _) in self.specs.items())

    def count_by_status(self, args: CountArgs) -> dict:
        return {"status": args.status, "count": len(self.store.list(args.status))}

    def get_record(self, args: RecordArgs) -> dict:
        row = self.store.get(args.key)
        return {"found": False, ID: args.key} if row is None else {"found": True, **{k: str(v) for k, v in row.items()}}

    def search_handbook(self, args: SearchArgs) -> dict:
        return {"extracts": [{"id": c.id, "text": c.text} for c in self.retriever.search(args.query, k=3)]}

    def run(self, name: str, args: dict) -> dict:
        """Run one tool safely. Never raises: problems come back as {"error": "..."} for the model to read."""
        if name not in self.specs:
            return {"error": f"unknown tool: {name}"}
        _, model, function = self.specs[name]
        try:
            checked = model(**(args or {}))
        except (ValidationError, TypeError) as err:
            msg = err.errors()[0]["msg"] if isinstance(err, ValidationError) else str(err)
            return {"error": f"bad arguments for {name}: {msg}"}
        return function(checked)


def find_id(text: str) -> str | None:
    """An ID in free text, if there is one (used by the offline stand-in)."""
    m = re.search(rf"\b{ID_PATTERN.strip('^$')}\b", text, flags=re.I)
    return m.group(0).upper() if m else None
