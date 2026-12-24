// The dashboard: a date range and filters kept in the URL, my work, KPI cards with trends, SLA, charts, recent activity
// and ticket analytics. It makes two API calls (summary and analytics, in parallel) and refreshes them every minute.
// Every number links to the ticket list that shows exactly what it counts: the server sends each number with its list query.
import { api, displayName, rememberUser, session } from "../api.js";
import { currentQuery, replaceQuery } from "../router.js";
import {
  PRIORITY_COLORS, PRIORITY_LABELS, STATUS_COLORS, STATUS_LABELS, barChart, chartCard, clear, countLink, describeActivity,
  emptyState, errorState, formatDateTime, formatDuration, h, icon, lineChart, personName, priorityBadge, select,
  skeleton, sparkline, statusBadge, timeEl, todayIso,
} from "../ui.js";

const REFRESH_MS = 60_000;
const MAX_DAYS = 731;
const DEFAULT_RANGE = "30d";
const RANGES = { today: "Today", "7d": "7 days", "30d": "30 days", "90d": "90 days", all: "All time", custom: "Custom" };
const FILTERS = { status: "Status", priority: "Priority", category_id: "Category", assignee: "Assignee", customer_id: "Customer" };
const ANY = { status: "All statuses", priority: "All priorities", category_id: "All categories", assignee: "Everyone", customer_id: "All customers" };

const KPIS = {
  total: { label: "Total tickets", mineLabel: "My tickets", icon: "inbox", tone: "slate" },
  new: { label: "Open", icon: "open", tone: "blue", meaning: "not started yet" },
  in_progress: { label: "In progress", icon: "progress", tone: "teal", meaning: "being worked on" },
  pending: { label: "Pending", icon: "pending", tone: "amber", meaning: "on hold, waiting for information" },
  resolved: { label: "Resolved", icon: "resolved", tone: "green", meaning: "fixed, not yet closed" },
  closed: { label: "Closed", icon: "closed", tone: "grey", meaning: "finished" },
  high_unresolved: { label: "High priority, unresolved", icon: "alert", tone: "red", meaning: "high or critical" },
  assigned_to_me: { label: "Assigned to me, unresolved", icon: "userCheck", tone: "violet", meaning: "in your own queue" },
  waiting_for_agent: { label: "Waiting for an agent", icon: "userPlus", tone: "violet", meaning: "nobody assigned yet" },
};

const SLA_STATES = {
  breached: { label: "Breached", tone: "red", icon: "alert", meaning: () => "past the target" },
  at_risk: { label: "At risk", tone: "amber", icon: "hourglass", meaning: (share) => `under ${Math.round(share * 100)}% of the time left` },
  on_track: { label: "On track", tone: "green", icon: "resolved", meaning: () => "within the target" },
};

const MY_WORK = {
  assigned: { label: "Assigned to me", icon: "briefcase", tone: "blue", agent: "Unresolved tickets in your queue" },
  reported: { label: "My open requests", icon: "inbox", tone: "blue", other: "Your tickets not yet resolved or closed" },
  overdue: { label: "Overdue", icon: "alert", tone: "red", agent: "Assigned to you and past the SLA target",
    other: "Your tickets past the SLA target" },
  waiting_on_me: { label: "Waiting on me", icon: "hourglass", tone: "amber",
    agent: "New or in progress, and you did not write the last comment", other: "Pending: the support team needs your answer" },
};

// Warning colours only when there is something to warn about: a zero sits on a quiet card.
const ALERT_TONES = new Set(["red", "amber"]);
const toneFor = (tone, value) => (value === 0 && ALERT_TONES.has(tone) ? "quiet" : tone);

const ticketHref = (id) => `#/tickets/${encodeURIComponent(id)}`;
const linkFor = (query) => (query ? `#/tickets?${new URLSearchParams(query)}` : null);
const percentOf = (value, total) => (total ? `${Math.round((value / total) * 100)}%` : "0%");
const dayText = (iso, options = { day: "numeric", month: "short" }) => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, options);
const timeText = (moment) => moment.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
const goTo = (row) => { window.location.hash = row.href; };

