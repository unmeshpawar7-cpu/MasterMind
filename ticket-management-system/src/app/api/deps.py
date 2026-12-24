"""FastAPI dependencies: services built on the app's engine, and the signed-in user."""
from typing import Annotated

from fastapi import Depends, Request

from app.api.security import require_role
from app.api.services.activity import ActivityService
from app.api.services.auth import AuthService
from app.api.services.categories import CategoryService
from app.api.services.dashboard import DashboardService
from app.api.services.pipeline import PipelineService
from app.api.services.public import PublicService
from app.api.services.tickets import TicketService
from app.api.services.users import UserService


def auth_service(request: Request) -> AuthService:
    client = request.client.host if request.client else ""
    return AuthService(request.app.state.engine, request.app.state.login_limiter, client)


def user_service(request: Request) -> UserService:
    return UserService(request.app.state.engine)


def ticket_service(request: Request) -> TicketService:
    return TicketService(request.app.state.engine)


def category_service(request: Request) -> CategoryService:
    return CategoryService(request.app.state.engine)


def dashboard_service(request: Request) -> DashboardService:
    return DashboardService(request.app.state.engine)


def activity_service(request: Request) -> ActivityService:
    return ActivityService(request.app.state.engine)


def pipeline_service(request: Request) -> PipelineService:
    return PipelineService(request.app.state.engine)


def public_service(request: Request) -> PublicService:
    return PublicService(request.app.state.engine)


Auth = Annotated[AuthService, Depends(auth_service)]
Users = Annotated[UserService, Depends(user_service)]
Tickets = Annotated[TicketService, Depends(ticket_service)]
Categories = Annotated[CategoryService, Depends(category_service)]
Dashboards = Annotated[DashboardService, Depends(dashboard_service)]
Activity = Annotated[ActivityService, Depends(activity_service)]
Pipeline = Annotated[PipelineService, Depends(pipeline_service)]
Public = Annotated[PublicService, Depends(public_service)]

SignedIn = Annotated[dict, Depends(require_role("user"))]
Agent = Annotated[dict, Depends(require_role("clerk"))]
Admin = Annotated[dict, Depends(require_role("admin"))]
