// The dashboard: headline counts, tickets by status and priority, recent activity.
import { api, session } from "../api.js";
import { navigate } from "../router.js";
import {
  PRIORITY_LABELS, STATUS_LABELS, describeActivity, emptyState, errorState, h, loading, meterList, personName, timeEl,
} from "../ui.js";

function tile(label, value, href) {
  const body = [h("div", { class: "tile-label" }, label), h("div", { class: "tile-value" }, Number(value).toLocaleString())];
  return href ? h("a", { class: "tile", href }, body) : h("div", { class: "tile" }, body);
}

export function activityList(items, { showTicket = true } = {}) {
  if (!items.length) return emptyState("No activity yet.");
  return h("ul", { class: "timeline" }, items.map((item) => h("li", { class: "activity-item" },
    h("div", {},
      h("strong", {}, personName(item.actor, "System")), " ",
      describeActivity(item),
      showTicket && item.action !== "deleted"
        ? [" on ", h("a", { href: `#/tickets/${encodeURIComponent(item.ticket_id)}` }, item.ticket_id)]
        : showTicket ? ` (${item.ticket_id})` : null),
    h("span", { class: "muted small" }, timeEl(item.created_at)))));
}

export async function dashboardView(ctx) {
  const { view } = ctx;
  view.append(loading());
  let data;
  try {
    data = await api("/dashboard");
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error, () => { view.replaceChildren(); dashboardView(ctx); }));
    return;
  }
  if (!ctx.isCurrent()) return;
  const user = session.user;
  const mine = data.scope === "mine";
  const list = (query) => `#/tickets?${new URLSearchParams(query)}`;
  const s = data.by_status;
  const tiles = [
    tile(mine ? "My tickets" : "Total tickets", data.counts.total, list({})),
    tile("Open", s.new, list({ status: "new" })),
    tile("In progress", s.in_progress, list({ status: "in_progress" })),
    tile("Pending", s.pending, list({ status: "pending" })),
    tile("Resolved", s.resolved, list({ status: "resolved" })),
    tile("Closed", s.closed, list({ status: "closed" })),
    tile("High priority, still open", data.counts.high_priority_open, list({ open_only: "true", sort: "priority", order: "desc" })),
    session.hasRole("clerk")
      ? tile("Assigned to me, still open", data.counts.assigned_to_me, list({ assignee: "me", open_only: "true" }))
      : tile("Waiting for an agent", data.counts.unassigned_open, list({ assignee: "none", open_only: "true" })),
  ];

  const statusRows = Object.entries(STATUS_LABELS).map(([key, label]) => ({ key, label, value: s[key] || 0 }));
  const priorityRows = Object.entries(PRIORITY_LABELS).map(([key, label]) => ({ key, label, value: data.by_priority[key] || 0 }));

  view.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", {}, `Hello, ${user.full_name}`),
        h("p", { class: "muted" }, mine ? "Your tickets at a glance." : "Every ticket in the system at a glance.")),
      h("a", { class: "button primary", href: "#/tickets/new" }, "New ticket")),
    h("section", { class: "tiles", "aria-label": "Ticket counts" }, tiles),
    h("div", { class: "grid grid-2" },
      h("section", { class: "card" }, h("h2", {}, "Tickets by status"),
        meterList(statusRows, { onSelect: (row) => navigate(list({ status: row.key })) })),
      h("section", { class: "card" }, h("h2", {}, "Tickets by priority"),
        meterList(priorityRows, { onSelect: (row) => navigate(list({ priority: row.key })) }))),
    h("section", { class: "card" }, h("h2", {}, "Recent activity"), activityList(data.recent_activity)));
}
