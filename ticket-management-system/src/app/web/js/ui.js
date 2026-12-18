// DOM helpers. Text always goes in with textContent, never as HTML (no injection from data).

export const STATUS_LABELS = { new: "Open", in_progress: "In progress", pending: "Pending", resolved: "Resolved", closed: "Closed" };
export const PRIORITY_LABELS = { low: "Low", medium: "Medium", high: "High", critical: "Critical" };
export const ROLE_LABELS = { user: "Requester", viewer: "Viewer", clerk: "Support agent", admin: "Admin" };
export const FIELD_LABELS = {
  title: "title", description: "description", priority: "priority", category_id: "category", customer: "customer",
  estimate_hours: "estimate", opened_on: "opened date", status: "status", assignee_id: "assignee", notes: "notes",
};

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "on") for (const [event, handler] of Object.entries(value)) node.addEventListener(event, handler);
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  append(node, children);
  return node;
}

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

export function clear(node, ...children) {
  node.replaceChildren();
  append(node, children);
  return node;
}

export function badge(kind, value, labels) {
  return h("span", { class: `badge ${kind}-${value}` }, labels[value] || value);
}
export const statusBadge = (s) => badge("status", s, STATUS_LABELS);
export const priorityBadge = (p) => badge("priority", p, PRIORITY_LABELS);
export const roleBadge = (r) => h("span", { class: "badge role-badge" }, ROLE_LABELS[r] || r);

export function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(value) {
  if (!value) return "—";
  return new Date(value).toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function timeAgo(value) {
  const seconds = Math.round((Date.now() - new Date(value).getTime()) / 1000);
  const ago = (n, unit) => `${n} ${unit}${n === 1 ? "" : "s"} ago`;
  if (seconds < 45) return "just now";
  if (seconds < 3600) return ago(Math.max(1, Math.round(seconds / 60)), "minute");
  if (seconds < 86400) return ago(Math.round(seconds / 3600), "hour");
  if (seconds < 7 * 86400) return ago(Math.round(seconds / 86400), "day");
  return formatDate(value);
}

export function timeEl(value) {
  return h("time", { datetime: value, title: formatDateTime(value) }, timeAgo(value));
}

export function personName(person, fallback = "—") {
  return person ? person.full_name || person.username : fallback;
}

export function loading(text = "Loading…") {
  return h("div", { class: "loading", role: "status" }, h("span", { class: "spinner", "aria-hidden": "true" }), text);
}

export function errorState(error, retry) {
  return h("div", { class: "notice error", role: "alert" },
    h("p", {}, error.message || "Something went wrong."),
    retry ? h("button", { type: "button", on: { click: retry } }, "Try again") : null);
}

export function emptyState(text) {
  return h("div", { class: "empty" }, text);
}

export function toast(message, kind = "success") {
  const box = document.getElementById("toasts");
  const item = h("div", { class: `toast ${kind}` }, message);
  while (box.children.length >= 3) box.firstElementChild.remove();
  box.append(item);
  setTimeout(() => item.remove(), kind === "error" ? 6000 : 3500);
}

// ------------------------------------------------------------ forms

export function field(label, control, { hint, wide } = {}) {
  const id = control.id || `f-${control.name}`;
  control.id = id;
  return h("div", { class: `field${wide ? " wide" : ""}`, dataset: { field: control.name } },
    h("label", { for: id }, label), control, hint ? h("span", { class: "hint" }, hint) : null);
}

export function select(name, options, value, extra = {}) {
  return h("select", { name, ...extra },
    options.map(([optionValue, text]) => h("option", { value: optionValue, selected: String(optionValue) === String(value ?? "") }, text)));
}

export function formValues(form) {
  const values = {};
  for (const element of form.elements) {
    if (!element.name || element.disabled) continue;
    values[element.name] = element.type === "checkbox" ? element.checked : element.value.trim();
  }
  return values;
}

export function clearErrors(form) {
  form.querySelectorAll(".field-error").forEach((n) => n.remove());
  form.querySelectorAll(".field.invalid").forEach((n) => n.classList.remove("invalid"));
  form.querySelectorAll(".form-error").forEach((n) => n.remove());
}

export function showFieldError(form, name, message) {
  const wrap = form.querySelector(`.field[data-field="${CSS.escape(name)}"]`);
  if (!wrap) return false;
  wrap.classList.add("invalid");
  wrap.append(h("span", { class: "field-error" }, message));
  return true;
}

// Show each problem next to its field; true when there was at least one.
export function showProblems(form, problems) {
  const found = Object.entries(problems).filter(([, problem]) => problem);
  for (const [name, problem] of found) showFieldError(form, name, problem);
  return found.length > 0;
}

// Show an API error on the form: validation details next to their fields, anything else on top.
export function showFormError(form, error) {
  let placed = false;
  for (const detail of error.details || []) {
    const name = String(detail.field || "").split(".").pop();
    placed = showFieldError(form, name, detail.problem) || placed;
  }
  if (!placed || !(error.details || []).length) {
    form.prepend(h("div", { class: "notice error form-error", role: "alert" }, error.message));
  }
}

export async function submitting(button, work) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = "Saving…";
  try { return await work(); } finally { button.disabled = false; button.textContent = label; }
}

