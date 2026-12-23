// A small hash router: "#/tickets/T-1000?tab=activity" -> the matching view, with route guards.
import { session } from "./api.js";
import { clear, h } from "./ui.js";

const routes = [];
let current = 0;

export function route(pattern, view, { auth = true, role = null, title = "" } = {}) {
  const keys = [];
  const regex = new RegExp("^" + pattern.replace(/:(\w+)/g, (_, key) => { keys.push(key); return "([^/]+)"; }) + "$");
  routes.push({ regex, keys, view, auth, role, title });
}

export function navigate(hash) {
  if (window.location.hash === hash) render();
  else window.location.hash = hash;
}

export function currentQuery() {
  const [, query = ""] = window.location.hash.slice(1).split("?");
  return new URLSearchParams(query);
}

// Change the query string of the current page without adding history entries.
export function replaceQuery(params) {
  const [path] = window.location.hash.slice(1).split("?");
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "" && value !== false) query.set(key, value);
  }
  const text = query.toString();
  history.replaceState(null, "", `#${path}${text ? `?${text}` : ""}`);
}

let enterTimer = 0;

export async function render() {
  const view = document.getElementById("view");
  const [path = "/", queryText = ""] = window.location.hash.slice(1).split("?");
  const token = ++current;
  const match = routes.map((r) => ({ r, m: r.regex.exec(path || "/") })).find((x) => x.m);
  if (!match) return navigate(session.token ? "#/dashboard" : "#/");
  const { r, m } = match;
  if (r.auth && !session.token) return navigate(`#/login?next=${encodeURIComponent("#" + path + (queryText ? `?${queryText}` : ""))}`);
  // Signed in: the start page is the dashboard ("#/home" still shows the landing page).
  if (!r.auth && session.token && ["", "/", "/login", "/register"].includes(path)) return navigate("#/dashboard");
  document.body.dataset.page = path === "" || path === "/" || path === "/home" ? "home" : path.split("/")[1];
  document.title = `${r.title || "Ticket Management"} · Ticket Management System`;
  window.dispatchEvent(new CustomEvent("route-changed", { detail: path }));
  if (r.role && !session.hasRole(r.role)) {
    clear(view, h("div", { class: "notice error", role: "alert" }, "You do not have access to this page."));
    return;
  }
  const params = Object.fromEntries(r.keys.map((key, i) => [key, decodeURIComponent(m[i + 1])]));
  const ctx = { params, query: new URLSearchParams(queryText), view, isCurrent: () => token === current };
  clear(view);
  view.classList.add("view-enter");                       // the new page fades in once; redraws inside it do not
  clearTimeout(enterTimer);
  enterTimer = setTimeout(() => view.classList.remove("view-enter"), 1500);
  view.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  await r.view(ctx);
}

export function start() {
  window.addEventListener("hashchange", render);
  render();
}
