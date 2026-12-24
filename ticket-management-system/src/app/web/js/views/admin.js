// The admin dashboard: people, workload, SLA targets, categories and the activity monitor.
import { api } from "../api.js";
import { forgetLookups } from "../lookups.js";
import {
  PRIORITY_LABELS, ROLE_LABELS, clear, clearErrors, emptyState, errorState, field, formValues, h, loading, meterList, pager,
  select, showFormError, showProblems, submitting, toast,
} from "../ui.js";
import { activityList } from "./dashboard.js";

const ACTIONS = [["", "Any action"], ["created", "Created"], ["updated", "Updated"], ["status_changed", "Status changed"],
  ["priority_changed", "Priority changed"], ["assigned", "Assigned"], ["unassigned", "Unassigned"],
  ["commented", "Commented"], ["deleted", "Deleted"], ["imported", "Imported"], ["seeded", "Seeded"]];

// Hours to resolve a ticket of each priority; the dashboard's SLA counts use them from the next refresh.
function slaTargetsCard(targets) {
  const save = h("button", { class: "primary", type: "submit" }, "Save targets");
  const order = ["critical", "high", "medium", "low"];
  const form = h("form", { class: "form-grid sla-form", novalidate: true },
    order.map((p) => field(`${PRIORITY_LABELS[p]} (hours)`, h("input", { name: p, type: "number", min: "0.1", max: "8760", step: "0.1",
      value: String(targets[p]), required: true, inputmode: "decimal" }))),
    h("div", { class: "actions wide" }, save));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    const problems = Object.fromEntries(order.map((p) => {
      const hours = Number(values[p]);
      return [p, values[p] === "" || !Number.isFinite(hours) ? "Enter a number of hours."
        : hours < 0.1 || hours > 8760 ? "Use from 0.1 to 8760 hours (a year)." : null];
    }));
    if (showProblems(form, problems)) return;
    const changes = Object.fromEntries(order.filter((p) => Number(values[p]) !== Number(targets[p])).map((p) => [p, Number(values[p])]));
    if (!Object.keys(changes).length) { toast("The targets are unchanged."); return; }
    try {
      Object.assign(targets, await submitting(save, () => api("/sla-targets", { method: "PUT", body: changes })));
      toast("SLA targets saved");
    } catch (error) {
      showFormError(form, error);
    }
  });
  return h("section", { class: "card", id: "sla-targets", "aria-labelledby": "sla-targets-title" },
    h("h2", { id: "sla-targets-title" }, "SLA targets"),
    h("p", { class: "muted small" }, "Hours from creation to resolution for each priority. A ticket is at risk when under 20% of its "
      + "time is left, and breached once the time is up."),
    form);
}

function categoriesCard(categories, reload) {
  const add = h("button", { class: "primary", type: "submit" }, "Add");
  const form = h("form", { class: "form-grid", novalidate: true },
    field("New category", h("input", { name: "name", maxlength: "50" })),
    field("Description", h("input", { name: "description", maxlength: "200" })),
    h("div", { class: "actions" }, add));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    if (showProblems(form, { name: values.name.length >= 2 ? null : "Use at least 2 characters." })) return;
    try {
      await submitting(add, () => api("/categories", { method: "POST", body: { name: values.name, description: values.description || null } }));
      toast(`Category ${values.name} added`);
      forgetLookups();
      reload();
    } catch (error) {
      showFormError(form, error);
    }
  });

  const act = async (work, message) => {
    try { await work(); toast(message); forgetLookups(); reload(); } catch (error) { toast(error.message, "error"); }
  };
  const rows = categories.map((c) => h("tr", {},
    h("td", { class: "title-cell" }, h("strong", {}, c.name), h("span", { class: "muted" }, c.description || "")),
    h("td", { "data-label": "Tickets" }, String(c.ticket_count)),
    h("td", { "data-label": "Status" }, c.is_active ? "Active" : h("span", { class: "badge inactive-badge" }, "Inactive")),
    h("td", {}, h("div", { class: "actions" },
      h("button", {
        type: "button",
        on: {
          click: () => {
            const name = window.prompt("New name for the category", c.name);
            if (name && name.trim() && name.trim() !== c.name) {
              act(() => api(`/categories/${c.category_id}`, { method: "PATCH", body: { name: name.trim() } }), "Category renamed");
            }
          },
        },
      }, "Rename"),
      h("button", {
        type: "button",
        on: { click: () => act(() => api(`/categories/${c.category_id}`, { method: "PATCH", body: { is_active: !c.is_active } }),
          c.is_active ? "Category deactivated" : "Category activated") },
      }, c.is_active ? "Deactivate" : "Activate"),
      c.ticket_count === 0 ? h("button", {
        type: "button", class: "danger",
        on: { click: () => { if (window.confirm(`Delete ${c.name}?`)) act(() => api(`/categories/${c.category_id}`, { method: "DELETE" }), "Category deleted"); } },
      }, "Delete") : null))));
  return h("section", { class: "card" }, h("h2", {}, "Categories"),
    h("div", { class: "table-wrap" }, h("table", { class: "responsive" },
      h("thead", {}, h("tr", {}, ["Category", "Tickets", "Status", h("span", { class: "visually-hidden" }, "Actions")].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, rows))),
    h("h3", {}, "Add a category"), form);
}

