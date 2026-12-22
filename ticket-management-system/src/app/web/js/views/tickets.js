// The ticket list: search, filters in one row, sorting and paging. Filters live in the URL.
import { api, session } from "../api.js";
import { getAgents, getCategories } from "../lookups.js";
import { replaceQuery } from "../router.js";
import {
  PRIORITY_LABELS, STATUS_LABELS, clear, emptyState, errorState, h, loading, pager, personName, priorityBadge,
  select, statusBadge, timeEl,
} from "../ui.js";

const PAGE_SIZE = 20;
const SORTS = [
  ["updated_at:desc", "Recently updated"], ["created_at:desc", "Newest first"], ["created_at:asc", "Oldest first"],
  ["priority:desc", "Priority: critical first"], ["status:asc", "Status"], ["ticket_id:asc", "Ticket ID"],
];
// A list can ask for several priorities at once (the dashboard's "High priority, unresolved" card links to two).
function priorityOptions(current) {
  const options = [["", "Any priority"], ...Object.entries(PRIORITY_LABELS), ["high,critical", "High or critical"]];
  const known = current.split(",").every((p) => PRIORITY_LABELS[p]);
  if (current && known && !options.some(([value]) => value === current)) {
    options.push([current, current.split(",").map((p) => PRIORITY_LABELS[p]).join(" or ")]);
  }
  return options;
}
// A list can ask for several statuses too ("Unresolved" = new, in progress and pending).
function statusOptions(current) {
  const options = [["", "Any status"], ...Object.entries(STATUS_LABELS), ["new,in_progress,pending", "Unresolved"]];
  const known = current.split(",").every((s) => STATUS_LABELS[s]);
  if (current && known && !options.some(([value]) => value === current)) {
    options.push([current, current.split(",").map((s) => STATUS_LABELS[s]).join(" or ")]);
  }
  return options;
}
const FILTER_KEYS = ["q", "status", "priority", "category_id", "assignee", "open_only", "mine", "sort", "order", "offset"];

// Filters that only the dashboard's links set: kept from the URL, sent to the API, and shown as removable chips.
const SLA_LABELS = { breached: "Breached", at_risk: "At risk", on_track: "On track" };
const RESPONSE_LABELS = { under_1h: "Under 1 hour", "1_4h": "1 to 4 hours", "4_24h": "4 to 24 hours", over_24h: "Over 24 hours",
  none: "No response yet" };
