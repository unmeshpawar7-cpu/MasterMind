// The same rules the server enforces (app/api/permissions.py), used only to show the right controls.
import { session } from "./api.js";

export const REPORTER_FIELDS = ["title", "description", "category_id", "priority"];

export function isReporter(ticket) {
  const user = session.user;
  return Boolean(user && ticket.reporter && ticket.reporter.user_id === user.user_id);
}

export function canEdit(ticket) {
  return session.hasRole("clerk") || (isReporter(ticket) && ticket.status !== "closed");
}

export function canComment(ticket) {
  return session.hasRole("clerk") || isReporter(ticket);
}
