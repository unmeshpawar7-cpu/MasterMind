"""What the database can hold: shared types, so a value it cannot store is a clear 422 and never a 500."""
import math
import unicodedata
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator

MAX_HOURS = 99_999.9               # tickets.estimate_hours is NUMERIC(6, 1)
MAX_ID = 2_147_483_647             # the largest INTEGER in PostgreSQL
ID_DIGITS = r"\d{1,9}"              # an ID inside a text parameter ("me", "none" or a number)


def storable_hours(value: float) -> float:
    if not math.isfinite(value) or value > MAX_HOURS:
        raise ValueError(f"must be a number up to {MAX_HOURS}")
    return value


def visible(value: str) -> str:
    """Text a person can see: not only spaces, control characters or zero-width characters."""
    if value and all(unicodedata.category(ch)[0] in "CZ" for ch in value):
        raise ValueError("must contain visible text")
    return value


class SafeText(BaseModel):
    """A request whose text fields refuse the NUL character: PostgreSQL text cannot hold it."""

    @field_validator("*", mode="before")
    @classmethod
    def no_null_character(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("contains a character that is not allowed")
        return value


Hours = Annotated[float, Field(ge=0), AfterValidator(storable_hours)]
RecordId = Annotated[int, Field(ge=0, le=MAX_ID)]
