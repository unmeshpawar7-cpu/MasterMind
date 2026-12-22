"""Version 2 request and response models.

Requests forbid unknown fields and strip spaces (Module 14). Names differ from v1's models
(TicketIn, TicketOut, Page) so the v1 contract in the OpenAPI document stays exactly as published.
"""
import re
import unicodedata
from datetime import date, datetime
from typing import Annotated, ClassVar, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.api.security import as_utc

Status = Literal["new", "in_progress", "pending", "resolved", "closed"]
Priority = Literal["low", "medium", "high", "critical"]
Role = Literal["user", "viewer", "clerk", "admin"]
UtcDateTime = Annotated[datetime, AfterValidator(as_utc)]

USERNAME_PATTERN = r"^[a-z0-9][a-z0-9_.-]{2,29}$"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def strong_password(value: str) -> str:
    if not (re.search(r"[A-Za-z]", value) and re.search(r"\d", value)):
        raise ValueError("must contain at least one letter and one digit")
    return value


NAME_MARKS = " .'’-"   # allowed between the letters of a name


def proper_name(value: str) -> str:
    """A person's name: letters in any language, with spaces, apostrophes, hyphens and full stops.
    Runs of spaces become one, so "  Jane   Doe " is stored as "Jane Doe"."""
    value = " ".join(value.split())
    if len(value) < 2:
        raise ValueError("must be at least 2 characters")
    if any(not (ch.isalpha() or ch in NAME_MARKS or unicodedata.category(ch).startswith("M")) for ch in value):
        raise ValueError("may contain only letters, spaces, apostrophes, hyphens and full stops")
    if not value[0].isalpha():
        raise ValueError("must start with a letter")
    return value


Password = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(strong_password)]
Username = Annotated[str, Field(pattern=USERNAME_PATTERN, examples=["jane.doe"],
                                description="3-30 characters: lowercase letters, digits, '.', '_' or '-'")]
Email = Annotated[str, Field(max_length=254, pattern=EMAIL_PATTERN, examples=["jane@example.com"])]
FullName = Annotated[str, Field(min_length=2, max_length=100, examples=["Jane Doe"],
                                description="2-100 characters: letters, spaces, apostrophes, hyphens or full stops, "
                                            "starting with a letter"), AfterValidator(proper_name)]


class RequestModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class PatchModel(RequestModel):
    """A partial update: only the fields sent change. Fields not listed in NULLABLE refuse null."""
    NULLABLE: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def no_null_for_required(self):
        nulls = sorted(f for f in self.model_fields_set if getattr(self, f) is None and f not in self.NULLABLE)
        if nulls:
            raise ValueError(f"{', '.join(nulls)} cannot be null")
        return self

    def changes(self) -> dict:
        return self.model_dump(exclude_unset=True)


# ---------------------------------------------------------------- people

class UserBrief(BaseModel):
    user_id: int
    username: str
    full_name: str


class UserOut(BaseModel):
    user_id: int
    username: str
    email: str | None
    full_name: str
    role: Role
    is_active: bool
    created_at: UtcDateTime
    updated_at: UtcDateTime


class AgentOut(UserBrief):
    role: Role


class UserPage(BaseModel):
    items: list[UserOut]
    total: int
    limit: int
    offset: int
    next_offset: int | None


class RegisterIn(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"username": "jane.doe", "email": "jane@example.com", "full_name": "Jane Doe", "password": "jane-pass-1"}]})
    username: Username
    email: Email
    full_name: FullName
    password: Password

    @field_validator("username", "email", mode="before")
    @classmethod
    def lowercase(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class LoginIn(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"username": "admin", "password": "your-password"}]})
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut


class ProfileUpdate(PatchModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"full_name": "Jane Q. Doe"}]})
    NULLABLE = frozenset({"email"})
    full_name: FullName | None = None
    email: Email | None = None

    @field_validator("email", mode="before")
    @classmethod
    def lowercase(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class PasswordChange(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"current_password": "your-password", "new_password": "new-pass-2"}]})
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class UserCreate(RegisterIn):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"username": "alex.agent", "email": "alex@example.com", "full_name": "Alex Agent",
         "password": "alex-pass-1", "role": "clerk"}]})
    email: Email | None = None
    role: Role = "user"


class UserAdminUpdate(ProfileUpdate):
    model_config = ConfigDict(json_schema_extra={"examples": [{"role": "viewer", "is_active": True}]})
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = None


# ---------------------------------------------------------------- categories

class CategoryOut(BaseModel):
    category_id: int
    name: str
    description: str | None
    is_active: bool
    ticket_count: int


class CategoryIn(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"name": "Printers", "description": "Printing and scanning"}]})
    name: str = Field(min_length=2, max_length=50)
    description: str | None = Field(None, max_length=200)


class CategoryUpdate(PatchModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"description": "Printers, scanners and copiers"}]})
    NULLABLE = frozenset({"description"})
    name: str | None = Field(None, min_length=2, max_length=50)
    description: str | None = Field(None, max_length=200)
    is_active: bool | None = None


# ---------------------------------------------------------------- tickets

class CategoryBrief(BaseModel):
    category_id: int
    name: str


