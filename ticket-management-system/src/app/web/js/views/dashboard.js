// The dashboard: status and priority filters, headline counts, charts, recent activity and ticket analytics.
import { api, displayName, refreshUser, session } from "../api.js";
import { currentQuery, navigate, replaceQuery } from "../router.js";
import {
  PRIORITY_COLORS, PRIORITY_LABELS, STATUS_COLORS, STATUS_LABELS, barChart, chartCard, clear, columnChart, describeActivity,
  emptyState, errorState, formatDateTime, h, icon, kpiCard, loading, personName, priorityBadge, select, statusBadge, timeEl,
} from "../ui.js";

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

const ticketHref = (id) => `#/tickets/${encodeURIComponent(id)}`;
const percentOf = (value, total) => (total ? `${Math.round((value / total) * 100)}%` : "0%");

// The latest changes, one row each, with the ticket as it is now (a deleted ticket has no current details).
function activityTable(items, tickets) {
  if (!items.length) return emptyState("No activity matches these filters.");
  const cell = (label, ...content) => h("td", { "data-label": label }, ...content);
  return h("div", { class: "table-wrap" }, h("table", { class: "responsive activity-table" },
    h("thead", {}, h("tr", {}, ["Ticket", "Title and activity", "Status", "Priority", "Assigned to", "When", "Action"]
      .map((name) => h("th", { scope: "col" }, name)))),
    h("tbody", {}, items.map((item) => {
      const ticket = tickets[item.ticket_id];
      const what = h("span", { class: "muted" }, h("strong", {}, personName(item.actor, "System")), " ", describeActivity(item));
      return h("tr", {},
        h("td", { class: "id", "data-label": "Ticket" }, ticket ? h("a", { href: ticketHref(item.ticket_id) }, item.ticket_id) : item.ticket_id),
        h("td", { class: "title-cell" }, ticket ? h("a", { href: ticketHref(item.ticket_id) }, ticket.title) : h("em", {}, "Deleted ticket"), what),
        cell("Status", ticket ? statusBadge(ticket.status) : "—"),
        cell("Priority", ticket ? priorityBadge(ticket.priority) : "—"),
        cell("Assigned to", ticket ? personName(ticket.assignee, "Unassigned") : "—"),
        cell("When", h("time", { datetime: item.created_at, class: "nowrap" }, formatDateTime(item.created_at))),
        cell("Action", ticket ? h("a", { class: "button small-button", href: ticketHref(item.ticket_id) }, "View") : "—"));
    }))));
}

