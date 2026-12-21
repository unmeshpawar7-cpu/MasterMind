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

// ------------------------------------------------------------ dashboard: icons, KPI cards, charts

// Series colours, checked for colour-blind separation in this order; every bar also carries its label and figure.
export const STATUS_COLORS = { new: "#257de0", in_progress: "#00b894", pending: "#f2a600", resolved: "#008a17", closed: "#9aa1ab" };
export const PRIORITY_COLORS = { low: "#9aa1ab", medium: "#257de0", high: "#f18a59", critical: "#dc3c3d" };

const ICON_PATHS = {
  inbox: ["M22 12h-6l-2 3h-4l-2-3H2", "M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"],
  open: ["M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20z", "M12 8v4", "M12 16h.01"],
  progress: ["M21 12a9 9 0 1 1-6.22-8.56", "M21 3v6h-6"],
  pending: ["M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20z", "M10 15V9", "M14 15V9"],
  resolved: ["M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20z", "m9 12 2 2 4-4"],
  closed: ["M3 4h18v4H3z", "M5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8", "M10 12h4"],
  alert: ["M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z", "M12 9v4", "M12 17h.01"],
  userCheck: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M9 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8z", "m16 11 2 2 4-4"],
  userPlus: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M9 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8z", "M19 8v6", "M22 11h-6"],
  shield: ["M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z", "m9 12 2 2 4-4"],
  clock: ["M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20z", "M12 6v6l4 2"],
  median: ["M12 20V10", "M18 20V4", "M6 20v-4"],
  filter: ["M22 3H2l8 9.46V19l4 2v-8.54L22 3z"],
};

export function icon(name, size = 20) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
    "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", class: "icon" })) svg.setAttribute(k, v);
  for (const d of ICON_PATHS[name] || []) {
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

// A KPI card: icon, title, figure and a line that explains it. tone picks the tint (blue, teal, amber, green, grey, red, violet).
export function kpiCard({ label, value, sub, iconName, tone = "blue", href }) {
  const shown = typeof value === "number" ? value.toLocaleString() : value;
  const body = [
    h("div", { class: "kpi-head" }, h("span", { class: "kpi-icon" }, icon(iconName)), h("span", { class: "kpi-label" }, label)),
    h("div", { class: "kpi-value" }, shown),
    h("div", { class: "kpi-sub" }, sub),
  ];
  return href ? h("a", { class: `kpi tone-${tone}`, href }, body) : h("div", { class: `kpi tone-${tone}` }, body);
}

// Whole-number axis: about four steps of 1, 2 or 5 x 10^n, with the top at or above the largest value.
export function niceScale(max) {
  if (max <= 4) return { top: Math.max(1, max), step: 1 };
  const rough = max / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough);
  return { top: Math.ceil(max / step) * step, step };
}

function ticksFor(scale) {
  const ticks = [];
  for (let v = 0; v <= scale.top; v += scale.step) ticks.push(v);
  return ticks;
}

function selectable(node, row, onSelect) {
  if (!onSelect) return node;
  node.tabIndex = 0;
  node.classList.add("selectable");
  node.addEventListener("click", () => onSelect(row));
  node.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onSelect(row); } });
  return node;
}

// Horizontal bars: rows of { label, value, color? }, labels on the left, figures on the right, a shared axis below.
export function barChart(rows, { onSelect, unit = "tickets", color = "#257de0", label } = {}) {
  const total = rows.reduce((sum, r) => sum + r.value, 0);
  const scale = niceScale(Math.max(0, ...rows.map((r) => r.value)));
  const steps = scale.top / scale.step;
  const grid = (node) => { node.style.setProperty("--steps", steps); return node; };
  const bars = rows.map((row) => {
    const share = total ? Math.round((row.value / total) * 100) : 0;
    const tip = `${row.label}: ${row.value.toLocaleString()} ${unit}${total ? ` (${share}%)` : ""}`;
    const fill = h("span", { class: `hbar-fill${row.value ? "" : " zero"}` });
    fill.style.width = `${(row.value / scale.top) * 100}%`;
    fill.style.background = row.value ? row.color || color : "";
    const track = grid(h("span", { class: "hbar-track", role: "img", "aria-label": tip, dataset: { tip } }, fill));
    return selectable(h("div", { class: "hbar-row" }, h("span", { class: "hbar-label" }, row.label), track,
      h("span", { class: `hbar-value${row.value ? "" : " muted"}` }, row.value.toLocaleString())), row, onSelect);
  });
  const axis = grid(h("div", { class: "hbar-axis", "aria-hidden": "true" }, ticksFor(scale).map((t) => {
    const tick = h("span", {}, t.toLocaleString());
    tick.style.left = `${(t / scale.top) * 100}%`;
    return tick;
  })));
  return h("div", { class: "chart hbar", role: "group", "aria-label": label || null },
    bars, h("div", { class: "hbar-row axis-row" }, h("span"), axis, h("span")));
}

// Vertical columns: rows of { label, value, color?, tip? } on a whole-number axis; top is shared when given.
export function columnChart(rows, { onSelect, unit = "tickets", color = "#257de0", top, label } = {}) {
  const scale = niceScale(Math.max(top || 0, ...rows.map((r) => r.value)));
  const ticks = ticksFor(scale);
  const plot = h("div", { class: "col-plot" }, rows.map((row) => {
    const tip = `${row.tip || row.label}: ${row.value.toLocaleString()} ${unit}`;
    const bar = h("span", { class: "col-bar" });
    bar.style.height = `${(row.value / scale.top) * 100}%`;
    bar.style.background = row.color || color;
    return selectable(h("div", { class: "col-slot", role: "img", "aria-label": tip, dataset: { tip } },
      h("span", { class: `col-value${row.value ? "" : " muted"}` }, row.value.toLocaleString()), row.value ? bar : null), row, onSelect);
  }));
  plot.style.setProperty("--steps", scale.top / scale.step);
  const yAxis = h("div", { class: "col-yaxis", "aria-hidden": "true" }, ticks.map((t) => {
    const tick = h("span", {}, t.toLocaleString());
    tick.style.bottom = `${(t / scale.top) * 100}%`;
    return tick;
  }));
  return h("div", { class: "chart col", role: "group", "aria-label": label || null },
    yAxis, plot, h("span"), h("div", { class: "col-labels" }, rows.map((row) => h("span", {}, row.label))));
}

// A card for one chart: title, a line saying what is counted, then the chart. `level` keeps the page's
// heading outline in order (2 for a chart straight under the page title, 3 inside a titled section).
export function chartCard(title, subtitle, chart, level = 3) {
  return h("section", { class: "card chart-card" },
    h("div", { class: "chart-head" }, h(`h${level}`, { class: "chart-title" }, title), h("p", { class: "muted small" }, subtitle)), chart);
}
