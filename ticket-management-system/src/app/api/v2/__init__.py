"""API version 2: ticket management, side by side with v1 (Module 14's versioning rule)."""
from fastapi import APIRouter

from app.api.v2.routers import auth, categories, dashboard, pipeline, public, tickets, users

PREFIX = "/api/v2"

router = APIRouter(prefix=PREFIX)
for module in (public, auth, users, tickets, categories, dashboard, pipeline):
    router.include_router(module.router)