export async function dashboardView(ctx) {
  const { view } = ctx;
  const query = currentQuery();
  const filters = {
    status: STATUS_LABELS[query.get("status")] ? query.get("status") : "",
    priority: PRIORITY_LABELS[query.get("priority")] ? query.get("priority") : "",
  };
  const user = session.user;
  const greeting = h("h1", {}, `Hello, ${displayName(user)}`);
  // Greet by the name the server holds now, even if it changed since sign-in.
  refreshUser().then((me) => { greeting.textContent = `Hello, ${displayName(me)}`; }).catch(() => {});
  const content = h("div", { class: "stack" });
  const showing = h("span", { class: "muted small", "aria-live": "polite" });
  const statusSelect = select("status", [["", "All statuses"], ...Object.entries(STATUS_LABELS)], filters.status, { "aria-label": "Status" });
  const prioritySelect = select("priority", [["", "All priorities"], ...Object.entries(PRIORITY_LABELS)], filters.priority, { "aria-label": "Priority" });
  const reset = h("button", { type: "button", class: "ghost" }, "Clear filters");
  let request = 0;

  async function load() {
    const mine = ++request;
    const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v));
    replaceQuery(filters);
    reset.disabled = !filters.status && !filters.priority;
    clear(content, loading());
    let data;
    try {
      data = await api(`/dashboard${params.toString() ? `?${params}` : ""}`);
    } catch (error) {
      if (ctx.isCurrent() && mine === request) clear(content, errorState(error, load));
      return;
    }
    if (!ctx.isCurrent() || mine !== request) return;
    const filtered = Boolean(filters.status || filters.priority);
    showing.textContent = `${data.counts.total.toLocaleString()} ${data.counts.total === 1 ? "ticket" : "tickets"}${filtered ? " match these filters" : ""}`;
    clear(content, ...summarySections(data), analyticsSection(ctx, params, () => mine === request));
  }

  function summarySections(data) {
    const mine = data.scope === "mine";
    const chosen = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
    const list = (extra) => `#/tickets?${new URLSearchParams({ ...chosen, ...extra })}`;
    const s = data.by_status;
    const total = data.counts.total;
    const share = (value, meaning) => `${percentOf(value, total)} of ${mine ? "your" : "all"} tickets · ${meaning}`;
    const done = s.resolved + s.closed;
    const cards = [
      kpiCard({ label: mine ? "My tickets" : "Total tickets", value: total, iconName: "inbox", tone: "slate", href: list({}),
        sub: `${data.counts.open.toLocaleString()} open · ${done.toLocaleString()} resolved or closed` }),
      kpiCard({ label: "Open", value: s.new, iconName: "open", tone: "blue", href: list({ status: "new" }), sub: share(s.new, "not started yet") }),
      kpiCard({ label: "In progress", value: s.in_progress, iconName: "progress", tone: "teal", href: list({ status: "in_progress" }),
        sub: share(s.in_progress, "being worked on") }),
      kpiCard({ label: "Pending", value: s.pending, iconName: "pending", tone: "amber", href: list({ status: "pending" }),
        sub: share(s.pending, "on hold, waiting for information") }),
      kpiCard({ label: "Resolved", value: s.resolved, iconName: "resolved", tone: "green", href: list({ status: "resolved" }),
        sub: share(s.resolved, "fixed, not yet closed") }),
      kpiCard({ label: "Closed", value: s.closed, iconName: "closed", tone: "grey", href: list({ status: "closed" }), sub: share(s.closed, "finished") }),
      kpiCard({ label: "High priority, still open", value: data.counts.high_priority_open, iconName: "alert", tone: "red",
        href: list({ open_only: "true", sort: "priority", order: "desc" }), sub: "High or critical, not yet resolved" }),
      session.hasRole("clerk")
        ? kpiCard({ label: "Assigned to me, still open", value: data.counts.assigned_to_me, iconName: "userCheck", tone: "violet",
          href: list({ assignee: "me", open_only: "true" }), sub: "Open tickets in your own queue" })
        : kpiCard({ label: "Waiting for an agent", value: data.counts.unassigned_open, iconName: "userPlus", tone: "violet",
          href: list({ assignee: "none", open_only: "true" }), sub: "Open tickets nobody is assigned to yet" }),
    ];
    const statusRows = Object.entries(STATUS_LABELS).map(([key, label]) => ({ key, label, value: s[key] || 0, color: STATUS_COLORS[key] }));
    const priorityRows = Object.entries(PRIORITY_LABELS).map(([key, label]) => ({ key, label, value: data.by_priority[key] || 0, color: PRIORITY_COLORS[key] }));
    return [
      h("section", { class: "kpis", "aria-label": "Ticket counts" }, cards),
      h("div", { class: "grid grid-2" },
        chartCard("Tickets by status", `${total.toLocaleString()} tickets by their current status · select a bar to list them`,
          barChart(statusRows, { label: "Tickets by status", onSelect: (row) => navigate(list({ status: row.key })) })),
        chartCard("Tickets by priority", `${total.toLocaleString()} tickets by priority · select a column to list them`,
          columnChart(priorityRows, { label: "Tickets by priority", onSelect: (row) => navigate(list({ priority: row.key })) }))),
      h("section", { class: "card" },
        h("div", { class: "chart-head" }, h("h2", {}, "Recent activity"),
          h("p", { class: "muted small" }, "The latest changes; status, priority and assignee show each ticket as it is now.")),
        activityTable(data.recent_activity, data.tickets)),
    ];
  }

  for (const [control, key] of [[statusSelect, "status"], [prioritySelect, "priority"]]) {
    control.addEventListener("change", () => { filters[key] = control.value; load(); });
  }
  reset.addEventListener("click", () => {
    filters.status = filters.priority = "";
    statusSelect.value = prioritySelect.value = "";
    load();
  });

  view.replaceChildren(
    h("header", { class: "dash-head" },
      h("p", { class: "eyebrow" }, "Dashboard"),
      greeting,
      h("p", { class: "muted" }, !session.hasRole("viewer") ? "Your tickets at a glance." : "Every ticket in the system at a glance."),
      h("a", { class: "button primary", href: "#/tickets/new" }, "New ticket")),
    h("section", { class: "card filter-bar", "aria-label": "Dashboard filters" },
      h("span", { class: "filter-title" }, icon("filter", 18), "Filters"),
      h("label", { class: "filter-field" }, h("span", {}, "Status"), statusSelect),
      h("label", { class: "filter-field" }, h("span", {}, "Priority"), prioritySelect),
      reset, showing),
    content);
  load();
}