const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const between = (from, to) => (from && to ? (from === to ? day(from) : `${day(from)} – ${day(to)}`) : from ? `from ${day(from)}` : `to ${day(to)}`);
const LINK_FILTERS = [
  { keys: ["customer_id"], label: (v, page) => `Customer: ${page?.items[0]?.customer || `#${v.customer_id}`}` },
  { keys: ["created_from", "created_to"], label: (v) => `Created: ${between(v.created_from, v.created_to)}` },
  { keys: ["opened_from", "opened_to"], label: (v) => `Opened: ${between(v.opened_from, v.opened_to)}` },
  { keys: ["resolved_from", "resolved_to"], label: (v) => `Resolved in the app: ${between(v.resolved_from, v.resolved_to)}` },
  { keys: ["backlog_on"], label: (v) => `Unresolved at the end of ${day(v.backlog_on)}` },
  { keys: ["sla"], label: (v) => `SLA: ${SLA_LABELS[v.sla] || v.sla}` },
  { keys: ["first_response"], label: (v) => `First response: ${RESPONSE_LABELS[v.first_response] || v.first_response}` },
  { keys: ["waiting_on_me"], label: () => "Waiting on me" },
  { keys: ["resolved_in_app"], label: (v) => (v.resolved_in_app === "true" ? "Resolved in the app" : "Imported already resolved") },
];
const LINK_KEYS = LINK_FILTERS.flatMap((f) => f.keys);

function ticketRow(ticket) {
  const link = `#/tickets/${encodeURIComponent(ticket.ticket_id)}`;
  return h("tr", {},
    h("td", { class: "id", "data-label": "ID" }, ticket.ticket_id),
    h("td", { class: "title-cell" },
      h("a", { href: link }, ticket.title || "Untitled ticket"),
      h("span", { class: "muted" }, ticket.customer)),
    h("td", { "data-label": "Status" }, statusBadge(ticket.status)),
    h("td", { "data-label": "Priority" }, priorityBadge(ticket.priority)),
    h("td", { "data-label": "Category" }, ticket.category ? ticket.category.name : "—"),
    h("td", { "data-label": "Assignee" }, personName(ticket.assignee, "Unassigned")),
    h("td", { "data-label": "Updated" }, timeEl(ticket.updated_at)));
}

export async function ticketsView(ctx) {
  const { view, query } = ctx;
  const state = Object.fromEntries(FILTER_KEYS.map((k) => [k, query.get(k) || ""]));
  const linked = Object.fromEntries(LINK_KEYS.map((k) => [k, query.get(k) || ""]).filter(([, v]) => v));
  const chips = h("div", { class: "filter-chips", "aria-label": "Filters from the dashboard" });
  let categories = [];
  let agents = [];
  try {
    [categories, agents] = await Promise.all([getCategories(), getAgents()]);
  } catch (error) {
    if (ctx.isCurrent()) view.append(errorState(error));
    return;
  }
  if (!ctx.isCurrent()) return;

  const results = h("div", { class: "card" });
  const assigneeOptions = [["", "Anyone"], ["none", "Unassigned"]];
  if (session.hasRole("clerk")) assigneeOptions.splice(1, 0, ["me", "Assigned to me"]);
  for (const agent of agents) assigneeOptions.push([String(agent.user_id), agent.full_name]);

  const form = h("form", { class: "filters", role: "search" },
    h("div", { class: "field search" }, h("label", { for: "f-q" }, "Search"),
      h("input", { id: "f-q", name: "q", type: "search", value: state.q, placeholder: "ID, title, description or customer", maxlength: "100" })),
    h("div", { class: "field" }, h("label", { for: "f-status" }, "Status"),
      select("status", statusOptions(state.status), state.status, { id: "f-status" })),
    h("div", { class: "field" }, h("label", { for: "f-priority" }, "Priority"),
      select("priority", priorityOptions(state.priority), state.priority, { id: "f-priority" })),
    h("div", { class: "field" }, h("label", { for: "f-category" }, "Category"),
      select("category_id", [["", "Any category"], ...categories.map((c) => [String(c.category_id), c.name]), ["none", "Uncategorised"]],
        state.category_id, { id: "f-category" })),
    h("div", { class: "field" }, h("label", { for: "f-assignee" }, "Assignee"),
      select("assignee", assigneeOptions, state.assignee, { id: "f-assignee" })),
    h("div", { class: "field" }, h("label", { for: "f-sort" }, "Sort"),
      select("sort", SORTS, state.sort ? `${state.sort}:${state.order || "desc"}` : "updated_at:desc", { id: "f-sort" })),
    h("div", { class: "field" },
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "open_only", checked: state.open_only === "true" }), "Unresolved only"),
      session.hasRole("viewer")
        ? h("label", { class: "check" }, h("input", { type: "checkbox", name: "mine", checked: state.mine === "true" }), "Reported by me")
        : null));

  view.append(
    h("div", { class: "page-head" },
      h("h1", {}, session.hasRole("viewer") ? "Tickets" : "My tickets"),
      h("a", { class: "button primary", href: "#/tickets/new" }, "New ticket")),
    form, chips, results);

  async function load() {
    if (!ctx.isCurrent()) return;
    clear(results, loading());
    const [sort, order] = (form.elements.sort.value || "updated_at:desc").split(":");
    const params = {
      q: form.elements.q.value.trim(), status: form.elements.status.value, priority: form.elements.priority.value,
      category_id: form.elements.category_id.value, assignee: form.elements.assignee.value,
      open_only: form.elements.open_only.checked ? "true" : "",
      mine: form.elements.mine && form.elements.mine.checked ? "true" : "",
      sort, order, offset: state.offset || "", ...linked,
    };
    replaceQuery(params);
    showChips();
    try {
      const page = await api("/tickets", { query: { ...params, limit: PAGE_SIZE, offset: Number(state.offset) || 0 } });
      if (!ctx.isCurrent()) return;
      showChips(page);
      if (!page.items.length) {
        clear(results, emptyState("No tickets match these filters."));
        return;
      }
      clear(results,
        h("div", { class: "table-wrap" },
          h("table", { class: "responsive" },
            h("thead", {}, h("tr", {}, ["ID", "Title", "Status", "Priority", "Category", "Assignee", "Updated"].map((t) => h("th", { scope: "col" }, t)))),
            h("tbody", {}, page.items.map(ticketRow)))),
        pager(page, (offset) => { state.offset = String(offset); load(); }));
    } catch (error) {
      if (ctx.isCurrent()) clear(results, errorState(error, load));
    }
  }

  function showChips(page) {
    chips.replaceChildren(...LINK_FILTERS.filter((f) => f.keys.some((k) => linked[k])).map((f) => {
      const text = f.label(linked, page);
      return h("button", { type: "button", class: "chip", "aria-label": `Remove filter ${text}`,
        on: { click: () => { for (const k of f.keys) delete linked[k]; state.offset = ""; load(); } } },
        h("span", {}, text), h("span", { class: "chip-x", "aria-hidden": "true" }, "×"));
    }));
  }

  let typing;
  form.addEventListener("input", (event) => {
    state.offset = "";
    clearTimeout(typing);
    typing = setTimeout(load, event.target.name === "q" ? 300 : 0);
  });
  form.addEventListener("submit", (event) => { event.preventDefault(); state.offset = ""; load(); });
  await load();
}