export function activityList(items, { showTicket = true } = {}) {
  if (!items.length) return emptyState("No activity yet.");
  return h("ul", { class: "timeline" }, items.map((item) => h("li", { class: "activity-item" },
    h("div", {},
      h("strong", {}, personName(item.actor, "System")), " ",
      describeActivity(item),
      showTicket && item.action !== "deleted"
        ? [" on ", h("a", { href: ticketHref(item.ticket_id) }, item.ticket_id)]
        : showTicket ? ` (${item.ticket_id})` : null),
    h("span", { class: "muted small" }, timeEl(item.created_at)))));
}

// One person's changes to a ticket within the same minute read as one row: "created the ticket · assigned to yash".
function foldActivity(items) {
  const rows = [];
  for (const item of items) {                           // newest first
    const row = rows.at(-1);
    if (row && row.ticket_id === item.ticket_id && JSON.stringify(row.actor) === JSON.stringify(item.actor)
      && Date.parse(row.created_at) - Date.parse(item.created_at) < 60_000) row.steps.unshift(item);
    else rows.push({ ...item, steps: [item] });
  }
  return rows;
}

// The latest changes in the period, with the ticket as it is now (a deleted ticket has no current details).
function activityTable(items, tickets) {
  if (!items.length) return emptyState("No activity in this period matches these filters.");
  const cell = (label, ...content) => h("td", { "data-label": label }, ...content);
  return h("div", { class: "table-wrap" }, h("table", { class: "responsive activity-table" },
    h("thead", {}, h("tr", {}, ["Ticket", "Title and activity", "Status", "Priority", "Assigned to", "When", "Action"]
      .map((name) => h("th", { scope: "col" }, name)))),
    h("tbody", {}, foldActivity(items).map((item) => {
      const ticket = tickets[item.ticket_id];
      const steps = item.steps.flatMap((step, n) => (n ? [" · ", describeActivity(step)] : [describeActivity(step)]));
      const what = h("span", { class: "muted" }, h("strong", {}, personName(item.actor, "System")), " ", steps);
      return h("tr", {},
        h("td", { class: "id", "data-label": "Ticket" }, ticket ? h("a", { href: ticketHref(item.ticket_id) }, item.ticket_id) : item.ticket_id),
        h("td", { class: "title-cell" }, ticket ? h("a", { href: ticketHref(item.ticket_id) }, ticket.title || "Untitled ticket") : h("em", {}, "Deleted ticket"), what),
        cell("Status", ticket ? statusBadge(ticket.status) : "—"),
        cell("Priority", ticket ? priorityBadge(ticket.priority) : "—"),
        cell("Assigned to", ticket ? personName(ticket.assignee, "Unassigned") : "—"),
        cell("When", h("time", { datetime: item.created_at, class: "nowrap" }, formatDateTime(item.created_at))),
        cell("Action", ticket ? h("a", { class: "button small-button", href: ticketHref(item.ticket_id) }, "View") : "—"));
    }))));
}

// ------------------------------------------------------------ the period in words

function periodText(p) {
  if (p.range === "today") return "today";
  if (p.range === "all") return "all time";
  if (p.range !== "custom") return `the last ${p.days} days`;
  return p.from === p.to ? dayText(p.from) : `${dayText(p.from)} – ${dayText(p.to, { day: "numeric", month: "short", year: "numeric" })}`;
}

const previousText = (p) => (p.days === 1 ? "the day before" : `the previous ${p.days} days`);

// "▲ 25% vs the previous 30 days", coloured by whether the change is good; it opens the earlier period's list.
function trend(kpi, period) {
  if (!kpi.previous) {                                  // all time, or nothing earlier of this kind: no arrow
    return kpi.previous === 0 && kpi.value ? h("span", { class: "kpi-trend neutral" }, `None in ${previousText(period)}`) : null;
  }
  const diff = kpi.value - kpi.previous;
  const dir = diff > 0 ? "up" : diff < 0 ? "down" : "flat";
  const tone = !kpi.better || dir === "flat" ? "neutral" : dir === kpi.better ? "good" : "bad";
  const amount = dir === "flat" ? "No change" : `${Math.round((Math.abs(diff) / kpi.previous) * 100)}%`;
  return h("span", { class: `kpi-trend ${tone}` },
    countLink(kpi.previous, kpi.previous_query, { class: "kpi-trend-link", title: `${kpi.previous.toLocaleString()} in ${previousText(period)}` },
      dir === "flat" ? null : h("span", { "aria-hidden": "true" }, dir === "up" ? "▲ " : "▼ "),
      dir === "flat" ? null : h("span", { class: "visually-hidden" }, dir === "up" ? "Up " : "Down "),
      amount,
      h("span", { class: "visually-hidden" }, ` (${kpi.previous.toLocaleString()} before)`),
      h("span", { class: "kpi-trend-vs" }, ` vs ${previousText(period)}`)));
}

