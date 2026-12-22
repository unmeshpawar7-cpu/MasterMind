// One ticket: details, quick actions for agents, the conversation and the history.
import { api, session } from "../api.js";
import { getAgents } from "../lookups.js";
import { canComment, canEdit } from "../permissions.js";
import { navigate } from "../router.js";
import {
  PRIORITY_LABELS, STATUS_LABELS, clear, clearErrors, emptyState, errorState, formatDate, formatDateTime, h, loading,
  personName, priorityBadge, select, showFormError, statusBadge, submitting, timeEl, toast,
} from "../ui.js";
import { activityList } from "./dashboard.js";

function details(ticket) {
  const row = (label, value) => [h("dt", {}, label), h("dd", {}, value)];
  return h("dl", { class: "meta" },
    row("Customer", ticket.customer),
    row("Reporter", personName(ticket.reporter, "Imported")),
    row("Assignee", personName(ticket.assignee, "Unassigned")),
    row("Category", ticket.category ? ticket.category.name : "—"),
    row("Opened on", formatDate(ticket.opened_on)),
    row("Estimate", `${ticket.estimate_hours} h`),
    row("Created", formatDateTime(ticket.created_at)),
    row("Updated", formatDateTime(ticket.updated_at)));
}

function quickActions(ticket, agents, onChange) {
  const me = session.user;
  const status = select("status", Object.entries(STATUS_LABELS), ticket.status, { id: "qa-status" });
  const priority = select("priority", Object.entries(PRIORITY_LABELS), ticket.priority, { id: "qa-priority" });
  const assignee = select("assignee_id", [["", "Unassigned"], ...agents.map((a) => [String(a.user_id), a.full_name])],
    ticket.assignee ? ticket.assignee.user_id : "", { id: "qa-assignee" });
  const change = async (body, message) => {
    try {
      await api(`/tickets/${encodeURIComponent(ticket.ticket_id)}`, { method: "PATCH", body });
      toast(message);
      onChange();
    } catch (error) {
      toast(error.message, "error");
      onChange();
    }
  };
  status.addEventListener("change", () => change({ status: status.value }, `Status set to ${STATUS_LABELS[status.value]}`));
  priority.addEventListener("change", () => change({ priority: priority.value }, `Priority set to ${PRIORITY_LABELS[priority.value]}`));
  assignee.addEventListener("change", () => change({ assignee_id: assignee.value ? Number(assignee.value) : null },
    assignee.value ? "Ticket assigned" : "Assignee removed"));
  const takeIt = ticket.assignee && ticket.assignee.user_id === me.user_id ? null
    : h("button", { type: "button", on: { click: () => change({ assignee_id: me.user_id }, "Assigned to you") } }, "Assign to me");
  return h("section", { class: "card" }, h("h2", {}, "Quick actions"),
    h("div", { class: "form" },
      h("div", { class: "field" }, h("label", { for: "qa-status" }, "Status"), status),
      h("div", { class: "field" }, h("label", { for: "qa-priority" }, "Priority"), priority),
      h("div", { class: "field" }, h("label", { for: "qa-assignee" }, "Assignee"), assignee),
      takeIt));
}

function conversation(ticket, comments, onChange) {
  const list = comments.length
    ? h("ul", { class: "timeline" }, comments.map((c) => h("li", { class: "comment" },
      h("div", { class: "comment-head" }, h("strong", {}, personName(c.author)), h("span", { class: "muted" }, timeEl(c.created_at))),
      h("div", { class: "comment-body" }, c.body))))
    : emptyState("No comments yet.");
  if (!canComment(ticket)) return h("div", {}, list);
  const button = h("button", { class: "primary", type: "submit" }, "Add comment");
  const form = h("form", { class: "form", novalidate: true },
    h("div", { class: "field", dataset: { field: "body" } },
      h("label", { for: "comment-body" }, "Add a comment"),
      h("textarea", { id: "comment-body", name: "body", maxlength: "5000", required: true })),
    h("div", { class: "actions" }, button));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const body = form.elements.body.value.trim();
    if (!body) {
      showFormError(form, { message: "Write something first.", details: [{ field: "body", problem: "Write something first." }] });
      return;
    }
    try {
      await submitting(button, () => api(`/tickets/${encodeURIComponent(ticket.ticket_id)}/comments`, { method: "POST", body: { body } }));
      toast("Comment added");
      onChange("comments");
    } catch (error) {
      showFormError(form, error);
    }
  });
  return h("div", { class: "stack" }, list, form);
}

export async function ticketDetailView(ctx) {
  const { view, params, query } = ctx;
  const id = encodeURIComponent(params.id);
  const tab = query.get("tab") === "activity" ? "activity" : "comments";
  view.append(loading());
  let ticket;
  let comments;
  let activity;
  let agents;
  try {
    [ticket, comments, activity, agents] = await Promise.all([
      api(`/tickets/${id}`), api(`/tickets/${id}/comments`), api(`/tickets/${id}/activity`), getAgents()]);
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error));
    return;
  }
  if (!ctx.isCurrent()) return;

  const reload = (nextTab = tab) => {
    view.replaceChildren();
    ticketDetailView({ ...ctx, query: new URLSearchParams({ tab: nextTab }) });
  };
  const buttons = [];
  if (canEdit(ticket)) buttons.push(h("a", { class: "button", href: `#/tickets/${id}/edit` }, "Edit"));
  if (session.hasRole("admin")) {
    buttons.push(h("button", {
      type: "button", class: "danger",
      on: {
        click: async () => {
          if (!window.confirm(`Delete ${ticket.ticket_id} and its comments? Its history is kept.`)) return;
          try {
            await api(`/tickets/${id}`, { method: "DELETE" });
            toast(`${ticket.ticket_id} deleted`);
            navigate("#/tickets");
          } catch (error) {
            toast(error.message, "error");
          }
        },
      },
    }, "Delete"));
  }

  const panel = h("div");
  const tabButton = (name, label) => h("button", {
    type: "button", role: "tab", "aria-selected": String(tab === name),
    on: { click: () => reload(name) },
  }, label);
  clear(panel, tab === "comments" ? conversation(ticket, comments, reload) : activityList(activity, { showTicket: false }));

  view.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {},
        h("p", { class: "muted small" }, h("a", { href: "#/tickets" }, "Tickets"), ` / ${ticket.ticket_id}`),
        h("div", { class: "ticket-title" }, h("h1", {}, ticket.title || "Untitled ticket"),
          statusBadge(ticket.status), priorityBadge(ticket.priority))),
      h("div", { class: "actions" }, buttons)),
    h("div", { class: "grid grid-main" },
      h("div", { class: "stack" },
        h("section", { class: "card" }, h("h2", {}, "Description"),
          h("p", { class: "description" }, ticket.description || "No description."),
          ticket.notes && session.hasRole("clerk") ? [h("h3", {}, "Internal notes"), h("p", { class: "description" }, ticket.notes)] : null),
        h("section", { class: "card" },
          h("div", { class: "tabs", role: "tablist" },
            tabButton("comments", `Conversation (${comments.length})`), tabButton("activity", `History (${activity.length})`)),
          panel)),
      h("div", { class: "stack" },
        h("section", { class: "card" }, h("h2", {}, "Details"), details(ticket)),
        session.hasRole("clerk") ? quickActions(ticket, agents, () => reload()) : null)));
}
