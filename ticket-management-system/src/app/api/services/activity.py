"""The activity monitor: every change on every ticket, newest first (admins)."""
from sqlalchemy.engine import Engine

from app.api.repositories import activity as activity_repo


class ActivityService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def recent(self, **filters) -> tuple[list[dict], int]:
        with self.engine.connect() as conn:
            return activity_repo.recent(conn, **filters)