function sparkFor(kpi) {
  if (!kpi.spark.some((p) => p.value)) return null;     // a flat line at zero says nothing
  return sparkline(kpi.spark.map((p) => ({ ...p, tip: `${dayText(p.day, { weekday: "short", day: "numeric", month: "short" })}: ${p.value}` })),
    { label: "Of these, created on each of the last 7 days" });
}

// ------------------------------------------------------------ the view

export async function dashboardView(ctx) {
  const { view } = ctx;
  const state = readState(currentQuery());
  const viewer = session.user?.role === "viewer";
  const greeting = h("h1", {}, `Hello, ${displayName(session.user)}`);
  const updated = h("span", { class: "muted small dash-updated" }, "Loading…");
  const refreshButton = h("button", { type: "button", class: "ghost small-button", "aria-label": "Refresh the dashboard now" },
    icon("refresh", 16), "Refresh");
  const myWork = h("section", { class: "my-work", "aria-labelledby": "my-work-title" });
  const filterBar = h("section", { class: "card filter-bar dash-filters", "aria-label": "Dashboard date range and filters" });
  const overviewTitle = h("h2", { class: "section-title", id: "overview-title" }, "Overview");
  const summary = h("section", { class: "stack", "aria-labelledby": "overview-title", dataset: { part: "summary" } },
    overviewTitle, summarySkeleton());
  const analyticsTitle = h("h2", { class: "section-title", id: "analytics-title" }, "Ticket analytics");
  const analytics = h("section", { class: "stack", "aria-labelledby": "analytics-title", dataset: { part: "analytics" } },
    analyticsTitle, analyticsSkeleton());
  const controls = {};
  let request = 0;
  let options = null;

  // ---------------------------------------------------------- the filter bar (built once; the lists arrive with the data)
  const rangeButtons = Object.entries(RANGES).map(([key, label]) => h("button", {
    type: "button", class: "range-button", "aria-pressed": String(state.range === key), dataset: { range: key },
    on: { click: () => chooseRange(key) },
  }, label));
  const customForm = buildCustomForm();
  for (const key of Object.keys(FILTERS)) {
    controls[key] = select(key, [["", ANY[key]]], state[key], { "aria-label": FILTERS[key] });
    controls[key].addEventListener("change", () => { state[key] = controls[key].value; load(); });
  }
  const clearButton = h("button", { type: "button", class: "ghost", on: { click: () => {
    for (const key of Object.keys(FILTERS)) state[key] = "";
    fillOptions();
    load();
  } } }, "Clear filters");
  const chips = h("div", { class: "filter-chips", "aria-label": "Active filters" });
  const showing = h("span", { class: "muted small", "aria-live": "polite" });
  const chipsRow = h("div", { class: "filter-row", hidden: true }, chips);
  filterBar.append(
    h("div", { class: "range-row" }, h("span", { class: "filter-title" }, icon("calendar", 18), "Period"),
      h("div", { class: "range-buttons", role: "group", "aria-label": "Date range" }, rangeButtons), customForm, showing),
    h("div", { class: "filter-row" }, h("span", { class: "filter-title" }, icon("filter", 18), "Filters"),
      Object.keys(FILTERS).map((key) => h("label", { class: "filter-field" }, h("span", {}, FILTERS[key]), controls[key])),
      clearButton),
    chipsRow);

  function buildCustomForm() {
    const today = todayIso();
    const from = h("input", { type: "date", name: "from", max: today, value: state.from || "" });
    const to = h("input", { type: "date", name: "to", max: today, value: state.to || "" });
    const error = h("p", { class: "field-error", role: "alert" });
    const form = h("form", { class: "custom-range", hidden: state.range !== "custom", novalidate: true, "aria-label": "Custom date range" },
      h("label", { class: "filter-field" }, h("span", {}, "From"), from),
      h("label", { class: "filter-field" }, h("span", {}, "To"), to),
      h("button", { type: "submit" }, "Apply"), error);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const days = (Date.parse(to.value) - Date.parse(from.value)) / 86_400_000 + 1;
      const problem = !from.value || !to.value ? "Choose both dates."
        : from.value > to.value ? "The start must be on or before the end."
          : to.value > todayIso() ? "The range cannot end after today."
            : days > MAX_DAYS ? `Choose at most ${MAX_DAYS} days.` : "";
      error.textContent = problem;
      if (problem) { (from.value ? to : from).focus(); return; }
      Object.assign(state, { range: "custom", from: from.value, to: to.value });
      load();
    });
    form.fields = { from, to, error };
    return form;
  }

  function chooseRange(key) {
    if (key === "custom") {
      customForm.hidden = false;
      for (const button of rangeButtons) button.setAttribute("aria-pressed", String(button.dataset.range === "custom"));
      customForm.fields.from.focus();
      return;
    }
    Object.assign(state, { range: key, from: "", to: "" });
    load();
  }

  // The select lists: fixed statuses and priorities, the categories, agents and customers the server sends, and any
  // value in the URL that the lists do not hold (such as "high,critical" from a card's link), so it still shows.
  function fillOptions() {
    const lists = {
      status: [...Object.entries(STATUS_LABELS), ["new,in_progress,pending", "Unresolved"]],
      priority: [...Object.entries(PRIORITY_LABELS), ["high,critical", "High or critical"]],
      category_id: [...(options?.categories || []).map((c) => [String(c.id), c.name]), ["none", "Uncategorised"]],
      assignee: [...(session.hasRole("clerk") ? [["me", "Me"]] : []), ["none", "Unassigned"],
        ...(options?.assignees || []).map((a) => [String(a.id), a.name])],
      customer_id: (options?.customers || []).map((c) => [String(c.id), c.name]),
    };
    for (const [key, list] of Object.entries(lists)) {
      const value = state[key];
      if (value && !list.some(([v]) => v === value)) list.push([value, options ? `${value} (not listed)` : "…"]);
      controls[key].replaceChildren(...[["", ANY[key]], ...list]
        .map(([v, text]) => h("option", { value: v, selected: v === value }, text)));
      controls[key].value = value;
    }
  }

  function showFilters() {
    for (const button of rangeButtons) button.setAttribute("aria-pressed", String(button.dataset.range === state.range));
    customForm.hidden = state.range !== "custom";
    if (state.range === "custom") {
      customForm.fields.from.value = state.from;
      customForm.fields.to.value = state.to;
    }
    customForm.fields.error.textContent = "";
    const active = Object.keys(FILTERS).filter((key) => state[key]);
    clearButton.disabled = !active.length;
    chipsRow.hidden = !active.length;
    chips.replaceChildren(...active.map((key) => {
      const option = [...controls[key].options].find((o) => o.value === state[key]);
      const text = `${FILTERS[key]}: ${option ? option.textContent : state[key]}`;
      return h("button", { type: "button", class: "chip", "aria-label": `Remove filter ${text}`,
        on: { click: () => { state[key] = ""; controls[key].value = ""; load(); } } },
        h("span", {}, text), h("span", { class: "chip-x", "aria-hidden": "true" }, "×"));
    }));
  }

  // ---------------------------------------------------------- loading: skeletons on a change, in place on a refresh
  async function load({ quiet = false } = {}) {
    const mine = ++request;
    replaceQuery(urlState(state));
    showFilters();
    const query = apiQuery(state);
    if (!quiet) {
      clear(summary, overviewTitle, summarySkeleton());
      clear(analytics, analyticsTitle, analyticsSkeleton());
    }
    const [summaryResult, analyticsResult] = await Promise.allSettled([
      api("/dashboard", { query }), api("/dashboard/analytics", { query }),
    ]);
    if (!ctx.isCurrent() || mine !== request) return;
    const focus = rememberFocus(view);
    if (summaryResult.status === "fulfilled") showSummary(summaryResult.value);
    else if (!quiet || !summary.dataset.loaded) clear(summary, overviewTitle, errorState(summaryResult.reason, () => load()));
    if (analyticsResult.status === "fulfilled") showAnalytics(analyticsResult.value);
    else if (!quiet || !analytics.dataset.loaded) clear(analytics, analyticsTitle, errorState(analyticsResult.reason, () => load()));
    restoreFocus(view, focus);
    const failed = summaryResult.status === "rejected" || analyticsResult.status === "rejected";
    updated.textContent = failed && quiet
      ? `Could not refresh at ${timeText(new Date())}; showing the figures from before`
      : `Last updated ${timeText(new Date())}`;
  }

  function showSummary(data) {
    rememberUser(data.me);
    greeting.textContent = `Hello, ${displayName(data.me)}`;
    const firstLists = !options;
    options = data.options;
    if (firstLists) { fillOptions(); showFilters(); }
    const filtered = Object.keys(FILTERS).some((key) => state[key]);
    const total = data.counts.total;
    showing.textContent = `${total.toLocaleString()} ${total === 1 ? "ticket" : "tickets"} created in ${periodText(data.period)}`
      + `${filtered ? " match these filters" : ""}`;
    if (!viewer) clear(myWork, ...myWorkPanel(data.my_work));
    summary.dataset.loaded = "true";
    clear(summary, overviewTitle, ...summarySections(data, filtered));
  }

  function showAnalytics(data) {
    analytics.dataset.loaded = "true";
    clear(analytics, analyticsTitle, ...analyticsSections(data));
  }

  // Refresh every minute while this page is shown and the tab is visible; stop once another page has opened.
  const timer = setInterval(() => {
    if (!ctx.isCurrent()) clearInterval(timer);
    else if (!document.hidden) load({ quiet: true });
  }, REFRESH_MS);
  refreshButton.addEventListener("click", () => load({ quiet: true }));

  view.replaceChildren(
    h("header", { class: "dash-head" },
      h("div", { class: "dash-title" }, greeting,
        h("p", { class: "muted" }, !session.hasRole("viewer") ? "Your tickets at a glance." : "Every ticket in the system at a glance.")),
      h("div", { class: "dash-actions" },
        h("a", { class: "button primary dash-new", href: "#/tickets/new" }, "New ticket"),
        h("span", { class: "dash-refresh" }, updated, refreshButton))),
    viewer ? null : myWork,
    filterBar,
    summary,
    analytics);
  if (!viewer) myWork.append(h("h2", { class: "section-title", id: "my-work-title" }, "My work"), myWorkSkeleton());
  fillOptions();
  load();
}

