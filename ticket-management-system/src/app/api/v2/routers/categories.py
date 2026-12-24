"""Ticket categories: everyone signed in reads the active ones; admins manage them."""
from fastapi import APIRouter, Query, Response

from app.api.deps import Admin, Categories, SignedIn
from app.api.errors import AppError, responses
from app.api.limits import RecordId
from app.api.security import has_role
from app.api.v2.schemas import CategoryIn, CategoryOut, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["v2: categories"])


@router.get("", response_model=list[CategoryOut], responses=responses(401))
def list_categories(user: SignedIn, categories: Categories,
                    include_inactive: bool = Query(False, description="Admins only")) -> list[dict]:
    return categories.list(include_inactive and has_role(user, "admin"))


@router.post("", response_model=CategoryOut, status_code=201, responses=responses(401, 403, 409))
def create_category(body: CategoryIn, admin: Admin, categories: Categories, response: Response) -> dict:
    category = categories.create(body.name, body.description)
    response.headers["Location"] = f"/api/v2/categories/{category['category_id']}"
    return category


@router.patch("/{category_id}", response_model=CategoryOut, responses=responses(400, 401, 403, 404, 409))
def update_category(category_id: RecordId, body: CategoryUpdate, admin: Admin, categories: Categories) -> dict:
    changes = body.changes()
    if not changes:
        raise AppError(400, "Send at least one field to change")
    return categories.update(category_id, changes)


@router.delete("/{category_id}", status_code=204, responses=responses(401, 403, 404, 409))
def delete_category(category_id: RecordId, admin: Admin, categories: Categories) -> Response:
    """Delete an unused category; a category in use can only be deactivated."""
    categories.delete(category_id)
    return Response(status_code=204)
