"""The data contract for tickets, in code. The human version is contracts/tickets.md.

Row rules (Pydantic): every single row must pass, or it goes to quarantine.
Table rules (Pandera): the accepted rows, taken together, must pass, or the batch stops.
"""
from datetime import date
from typing import Literal

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

CONTRACT_VERSION = "1.0"
ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"
FIELDS = [ID, PARTY, NUM, DATE, "status"]
STATUSES = ['new', 'in_progress', 'resolved']
WINDOW_START, WINDOW_END = date(2026, 1, 1), date(2028, 12, 31)


class TicketRow(BaseModel):
    """What one ticket must look like."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # TODO 1: declare the five fields with their rules:
    #   ticket_id: str matching the pattern r"^T-\d{3}$"
    #   customer: str, 1 to 100 characters
    #   estimate_hours: float, >= 0, and NaN not allowed (allow_inf_nan=False)
    #   opened_on: date
    #   status: one of ['new', 'in_progress', 'resolved'] (Literal[...])
    ticket_id: str
    customer: str
    estimate_hours: float
    opened_on: date
    status: str

    # TODO 2: a @field_validator("opened_on") (a @classmethod) that raises
    #         ValueError("outside the contract window ...") when the date is
    #         before WINDOW_START or after WINDOW_END, and otherwise returns it


class TicketTable(pa.DataFrameModel):
    """What the accepted rows must look like together."""

    # TODO 3: the same rules for the whole table, with pa.Field(...):
    #   ticket_id: unique=True, str_matches=r"^T-\d{3}$"
    #   customer: str_length={"min_value": 1, "max_value": 100}
    #   estimate_hours: ge=0
    #   opened_on: ge=pd.Timestamp(WINDOW_START), le=pd.Timestamp(WINDOW_END)
    #   status: isin=STATUSES
    ticket_id: Series[str]
    customer: Series[str]
    estimate_hours: Series[float]
    opened_on: Series[pa.DateTime]
    status: Series[str]

    class Config:
        strict = True    # no missing and no extra columns
        coerce = True    # convert to the declared types first


def validate_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Check every row against TicketRow. Return (good rows, quarantined rows with their errors)."""
    good, bad = [], []
    for record in df.to_dict(orient="records"):
        data = {k: (None if pd.isna(record.get(k)) else record.get(k)) for k in FIELDS}
        if isinstance(data[DATE], pd.Timestamp):
            data[DATE] = data[DATE].date()
        try:
            good.append(TicketRow.model_validate(data).model_dump())
        except ValidationError as err:
            reasons = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in err.errors())
            bad.append({**{k: record.get(k) for k in FIELDS}, "errors": reasons})
    good_df = pd.DataFrame(good, columns=FIELDS)
    good_df[DATE] = pd.to_datetime(good_df[DATE])
    return good_df, pd.DataFrame(bad, columns=FIELDS + ["errors"])


def validate_table(df: pd.DataFrame) -> list[str]:
    """Check the accepted rows against TicketTable. An empty list means the table passes."""
    try:
        TicketTable.validate(df, lazy=True)
        return []
    except pa.errors.SchemaErrors as err:
        cases = err.failure_cases
        return [f"{row.column}: {row.check} ({row.failure_case})" for row in cases.itertuples()]