function activityCard(isCurrent) {
  const results = h("div");
  const state = { offset: 0 };
  const form = h("form", { class: "form-grid" },
    field("Action", select("action", ACTIONS, "")),
    field("Ticket ID", h("input", { name: "ticket_id", maxlength: "20", placeholder: "e.g. T-1000" })));
  async function load() {
    if (!isCurrent()) return;
    clear(results, loading());
    const values = formValues(form);
    try {
      const page = await api("/activity", { query: { action: values.action, ticket_id: values.ticket_id, limit: 15, offset: state.offset } });
      clear(results, page.items.length ? activityList(page.items) : emptyState("No activity matches."),
        pager(page, (offset) => { state.offset = offset; load(); }));
    } catch (error) {
      clear(results, errorState(error, load));
    }
  }
  let typing;
  form.addEventListener("input", () => { state.offset = 0; clearTimeout(typing); typing = setTimeout(load, 300); });
  form.addEventListener("submit", (event) => { event.preventDefault(); load(); });
  load();
  return h("section", { class: "card" }, h("h2", {}, "Activity monitor"), form, results);
}

export async function adminView(ctx) {
  const { view } = ctx;
  view.append(loading());
  let overview;
  let categories;
  let targets;
  try {
    [overview, categories, targets] = await Promise.all([api("/admin/overview"), api("/categories", { query: { include_inactive: true } }),
      api("/sla-targets")]);
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error));
    return;
  }
  if (!ctx.isCurrent()) return;
  const reload = () => { view.replaceChildren(); adminView(ctx); };
  const users = overview.users;
  const tile = (label, value, href) => h("a", { class: "tile", href }, h("div", { class: "tile-label" }, label),
    h("div", { class: "tile-value" }, String(value)));

  view.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, "Admin dashboard"), h("a", { class: "button", href: "#/admin/users" }, "Manage users")),
    h("section", { class: "tiles", "aria-label": "Users" },
      tile("Active users", users.active, "#/admin/users?is_active=true"),
      tile("Deactivated users", users.inactive, "#/admin/users?is_active=false"),
      ...Object.entries(ROLE_LABELS).map(([role, label]) => tile(`${label}s`, users.by_role[role] || 0, `#/admin/users?role=${role}`))),
    h("div", { class: "grid grid-2" },
      h("section", { class: "card" }, h("h2", {}, "Unresolved tickets per agent"),
        overview.workload.length
          ? meterList(overview.workload.map((w) => ({ label: w.full_name, value: w.open_assigned })))
          : emptyState("No active support agents.")),
      h("section", { class: "card" }, h("h2", {}, "Tickets per category"),
        overview.by_category.length
          ? meterList(overview.by_category.map((c) => ({ label: c.category, value: c.n })))
          : emptyState("No tickets yet."))),
    slaTargetsCard(targets),
    categoriesCard(categories, reload),
    activityCard(ctx.isCurrent));
  if (ctx.query.get("section") === "sla") {     // from the dashboard's "Edit targets" link
    const card = view.querySelector("#sla-targets");
    card.scrollIntoView({ block: "start" });
    card.querySelector("input").focus({ preventScroll: true });
  }
}
