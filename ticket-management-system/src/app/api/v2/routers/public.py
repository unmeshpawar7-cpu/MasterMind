"""The landing page's overview: no sign-in needed, and nothing in it identifies a ticket or a person."""
from fastapi import APIRouter

from app.api.deps import Public
from app.api.v2.schemas import PublicOverviewOut

router = APIRouter(tags=["v2: public"])


@router.get("/public/overview", response_model=PublicOverviewOut)
def overview(public: Public) -> dict:
    """Ticket totals (while PUBLIC_STATS is on: by default everywhere but production), the active service categories,
    the SLA target hours per priority, and whether self-registration and the API docs are open."""
    return public.overview()
