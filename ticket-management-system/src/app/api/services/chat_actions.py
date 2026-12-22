"""Signed five-minute proposals. The assistant cannot call the confirmation endpoint."""
import hashlib
import json
from time import time

import jwt
from sqlalchemy import insert, update
from sqlalchemy.exc import IntegrityError

from app.api.errors import AppError, forbidden
from app.api.permissions import editable_fields
from app.api.security import has_role, secret
from app.api.services.tickets import TicketService
from app.api.v2.schemas import TicketCreate, TicketPatch
from app.schema import assistant_actions as receipts

AUDIENCE = "mastermind-confirm"


def version(row):
    # SQLite timestamps can have one-second granularity. Include the current values as well.
    return hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()


def authorize(user, ticket, operation, data):
    if operation == "delete":
        if not has_role(user, "admin"):
            raise forbidden("Only admins can delete tickets.")
    elif ticket and not set(data) <= editable_fields(user, ticket):
        raise forbidden("Your role cannot make this change.")


def preview(user, request_id, operation, data, fields, ticket=None):
    authorize(user, ticket, operation, data)
    key = ticket["ticket_id"] if ticket else ""
    claims = {"aud": AUDIENCE, "actor": user["user_id"], "exp": int(time()) + 300,
              "rid": str(request_id), "op": operation, "data": data, "key": key,
              "version": version(ticket) if ticket else ""}
    label = operation.capitalize() + " " + (key or "ticket")
    return {"text": "Review this change. Nothing has been saved yet.",
            "preview": {"title": label, "fields": fields,
                        "token": jwt.encode(claims, secret(), algorithm="HS256")}}


def execute(engine, user, token):
    try:
        claims = jwt.decode(token, secret(), algorithms=["HS256"], audience=AUDIENCE,
                            options={"require": ["exp", "actor", "op", "rid", "data", "key", "version"]})
    except jwt.InvalidTokenError:
        raise AppError(400, "Invalid or expired preview. Request a new one.") from None
    actor = user["user_id"]
    if claims["actor"] != actor:
        raise forbidden("This preview belongs to another account.")
    op, key, data = claims["op"], claims["key"], claims["data"]
    rid = claims["rid"]
    try:
        with engine.begin() as conn:
            conn.execute(insert(receipts).values(actor_id=actor, request_id=rid,
                                                 operation=op, ticket_id=key or ""))
            service = TicketService(engine, conn)
            if op == "create":
                row = service.create(user, TicketCreate.model_validate(data).model_dump(exclude_unset=True))
                key = row["ticket_id"]
                conn.execute(update(receipts).where(receipts.c.actor_id == actor,
                                                    receipts.c.request_id == rid).values(ticket_id=key))
            else:
                ticket = service._visible_ticket(conn, user, key)
                authorize(user, ticket, op, data)
                if version(ticket) != claims["version"]:
                    raise AppError(409, "The ticket changed. Review it again.")
                if op == "delete":
                    service.delete(user, key)
                    return {"text": f"Deleted {key}.", "deleted": True}
                row = service.update(user, key, TicketPatch.model_validate(data).model_dump(exclude_unset=True))
    except IntegrityError:
        raise AppError(409, "This change was already confirmed or conflicts with another change. Check your tickets.") from None
    return {"text": f"{key} was {'created' if op == 'create' else 'updated'}.", "ticket": key}
