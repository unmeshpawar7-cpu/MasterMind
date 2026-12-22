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
const FILTER_KEYS = ["q", "status", "priority", "category_id", "assignee", "open_only", "mine", "sort", "order", "offset"];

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
      select("status", [["", "Any status"], ...Object.entries(STATUS_LABELS)], state.status, { id: "f-status" })),
    h("div", { class: "field" }, h("label", { for: "f-priority" }, "Priority"),
      select("priority", [["", "Any priority"], ...Object.entries(PRIORITY_LABELS)], state.priority, { id: "f-priority" })),
    h("div", { class: "field" }, h("label", { for: "f-category" }, "Category"),
      select("category_id", [["", "Any category"], ...categories.map((c) => [String(c.category_id), c.name])], state.category_id, { id: "f-category" })),
    h("div", { class: "field" }, h("label", { for: "f-assignee" }, "Assignee"),
      select("assignee", assigneeOptions, state.assignee, { id: "f-assignee" })),
    h("div", { class: "field" }, h("label", { for: "f-sort" }, "Sort"),
      select("sort", SORTS, state.sort ? `${state.sort}:${state.order || "desc"}` : "updated_at:desc", { id: "f-sort" })),
    h("div", { class: "field" },
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "open_only", checked: state.open_only === "true" }), "Open only"),
      session.hasRole("viewer")
        ? h("label", { class: "check" }, h("input", { type: "checkbox", name: "mine", checked: state.mine === "true" }), "Reported by me")
        : null));

  view.append(
    h("div", { class: "page-head" },
      h("h1", {}, session.hasRole("viewer") ? "Tickets" : "My tickets"),
      h("a", { class: "button primary", href: "#/tickets/new" }, "New ticket")),
    form, results);

  async function load() {
    if (!ctx.isCurrent()) return;
    clear(results, loading());
    const [sort, order] = (form.elements.sort.value || "updated_at:desc").split(":");
    const params = {
      q: form.elements.q.value.trim(), status: form.elements.status.value, priority: form.elements.priority.value,
      category_id: form.elements.category_id.value, assignee: form.elements.assignee.value,
      open_only: form.elements.open_only.checked ? "true" : "",
      mine: form.elements.mine && form.elements.mine.checked ? "true" : "",
      sort, order, offset: state.offset || "",
    };
    replaceQuery(params);
    try {
      const page = await api("/tickets", { query: { ...params, limit: PAGE_SIZE, offset: Number(state.offset) || 0 } });
      if (!ctx.isCurrent()) return;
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

  let typing;
  form.addEventListener("input", (event) => {
    state.offset = "";
    clearTimeout(typing);
    typing = setTimeout(load, event.target.name === "q" ? 300 : 0);
  });
  form.addEventListener("submit", (event) => { event.preventDefault(); state.offset = ""; load(); });
  await load();
}
