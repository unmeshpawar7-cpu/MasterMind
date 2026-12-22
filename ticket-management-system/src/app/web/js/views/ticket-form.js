// Create and edit a ticket. Support agents see the agent-only fields; requesters see their four.
import { api, session } from "../api.js";
import { getAgents, getCategories } from "../lookups.js";
import { canEdit } from "../permissions.js";
import { navigate } from "../router.js";
import {
  PRIORITY_LABELS, STATUS_LABELS, clearErrors, errorState, field, formValues, h, loading, select, showFormError,
  showProblems, submitting, toast, todayIso,
} from "../ui.js";

const NUMBER_FIELDS = ["category_id", "assignee_id"];

function buildForm(ticket, categories, agents, presetCategory = "") {
  const agent = session.hasRole("clerk");
  const value = (name, fallback = "") => (ticket && ticket[name] !== null && ticket[name] !== undefined ? ticket[name] : fallback);
  const categoryOptions = [["", "No category"], ...categories.map((c) => [String(c.category_id), c.name])];
  if (ticket && ticket.category && !categories.some((c) => c.category_id === ticket.category.category_id)) {
    categoryOptions.push([String(ticket.category.category_id), `${ticket.category.name} (inactive)`]);
  }
  const fields = [
    field("Title", h("input", { name: "title", value: value("title"), maxlength: "200", required: true }), { wide: true }),
    field("Description", h("textarea", { name: "description", maxlength: "10000", text: value("description") }),
      { wide: true, hint: "What happened, what you expected, and any error messages" }),
    field("Priority", select("priority", Object.entries(PRIORITY_LABELS), value("priority", "medium"))),
    field("Category", select("category_id", categoryOptions, ticket && ticket.category ? ticket.category.category_id : presetCategory)),
  ];
  if (agent) {
    const assignee = ticket && ticket.assignee ? ticket.assignee.user_id : "";
    fields.push(
      h("fieldset", { class: "wide" }, h("legend", {}, "Support agent fields"),
        h("div", { class: "form-grid" },
          field("Status", select("status", Object.entries(STATUS_LABELS), value("status", "new"))),
          field("Assignee", select("assignee_id", [["", "Unassigned"], ...agents.map((a) => [String(a.user_id), a.full_name])], assignee)),
          field("Customer", h("input", { name: "customer", value: value("customer"), maxlength: "100" }),
            { hint: ticket ? null : "Leave empty to use your own name" }),
          field("Estimate (hours)", h("input", { name: "estimate_hours", type: "number", min: "0", step: "0.5", value: value("estimate_hours") })),
          field("Opened on", h("input", { name: "opened_on", type: "date", value: value("opened_on"), max: todayIso() }),
            { hint: "Today or earlier" }),
          ticket ? field("Internal notes", h("textarea", { name: "notes", maxlength: "10000", text: value("notes") }), { wide: true }) : null)));
  }
  return h("form", { class: "form", novalidate: true }, h("div", { class: "form-grid" }, fields));
}

// The values to send: typed, and (when editing) only those that changed.
function payload(form, ticket) {
  const raw = formValues(form);
  const body = {};
  for (const [name, text] of Object.entries(raw)) {
    let value = text;
    if (NUMBER_FIELDS.includes(name)) value = text === "" ? null : Number(text);
    else if (name === "estimate_hours") value = text === "" ? null : Number(text);
    else if (["description", "notes", "customer", "opened_on"].includes(name)) value = text === "" ? null : text;
    body[name] = value;
  }
  if (!ticket) {
    return Object.fromEntries(Object.entries(body).filter(([, v]) => v !== null && v !== ""));
  }
  const current = {
    ...ticket, category_id: ticket.category ? ticket.category.category_id : null,
    assignee_id: ticket.assignee ? ticket.assignee.user_id : null,
  };
  const changes = {};
  for (const [name, value] of Object.entries(body)) {
    const before = current[name] === undefined ? null : current[name];
    if (value === null && ["customer", "opened_on", "estimate_hours"].includes(name)) continue;
    if (String(value ?? "") !== String(before ?? "")) changes[name] = value;
  }
  return changes;
}

function validate(form, ticket) {
  const values = formValues(form);
  const problems = { title: values.title.length >= 3 ? null : "Use at least 3 characters." };
  // Only a date being set now is checked, so an old ticket with a bad date can still be edited.
  const changedDate = values.opened_on && (!ticket || values.opened_on !== ticket.opened_on);
  if (changedDate && values.opened_on > todayIso()) problems.opened_on = "The opened date cannot be in the future.";
  if ("estimate_hours" in values && values.estimate_hours !== "" && !(Number(values.estimate_hours) >= 0)) {
    problems.estimate_hours = "Use 0 or more hours.";
  }
  return !showProblems(form, problems);
}

export async function ticketFormView(ctx) {
  const { view, params } = ctx;
  const editing = Boolean(params.id);
  view.append(loading());
  let ticket = null;
  let categories;
  let agents;
  try {
    [ticket, categories, agents] = await Promise.all([
      editing ? api(`/tickets/${encodeURIComponent(params.id)}`) : null, getCategories(), getAgents()]);
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error));
    return;
  }
  if (!ctx.isCurrent()) return;
  if (editing && !canEdit(ticket)) {
    view.replaceChildren(h("div", { class: "notice error", role: "alert" },
      ticket.status === "closed" ? "This ticket is closed and can no longer be edited." : "You cannot edit this ticket."));
    return;
  }

  const wanted = ctx.query.get("category");
  const preset = !editing && categories.some((c) => String(c.category_id) === wanted) ? wanted : "";
  const form = buildForm(ticket, categories, agents, preset);
  const save = h("button", { class: "primary", type: "submit" }, editing ? "Save changes" : "Create ticket");
  const cancelHref = editing ? `#/tickets/${encodeURIComponent(ticket.ticket_id)}` : "#/tickets";
  form.append(h("div", { class: "actions" }, save, h("a", { class: "button", href: cancelHref }, "Cancel")));
  view.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, editing ? `Edit ${ticket.ticket_id}` : "New ticket")),
    h("div", { class: "card" }, form));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    if (!validate(form, ticket)) return;
    const body = payload(form, ticket);
    if (editing && !Object.keys(body).length) {
      toast("Nothing changed");
      return;
    }
    try {
      const saved = await submitting(save, () => (editing
        ? api(`/tickets/${encodeURIComponent(ticket.ticket_id)}`, { method: "PATCH", body })
        : api("/tickets", { method: "POST", body })));
      toast(editing ? "Ticket updated" : `Ticket ${saved.ticket_id} created`);
      navigate(`#/tickets/${encodeURIComponent(saved.ticket_id)}`);
    } catch (error) {
      showFormError(form, error);
    }
  });
}