// ------------------------------------------------------------ the sections

function myWorkPanel(work) {
  const agent = work.role === "agent";
  return [
    h("h2", { class: "section-title", id: "my-work-title" }, "My work"),
    h("div", { class: "my-work-items" }, work.items.map((item) => {
      const meta = MY_WORK[item.key];
      return h("div", { class: `work-item kpi tone-${toneFor(meta.tone, item.value)}`, dataset: { work: item.key } },
        h("span", { class: "kpi-icon" }, icon(meta.icon)),
        h("div", { class: "work-text" }, countLink(item.value, item.query, { class: "kpi-link work-label" }, meta.label),
          h("span", { class: "kpi-sub" }, agent ? meta.agent : meta.other)),
        h("span", { class: "work-value" }, item.value.toLocaleString()));
    })),
  ];
}

function summarySections(data, filtered) {
  const mine = data.scope === "mine";
  const period = data.period;
  const s = data.by_status;
  const total = data.counts.total;
  const base = `${mine ? "your " : filtered ? "" : "all "}${filtered ? "filtered " : ""}tickets`;
  const earlier = data.kpis[0].previous;               // tickets in the period before: null for all time
  const cards = data.kpis.map((kpi) => {
    const meta = KPIS[kpi.key] || { label: kpi.key, icon: "inbox", tone: "slate" };
    const sub = kpi.key === "total"
      ? `${data.counts.open.toLocaleString()} unresolved · ${(s.resolved + s.closed).toLocaleString()} resolved or closed`
      : `${percentOf(kpi.value, total)} of ${base} · ${meta.meaning}`;
    return h("div", { class: `kpi tone-${toneFor(meta.tone, kpi.value)}`, dataset: { kpi: kpi.key } },
      h("div", { class: "kpi-head" }, h("span", { class: "kpi-icon" }, icon(meta.icon)),
        countLink(kpi.value, kpi.query, { class: "kpi-label kpi-link" }, mine && meta.mineLabel ? meta.mineLabel : meta.label)),
      h("div", { class: "kpi-value-row" }, h("div", { class: "kpi-value" }, kpi.value.toLocaleString()), sparkFor(kpi)),
      h("div", { class: "kpi-sub" }, sub),
      earlier ? trend(kpi, period) : null);
  });
  const rows = (chart, labels, colors) => chart.map((c) => ({ ...c, label: labels[c.key], color: colors[c.key], href: linkFor(c.query),
    selectable: Boolean(c.query) }));
  const span = period.range === "all" ? "" : ` (${dayText(period.from)} – ${dayText(period.to)})`;
  const sections = [
    h("p", { class: "muted small period-note" }, `Figures count tickets created in ${periodText(period)}${span}. `
      + (period.range === "all" ? "" : earlier ? `Arrows compare with ${previousText(period)}. `
        : `Arrows compare with ${previousText(period)}; none show, as no tickets were created then. `)
      + "The small lines show the last 7 days."),
    h("section", { class: "kpis", "aria-label": "Ticket counts" }, cards),
    slaCard(data.sla, period),
  ];
  if (!total) {
    sections.push(h("div", { class: "card" }, emptyState(filtered
      ? `No tickets created in ${periodText(period)} match these filters. Try a longer period or clear the filters.`
      : `No tickets were created in ${periodText(period)}. Try a longer period.`)));
  } else {
    sections.push(h("div", { class: "grid grid-2" },
      chartCard("Tickets by status", `${total.toLocaleString()} tickets by their current status · select a bar to list them`,
        barChart(rows(data.status_chart, STATUS_LABELS, STATUS_COLORS), { label: "Tickets by status", onSelect: goTo }), 2),
      chartCard("Tickets by priority", `${total.toLocaleString()} tickets by priority · select a bar to list them`,
        barChart(rows(data.priority_chart, PRIORITY_LABELS, PRIORITY_COLORS), { label: "Tickets by priority", onSelect: goTo }), 2)));
  }
  sections.push(h("section", { class: "card" },
    h("div", { class: "chart-head" }, h("h2", {}, "Recent activity"),
      h("p", { class: "muted small" }, `The latest changes in ${periodText(period)}; status, priority and assignee show each ticket as it is now.`)),
    activityTable(data.recent_activity, data.tickets)));
  return sections;
}

