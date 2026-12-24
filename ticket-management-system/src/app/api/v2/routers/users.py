"""User administration (admins) and the list of people a ticket can be assigned to (agents)."""
from fastapi import APIRouter, Query, Response

from app.api.deps import Admin, Agent, Users
from app.api.errors import AppError, responses
from app.api.limits import MAX_ID, RecordId
from app.api.v2.schemas import AgentOut, Role, UserAdminUpdate, UserCreate, UserOut, UserPage, next_offset

router = APIRouter(prefix="/users", tags=["v2: users"])


@router.get("", response_model=UserPage, responses=responses(401, 403))
def list_users(admin: Admin, users: Users,
               q: str | None = Query(None, max_length=100, description="Search username, name or email"),
               role: Role | None = None,
               is_active: bool | None = None,
               limit: int = Query(20, ge=1, le=100),
               offset: int = Query(0, ge=0, le=MAX_ID)) -> UserPage:
    rows, total = users.search(q=q, role=role, is_active=is_active, limit=limit, offset=offset)
    return UserPage(items=rows, total=total, limit=limit, offset=offset,
                    next_offset=next_offset(offset, limit, total))


@router.get("/assignable", response_model=list[AgentOut], responses=responses(401, 403))
def assignable(agent: Agent, users: Users) -> list[dict]:
    """Active support agents and admins."""
    return users.assignable()


@router.post("", response_model=UserOut, status_code=201, responses=responses(401, 403, 409))
def create_user(body: UserCreate, admin: Admin, users: Users, response: Response) -> dict:
    account = users.create(**body.model_dump())
    response.headers["Location"] = f"/api/v2/users/{account['user_id']}"
    return account


@router.get("/{user_id}", response_model=UserOut, responses=responses(401, 403, 404))
def get_user(user_id: RecordId, admin: Admin, users: Users) -> dict:
    return users.get(user_id)


@router.patch("/{user_id}", response_model=UserOut, responses=responses(400, 401, 403, 404, 409))
def update_user(user_id: RecordId, body: UserAdminUpdate, admin: Admin, users: Users) -> dict:
    """Change details, role, active status or password. Users are deactivated, never deleted."""
    changes = body.changes()
    if not changes:
        raise AppError(400, "Send at least one field to change")
    return users.admin_update(admin, user_id, changes)