class TicketDetail(BaseModel):
    ticket_id: str
    title: str | None
    description: str | None
    customer: str
    estimate_hours: float
    opened_on: date
    status: Status
    priority: Priority
    notes: str | None
    category: CategoryBrief | None
    reporter: UserBrief | None
    assignee: UserBrief | None
    comment_count: int
    created_at: UtcDateTime
    updated_at: UtcDateTime

    @classmethod
    def from_row(cls, row: dict, show_notes: bool = True) -> "TicketDetail":
        """show_notes=False blanks the internal notes, which only support agents and admins may read."""
        def person(prefix: str) -> UserBrief | None:
            if row[f"{prefix}_id"] is None:
                return None
            return UserBrief(user_id=row[f"{prefix}_id"], username=row[f"{prefix}_username"],
                             full_name=row[f"{prefix}_full_name"])

        category = (CategoryBrief(category_id=row["category_id"], name=row["category_name"])
                    if row["category_id"] is not None else None)
        return cls(**{k: row[k] for k in ("ticket_id", "title", "description", "customer", "estimate_hours",
                                          "opened_on", "status", "priority", "comment_count",
                                          "created_at", "updated_at")},
                   notes=row["notes"] if show_notes else None,
                   category=category, reporter=person("reporter"), assignee=person("assignee"))


class TicketPage(BaseModel):
    items: list[TicketDetail]
    total: int
    limit: int
    offset: int
    next_offset: int | None


Title = Annotated[str, Field(min_length=3, max_length=200)]
Description = Annotated[str, Field(max_length=10_000)]


class TicketCreate(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"title": "Laptop screen flickers", "description": "The screen flickers after the latest update.",
         "priority": "high", "category_id": 1}]})
    title: Title
    description: Description | None = None
    priority: Priority = "medium"
    category_id: int | None = None
    # Support agents only:
    customer: str | None = Field(None, min_length=1, max_length=100)
    estimate_hours: float | None = Field(None, ge=0, le=99_999)
    opened_on: date | None = None
    status: Status | None = None
    assignee_id: int | None = None


class TicketPatch(PatchModel):
    """Send only the fields to change. null clears category_id, assignee_id, description or notes."""
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "in_progress", "priority": "critical"}]})
    NULLABLE = frozenset({"category_id", "assignee_id", "description", "notes"})

    title: Title | None = None
    description: Description | None = None
    priority: Priority | None = None
    category_id: int | None = None
    customer: str | None = Field(None, min_length=1, max_length=100)
    estimate_hours: float | None = Field(None, ge=0, le=99_999)
    opened_on: date | None = None
    status: Status | None = None
    assignee_id: int | None = None
    notes: str | None = Field(None, max_length=10_000)


class AssignIn(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"assignee_id": 2}]})
    assignee_id: int | None = Field(description="A support agent's or admin's user_id; null unassigns")


class CommentIn(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [
        {"body": "I restarted the laptop and the problem is still there."}]})
    body: str = Field(min_length=1, max_length=5_000)


class CommentOut(BaseModel):
    comment_id: int
    ticket_id: str
    body: str
    author: UserBrief
    created_at: UtcDateTime

    @classmethod
    def from_row(cls, row: dict) -> "CommentOut":
        return cls(comment_id=row["comment_id"], ticket_id=row["ticket_id"], body=row["body"],
                   created_at=row["created_at"],
                   author=UserBrief(user_id=row["author_id"], username=row["author_username"],
                                    full_name=row["author_full_name"]))


class ActivityOut(BaseModel):
    activity_id: int
    ticket_id: str
    action: str
    field: str | None
    old_value: str | None
    new_value: str | None
    actor: UserBrief | None
    created_at: UtcDateTime

    @classmethod
    def from_row(cls, row: dict) -> "ActivityOut":
        actor = (UserBrief(user_id=row["actor_id"], username=row["actor_username"],
                           full_name=row["actor_full_name"]) if row["actor_id"] is not None else None)
        return cls(**{k: row[k] for k in ("activity_id", "ticket_id", "action", "field", "old_value",
                                          "new_value", "created_at")}, actor=actor)


class ActivityPage(BaseModel):
    items: list[ActivityOut]
    total: int
    limit: int
    offset: int
    next_offset: int | None


# ---------------------------------------------------------------- dashboards

class DashboardCounts(BaseModel):
    total: int
    open: int
    high_priority_open: int
    assigned_to_me: int
    unassigned_open: int


class DashboardFilters(BaseModel):
    status: str | None = None
    priority: str | None = None


class RecentTicket(BaseModel):
    """A ticket named in the recent activity, as it is now."""
    title: str
    status: str
    priority: str
    assignee: UserBrief | None

    @classmethod
    def from_row(cls, row: dict) -> "RecentTicket":
        assignee = (UserBrief(user_id=row["assignee_id"], username=row["assignee_username"],
                              full_name=row["assignee_full_name"]) if row["assignee_id"] is not None else None)
        return cls(title=row["title"], status=row["status"], priority=row["priority"], assignee=assignee)


class DashboardOut(BaseModel):
    scope: Literal["all", "mine"]
    filters: DashboardFilters
    counts: DashboardCounts
    by_status: dict[str, int]
    by_priority: dict[str, int]
    recent_activity: list[ActivityOut]
    tickets: dict[str, RecentTicket]


class UsersOverview(BaseModel):
    by_role: dict[str, int]
    active: int
    inactive: int


class Workload(BaseModel):
    user_id: int
    username: str
    full_name: str
    open_assigned: int


class CategoryCount(BaseModel):
    category: str
    n: int


class AdminOverviewOut(BaseModel):
    users: UsersOverview
    workload: list[Workload]
    by_category: list[CategoryCount]


def next_offset(offset: int, limit: int, total: int) -> int | None:
    return offset + limit if offset + limit < total else None