function slaCard(slaData, period) {
  const targets = ["critical", "high", "medium", "low"].map((p) => `${PRIORITY_LABELS[p]} ${Number(slaData.targets[p])} h`).join(" · ");
  const unresolved = slaData.states.reduce((sum, st) => sum + st.value, 0);
  return h("section", { class: "card sla-card", "aria-labelledby": "sla-title" },
    h("div", { class: "chart-head" }, h("h2", { class: "chart-title", id: "sla-title" }, "SLA"),
      h("p", { class: "muted small" }, `${unresolved.toLocaleString()} unresolved ${unresolved === 1 ? "ticket" : "tickets"} created in `
        + `${periodText(period)}, timed from creation against the target for their priority`)),
    h("div", { class: "sla-states" }, slaData.states.map((st) => {
      const meta = SLA_STATES[st.key];
      const meaning = meta.meaning(slaData.at_risk_share);
      return h("div", { class: `sla-state tone-${toneFor(meta.tone, st.value)}`, dataset: { sla: st.key } },
        h("span", { class: `badge sla-badge sla-${st.key}` }, icon(meta.icon, 14), meta.label),
        countLink(st.value, st.query, { class: "sla-value", title: `${meta.label}: ${st.value} tickets, ${meaning}` }),
        h("span", { class: "muted small" }, meaning));
    })),
    h("p", { class: "muted small" }, `Targets: ${targets}`,
      session.hasRole("admin") ? [" · ", h("a", { href: "#/admin?section=sla" }, "Edit targets")] : null));
}

