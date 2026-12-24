"""Ticket categories: everyone reads the active ones; admins manage them."""
from sqlalchemy.engine import Engine

from app.api.errors import AppError, conflict, not_found
from app.api.repositories import categories as categories_repo


class CategoryService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def list(self, include_inactive: bool = False) -> list[dict]:
        with self.engine.connect() as conn:
            return categories_repo.list_all(conn, include_inactive)

    def create(self, name: str, description: str | None) -> dict:
        with conflict(f"A category called {name} already exists"), self.engine.begin() as conn:
            if categories_repo.name_in_use(conn, name):
                raise AppError(409, f"A category called {name} already exists")
            category_id = categories_repo.create(conn, name, description)
            return categories_repo.get(conn, category_id)

    def update(self, category_id: int, changes: dict) -> dict:
        with conflict("A category with that name already exists"), self.engine.begin() as conn:
            if categories_repo.get(conn, category_id) is None:
                raise not_found(f"Category {category_id}")
            if "name" in changes and categories_repo.name_in_use(conn, changes["name"], category_id):
                raise AppError(409, f"A category called {changes['name']} already exists")
            if changes:
                categories_repo.update_fields(conn, category_id, changes)
            return categories_repo.get(conn, category_id)

    def delete(self, category_id: int) -> None:
        """Only an unused category can be deleted; a used one can be deactivated instead."""
        with conflict("A ticket has just started using this category; deactivate it instead"), self.engine.begin() as conn:
            category = categories_repo.get(conn, category_id)
            if category is None:
                raise not_found(f"Category {category_id}")
            if category["ticket_count"]:
                raise AppError(409, f"{category['name']} is used by {category['ticket_count']} ticket(s); "
                                    "deactivate it instead")
            categories_repo.remove(conn, category_id)