// Trends from the tickets and their history, loaded after the counts so the page shows at once.
function analyticsSection(ctx, params, stillWanted) {
  const section = h("section", { class: "stack", "aria-label": "Ticket analytics" }, h("h2", { class: "section-title" }, "Ticket analytics"), loading());
  const weekLabel = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const hours = (value) => (value === null ? "—" : `${value} h`);
  api(`/dashboard/analytics${params.toString() ? `?${params}` : ""}`).then((a) => {
    if (!ctx.isCurrent() || !stillWanted()) return;
    const r = a.resolution;
    const none = "No ticket has been resolved in the app yet";
    const top = Math.max(...a.weeks.map((w) => Math.max(w.created, w.resolved)));   // one scale for both weekly charts
    const weekly = (key, color) => columnChart(a.weeks.map((w) => ({ label: weekLabel(w.week_start), tip: `Week of ${weekLabel(w.week_start)}`,
      value: w[key] })), { color, top, label: key === "created" ? "Created per week" : "Resolved or closed per week" });
    clear(section, h("h2", { class: "section-title" }, "Ticket analytics"),
      h("div", { class: "kpis kpis-3" },
        kpiCard({ label: "Resolved in the app", value: r.resolved_tickets, iconName: "shield", tone: "green",
          sub: "Tickets moved to resolved or closed here, all time" }),
        kpiCard({ label: "Average time to resolve", value: hours(r.average_hours), iconName: "clock", tone: "blue",
          sub: r.average_hours === null ? none : "Mean time from creation to first resolution" }),
        kpiCard({ label: "Median time to resolve", value: hours(r.median_hours), iconName: "median", tone: "violet",
          sub: r.median_hours === null ? none : "Half of resolved tickets took less than this" })),
      h("div", { class: "grid grid-2" },
        chartCard("Created per week", "Last 8 weeks, by the week each ticket was created", weekly("created", "var(--series-1)")),
        chartCard("Resolved or closed per week", "Last 8 weeks, by the week a ticket was first resolved or closed in the app",
          weekly("resolved", "var(--series-good)")),
        chartCard("Open tickets by age", "Days since the opened date, for tickets not yet resolved",
          barChart(a.backlog_age, { label: "Open tickets by age" })),
        chartCard("Tickets by category", "Matching tickets in each category",
          a.by_category.length ? barChart(a.by_category, { label: "Tickets by category" }) : emptyState("No tickets yet."))));
  }).catch((error) => {
    if (ctx.isCurrent() && stillWanted()) {
      clear(section, h("h2", { class: "section-title" }, "Ticket analytics"),
        errorState(error, () => section.replaceWith(analyticsSection(ctx, params, stillWanted))));
    }
  });
  return section;
}