function analyticsSections(a) {
  const r = a.resolution;
  const period = a.period;
  const none = "No ticket in this period has been resolved in the app yet";
  const timed = () => countLink(r.resolved_tickets, r.timed_query, {},
    `${r.resolved_tickets.toLocaleString()} ${r.resolved_tickets === 1 ? "ticket" : "tickets"} resolved in the app`);
  const imported = r.done_without_history ?? 0;
  const span = (start, end) => (start === end ? dayText(start) : `${dayText(start)} – ${dayText(end)}`);
  const per = period.unit === "day" ? "day" : "week";
  const created = a.flow.reduce((sum, w) => sum + w.created.value, 0);
  const resolved = a.flow.reduce((sum, w) => sum + w.resolved.value, 0);
  const flowChart = created || resolved
    ? lineChart([
      { name: "Created", color: "var(--c-new)", points: a.flow.map((w) => ({ ...w.created, tip: span(w.start, w.end) })) },
      { name: "Resolved", color: "var(--c-resolved)", points: a.flow.map((w) => ({ ...w.resolved, tip: span(w.start, w.end) })) },
    ], { labels: a.flow.map((w) => dayText(w.start)), label: `Created and resolved per ${per}`,
      summary: `${created.toLocaleString()} created and ${resolved.toLocaleString()} resolved or closed in the app in ${periodText(period)}.` })
    : emptyState(`Nothing was created or resolved in ${periodText(period)}.`);
  const backlog = a.backlog_trend;
  const backlogChart = backlog.some((p) => p.value)
    ? lineChart([{ name: "Unresolved", color: "var(--c-pending)",
      points: backlog.map((p) => ({ ...p, tip: per === "week" ? `Week ending ${dayText(p.day)}` : dayText(p.day) })) }],
      { labels: backlog.map((p) => dayText(p.day)), label: "Unresolved tickets over time",
        summary: `${backlog[0].value.toLocaleString()} unresolved at the end of ${dayText(backlog[0].day)}, `
          + `${backlog.at(-1).value.toLocaleString()} at the end of ${dayText(backlog.at(-1).day)}.` })
    : emptyState("No unresolved tickets in this period.");
  const bars = (list, label, empty, color) => (list.some((row) => row.value)
    ? barChart(list.map((row) => ({ ...row, label: row.label ?? row.name, href: linkFor(row.query), selectable: Boolean(row.query) })),
      { label, onSelect: goTo, color })
    : emptyState(empty));
  const fr = a.first_response;
  return [
    h("div", { class: "kpis kpis-3" },
      resolutionCard({ label: "Resolved or closed", value: r.done_tickets, query: r.done_query, icon: "shield", tone: "green",
        sub: `${(r.done_tickets - imported).toLocaleString()} resolved in the app · ${imported.toLocaleString()} imported already resolved`,
        note: "Tickets from the course data or the data pipeline arrive already resolved or closed, so the app has no "
          + "record of when that happened. The two times next to this card use only tickets resolved in the app." }),
      resolutionCard({ label: "Average time to resolve", value: formatDuration(r.average_seconds), icon: "clock", tone: "blue",
        sub: r.average_seconds === null ? none : ["Mean, creation to first resolution · ", timed()] }),
      resolutionCard({ label: "Median time to resolve", value: formatDuration(r.median_seconds), icon: "median", tone: "violet",
        sub: r.median_seconds === null ? none : ["Half took less than this · ", timed()] })),
    h("div", { class: "grid grid-2 chart-grid" },
      chartCard(`Created vs resolved per ${per}`, `Tickets created, and first resolved or closed in the app, each ${per} · select a point to list them`,
        flowChart),
      chartCard("Backlog trend", `Unresolved tickets at the end of each ${per} · select a point to list them`, backlogChart),
      chartCard("Workload by assignee", "Unresolved tickets per assignee",
        bars(a.workload, "Workload by assignee", "No unresolved tickets in this period.", "var(--series-1)")),
      chartCard("First response time", "Creation to the first comment by someone other than the requester"
        + (fr.median_seconds === null ? "" : ` · median ${formatDuration(fr.median_seconds)}`),
        bars(fr.buckets, "First response time", "No tickets in this period.", "var(--c-in-progress)")),
      chartCard("Top 5 customers", "The customers with the most tickets",
        bars(a.top_customers, "Top customers by tickets", "No tickets in this period.", "var(--series-1)")),
      chartCard("Tickets by category", "Matching tickets in each category",
        bars(a.by_category, "Tickets by category", "No tickets in this period.", "var(--series-1)")),
      chartCard("Unresolved tickets by age", "Days since the opened date, for tickets not yet resolved or closed",
        bars(a.backlog_age, "Unresolved tickets by age", "No unresolved tickets in this period.", "var(--c-pending)"))),
  ];
}

