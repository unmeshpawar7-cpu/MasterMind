"""Request and response models for pipeline monitoring and ticket analytics."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.v2.schemas import (DashboardFilters, DaySegment, KeyedSegment, ListQuery, PeriodOut, RequestModel, Segment,
                                UtcDateTime)

RunStatus = Literal["running", "succeeded", "failed", "blocked", "skipped"]
RejectionKind = Literal["duplicate", "contract", "business_rule"]


class RunLogEntry(BaseModel):
    at: str
    stage: str
    message: str


class PipelineRunOut(BaseModel):
    run_id: int
    source_kind: Literal["csv", "json", "api"]
    source_name: str
    source_checksum: str
    status: RunStatus
    strict: bool
    completed_stages: list[str]
    failed_stage: str | None
    error: str | None
    load_attempts: int
    records_read: int
    duplicates: int
    rejected: int
    accepted: int
    inserted: int
    updated: int
    unchanged: int
    failed: int
    metrics: dict | None
    log: list[RunLogEntry]
    triggered_by_username: str | None
    started_at: UtcDateTime
    finished_at: UtcDateTime | None


class PipelineRunPage(BaseModel):
    items: list[PipelineRunOut]
    total: int
    limit: int
    offset: int
    next_offset: int | None


class RejectionOut(BaseModel):
    rejection_id: int
    run_id: int
    row_number: int
    ticket_id: str | None
    kind: RejectionKind
    rule: str
    reason: str
    record: dict[str, str | None]


class RejectionPage(BaseModel):
    items: list[RejectionOut]
    total: int
    limit: int
    offset: int
    next_offset: int | None


class RuleCount(BaseModel):
    kind: RejectionKind
    rule: str
    n: int


class PipelineSummaryOut(BaseModel):
    runs: dict[str, int]
    totals: dict[str, int]
    rejections_by_rule: list[RuleCount]
    recent_runs: list[PipelineRunOut]
    stale_runs: list[int] = Field(description="Runs still 'running' after stale_after_minutes: probably stopped; resume them")
    stale_after_minutes: int


class PipelineSourceOut(BaseModel):
    path: str
    kind: Literal["csv", "json", "api"]
    size_bytes: int
    modified_at: UtcDateTime
    loaded_by_run: int | None


class RunRequest(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"source": "data/inbox/tickets_2026-12-15.csv", "strict": False, "force": False}]})
    source: str = Field(min_length=1, max_length=255, description="A path from GET /api/v2/pipeline/sources")
    strict: bool = Field(False, description="Apply the full course quality gate (25 rows, 24 h freshness)")
    force: bool = Field(False, description="Process it even if this exact content was loaded before")


class WeekCount(BaseModel):
    week_start: date
    created: int
    resolved: int


class LabelCount(BaseModel):
    label: str
    value: int
    query: ListQuery = None


class ResolutionTimes(BaseModel):
    """resolved_tickets and the times count tickets first resolved or closed in the app (their history says when).
    done_tickets counts every ticket resolved or closed now; done_without_history are those that arrived already
    resolved (course data or the pipeline), so they have no resolution time."""
    resolved_tickets: int
    average_hours: float | None
    median_hours: float | None
    average_seconds: int | None = None
    median_seconds: int | None = None
    done_tickets: int = 0
    done_without_history: int = 0
    done_query: ListQuery = None
    imported_query: ListQuery = None
    timed_query: ListQuery = None


class FlowPoint(BaseModel):
    """Tickets created, and tickets resolved in the app, in one day or week of the period."""
    start: date
    end: date
    created: Segment
    resolved: Segment


class WorkloadOut(Segment):
    assignee_id: int | None
    name: str


class CustomerOut(Segment):
    customer_id: int
    name: str


class LabelledSegment(KeyedSegment):
    label: str


class FirstResponseOut(BaseModel):
    buckets: list[LabelledSegment] = Field(description="Time from creation to the first comment by anyone but the reporter")
    responded: int
    median_seconds: int | None


class AnalyticsOut(BaseModel):
    scope: Literal["all", "mine"]
    filters: DashboardFilters
    period: PeriodOut
    flow: list[FlowPoint]
    backlog_trend: list[DaySegment] = Field(description="Unresolved tickets at the end of each day, or of each week when the period is longer than 14 days")
    workload: list[WorkloadOut] = Field(description="Unresolved tickets in the range per assignee")
    first_response: FirstResponseOut
    top_customers: list[CustomerOut]
    weeks: list[WeekCount]
    backlog_age: list[LabelCount]
    by_category: list[LabelCount]
    resolution: ResolutionTimes