// ------------------------------------------------------------ lists

export function pager({ total, limit, offset }, onPage) {
  const first = total === 0 ? 0 : offset + 1;
  const last = Math.min(offset + limit, total);
  return h("div", { class: "pager" },
    h("span", { class: "muted small" }, `${first}–${last} of ${total}`),
    h("div", { class: "actions" },
      h("button", { type: "button", disabled: offset === 0, on: { click: () => onPage(Math.max(0, offset - limit)) } }, "Previous"),
      h("button", { type: "button", disabled: offset + limit >= total, on: { click: () => onPage(offset + limit) } }, "Next")));
}

// A stat tile: a label and one figure, optionally a link.
export function statTile(label, value, href) {
  const shown = typeof value === "number" ? value.toLocaleString() : value;
  const body = [h("div", { class: "tile-label" }, label), h("div", { class: "tile-value" }, shown)];
  return href ? h("a", { class: "tile", href }, body) : h("div", { class: "tile" }, body);
}

// A meter list: name, bar, figure. One series in one hue, so no legend; the figures are the table view.
export function meterList(rows, { onSelect, unit = "tickets" } = {}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  const total = rows.reduce((sum, r) => sum + r.value, 0);
  return h("ul", { class: "meters" }, rows.map((row) => {
    const share = total ? Math.round((row.value / total) * 100) : 0;
    const fill = h("span", { class: "meter-fill" });
    fill.style.width = `${(row.value / max) * 100}%`;
    const track = h("span", {
      class: "meter-track", tabindex: "0", role: "img",
      "aria-label": `${row.label}: ${row.value} (${share}%)`, dataset: { tip: `${row.label}: ${row.value} ${unit}, ${share}%` },
      on: onSelect ? { click: () => onSelect(row), keydown: (e) => { if (e.key === "Enter") onSelect(row); } } : {},
    }, fill);
    return h("li", { class: "meter" }, h("span", { class: "meter-name" }, row.label), track,
      h("span", { class: "meter-value" }, String(row.value)));
  }));
}

export function describeActivity(item) {
  const label = (field, value) => {
    if (value === null || value === undefined || value === "") return "none";
    if (field === "status") return STATUS_LABELS[value] || value;
    if (field === "priority") return PRIORITY_LABELS[value] || value;
    return value;
  };
  switch (item.action) {
    case "created": return "created the ticket";
    case "deleted": return `deleted the ticket “${item.old_value || item.ticket_id}”`;
    case "commented": return "added a comment";
    case "assigned": return item.old_value ? `reassigned from ${item.old_value} to ${item.new_value}` : `assigned to ${item.new_value}`;
    case "unassigned": return `removed the assignee ${item.old_value || ""}`.trim();
    case "seeded": return "demo details added by the seed script";
    case "imported": return `added by the data pipeline (${item.new_value})`;
    case "status_changed":
    case "priority_changed":
    case "updated": {
      const name = FIELD_LABELS[item.field] || item.field;
      if (item.old_value === null && item.new_value === null) return `updated the ${name}`;
      return `changed ${name} from ${label(item.field, item.old_value)} to ${label(item.field, item.new_value)}`;
    }
    default: return item.action;
  }
}