function resolutionCard({ label, value, query, sub, icon: iconName, tone, note }) {
  return h("div", { class: `kpi tone-${tone}${note ? " has-note" : ""}`, title: note || null },
    h("div", { class: "kpi-head" }, h("span", { class: "kpi-icon" }, icon(iconName)),
      query !== undefined ? countLink(value, query, { class: "kpi-label kpi-link" }, label) : h("span", { class: "kpi-label" }, label),
      note ? h("span", { class: "kpi-info", "aria-hidden": "true" }, "i") : null),
    h("div", { class: "kpi-value" }, typeof value === "number" ? value.toLocaleString() : value),
    h("div", { class: "kpi-sub" }, sub),
    note ? h("span", { class: "visually-hidden" }, note) : null);
}

// ------------------------------------------------------------ URL state and the API query

function readState(query) {
  const range = Object.hasOwn(RANGES, query.get("range") || "") ? query.get("range") : DEFAULT_RANGE;
  const day = (key) => (/^\d{4}-\d{2}-\d{2}$/.test(query.get(key) || "") ? query.get(key) : "");
  const state = { range, from: "", to: "" };
  if (range === "custom") {
    Object.assign(state, { from: day("from"), to: day("to") });
    if (!state.from || !state.to) state.range = DEFAULT_RANGE;
  }
  for (const key of Object.keys(FILTERS)) state[key] = (query.get(key) || "").trim();
  return state;
}

