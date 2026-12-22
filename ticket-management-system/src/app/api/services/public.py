"""The landing page's public overview: totals only, never a ticket, a person or a comment."""
from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from app.api.repositories import categories as categories_repo
from app.api.sla import UNRESOLVED, load_targets
from app.config import get_settings
from app.schema import tickets


class PublicService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def overview(self) -> dict:
        """Service categories and SLA targets always; ticket totals only while PUBLIC_STATS is on."""
        settings = get_settings()
        with self.engine.connect() as conn:
            by_status = dict(conn.execute(select(tickets.c.status, func.count()).group_by(tickets.c.status)).all())
            active = categories_repo.list_all(conn, include_inactive=False)
            targets = load_targets(conn)
        show = settings["public_stats"]
        total = sum(by_status.values())
        unresolved = sum(by_status.get(s, 0) for s in UNRESOLVED)
        return {
            "tickets": {"total": total, "unresolved": unresolved, "resolved": total - unresolved} if show else None,
            "categories": [{"category_id": c["category_id"], "name": c["name"], "description": c["description"],
                            "tickets": c["ticket_count"] if show else None} for c in active],
            "sla_target_hours": targets,
            "registration_open": settings["allow_registration"],
            "api_docs": settings["api_docs"],
        }