// The page's own address: the range (left out when it is the default) and every filter, so a link shares the view.
function urlState(state) {
  const out = { range: state.range === DEFAULT_RANGE ? "" : state.range };
  if (state.range === "custom") Object.assign(out, { from: state.from, to: state.to });
  for (const key of Object.keys(FILTERS)) out[key] = state[key];
  return out;
}

function apiQuery(state) {
  const out = { range: state.range };
  if (state.range === "custom") Object.assign(out, { from: state.from, to: state.to });
  for (const key of Object.keys(FILTERS)) if (state[key]) out[key] = state[key];
  return out;
}

// A refresh rebuilds the sections; keep keyboard focus, and any open "Show the numbers" tables, where they were.
function rememberFocus(root) {
  const active = document.activeElement;
  return {
    href: root.contains(active) ? active?.dataset?.href : null,
    className: active?.className,
    open: [...root.querySelectorAll("details.chart-data[open]")].map((d) => d.dataset.key),
  };
}

function restoreFocus(root, { href, className, open }) {
  for (const key of open) {
    const details = [...root.querySelectorAll("details.chart-data")].find((d) => d.dataset.key === key);
    if (details) details.open = true;
  }
  if (!href) return;
  const same = [...root.querySelectorAll("[data-href]")].filter((node) => node.dataset.href === href);   // the same link, or one like it
  (same.find((node) => node.className === className) || same[0])?.focus({ preventScroll: true });
}

// ------------------------------------------------------------ skeletons: the same shapes as what replaces them

function myWorkSkeleton() {
  return h("div", { class: "my-work-items" }, [1, 2, 3].map(() => skeleton("sk-work")));
}

function summarySkeleton() {
  return h("div", { class: "stack", role: "status", "aria-label": "Loading the dashboard" },
    skeleton("sk-line"),
    h("div", { class: "kpis" }, Array.from({ length: 8 }, () => skeleton("sk-kpi"))),
    skeleton("sk-sla"),
    h("div", { class: "grid grid-2" }, skeleton("sk-chart"), skeleton("sk-chart")));
}

function analyticsSkeleton() {
  return h("div", { class: "stack", role: "status", "aria-label": "Loading ticket analytics" },
    h("div", { class: "kpis kpis-3" }, [1, 2, 3].map(() => skeleton("sk-kpi"))),
    h("div", { class: "grid grid-2" }, Array.from({ length: 4 }, () => skeleton("sk-chart"))));
}
