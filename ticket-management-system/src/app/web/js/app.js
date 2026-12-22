// Start the app: navigation, routes and session events.
import { api, displayName, refreshUser, session } from "./api.js";
import { navigate, route, start } from "./router.js";
import { ROLE_LABELS, clear, h, toast } from "./ui.js";
import { adminView } from "./views/admin.js";
import { assistantView } from "./views/assistant.js";
import { loginView, registerView } from "./views/auth.js";
import { landingView, scrollToSection } from "./views/landing.js";
import { dashboardView } from "./views/dashboard.js";
import { pipelineRunView, pipelineView } from "./views/pipeline.js";
import { profileView } from "./views/profile.js";
import { ticketDetailView } from "./views/ticket-detail.js";
import { ticketFormView } from "./views/ticket-form.js";
import { ticketsView } from "./views/tickets.js";
import { usersView } from "./views/users.js";

route("/", landingView, { auth: false, title: "Home" });
route("/home", landingView, { auth: false, title: "Home" });
route("/login", loginView, { auth: false, title: "Sign in" });
route("/register", registerView, { auth: false, title: "Create an account" });
route("/dashboard", dashboardView, { title: "Dashboard" });
route("/tickets", ticketsView, { title: "Tickets" });
route("/tickets/new", ticketFormView, { title: "New ticket" });
route("/tickets/:id", ticketDetailView, { title: "Ticket" });
route("/tickets/:id/edit", ticketFormView, { title: "Edit ticket" });
route("/assistant", assistantView, { role: "viewer", title: "Assistant" });
route("/profile", profileView, { title: "Profile" });
route("/admin", adminView, { role: "admin", title: "Admin dashboard" });
route("/admin/users", usersView, { role: "admin", title: "Users" });
route("/admin/pipeline", pipelineView, { role: "admin", title: "Data pipeline" });
route("/admin/pipeline/:id", pipelineRunView, { role: "admin", title: "Pipeline run" });

const nav = document.getElementById("nav");
const toggle = document.getElementById("nav-toggle");

async function logout() {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch {
    // The session ends locally even if the server could not be reached.
  }
  session.clear();
  toast("You are signed out");
  navigate("#/login");
}

// Up to two initials for the avatar: "Ada Admin" -> "AA".
function initials(name) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0].toUpperCase()).join("") || "?";
}

function userChip(user) {
  const name = displayName(user);
  const role = ROLE_LABELS[user.role] || user.role;
  return h("a", { href: "#/profile", class: `user-chip role-${user.role}`, title: `${name} (${role}): your profile` },
    h("span", { class: "avatar", "aria-hidden": "true" }, initials(name)),
    h("span", { class: "user-meta" }, h("span", { class: "user-name" }, name), h("span", { class: "user-role" }, role)));
}

function renderNav(path = window.location.hash.slice(1).split("?")[0]) {
  const user = session.user;
  if (!user || !session.token) {
    const home = path === "" || path === "/" || path === "/home";
    const here = (href) => (path === href || (href === "/" && home) ? { class: "active", "aria-current": "page" } : {});
    const section = (name, label) => h("a", { href: `#/home?section=${name}`, dataset: { section: name } }, label);
    clear(nav,
      h("a", { href: "#/", ...here("/") }, "Home"),
      section("services", "Services"),
      section("how", "How it works"),
      section("faq", "FAQ"),
      h("a", { href: "#/login", ...here("/login") }, "Sign in"),
      h("a", { href: "#/register", class: path === "/register" ? "nav-cta active" : "nav-cta",
        "aria-current": path === "/register" ? "page" : null }, "Register"));
  } else {
    const links = [["/dashboard", "Dashboard"], ["/tickets", "Tickets"], ["/tickets/new", "New ticket"]];
    if (session.hasRole("viewer")) links.push(["/assistant", "Assistant"]);
    if (session.hasRole("admin")) links.push(["/admin", "Admin"], ["/admin/users", "Users"], ["/admin/pipeline", "Pipeline"]);
    links.push(["/profile", "Profile"]);
    clear(nav,
      links.map(([href, label]) => {
        const active = href === "/tickets" ? path === "/tickets" || /^\/tickets\/(?!new)/.test(path)
          : href === "/admin/pipeline" ? path.startsWith(href) : path === href;
        return h("a", { href: `#${href}`, class: active ? "active" : null, "aria-current": active ? "page" : null }, label);
      }),
      userChip(user),
      h("button", { type: "button", class: "link sign-out", on: { click: logout } }, "Sign out"));
  }
  nav.classList.remove("open");
  toggle.setAttribute("aria-expanded", "false");
}

// Day and night: the switch flips the theme. Each account remembers its own theme on this browser; "last" covers the sign-in page.
const themeKey = () => (session.user ? `tms.theme.${session.user.user_id}` : null);
const themeSwitch = document.getElementById("theme-switch");
const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");

function applyTheme(theme, animate = false) {
  const root = document.documentElement;
  if (animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    root.classList.add("theme-changing");
    setTimeout(() => root.classList.remove("theme-changing"), 400);
  }
  root.dataset.theme = theme;
  const dark = theme === "dark";
  themeSwitch.setAttribute("aria-checked", String(dark));
  themeSwitch.title = dark ? "Switch to day mode" : "Switch to night mode";
}

function savedTheme() {
  try { return (themeKey() && localStorage.getItem(themeKey())) || localStorage.getItem("tms.theme.last"); } catch { return null; }
}

function themeForSession() {
  return savedTheme() || (prefersDark.matches ? "dark" : "light");
}

applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
themeSwitch.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try {
    if (themeKey()) localStorage.setItem(themeKey(), next);
    localStorage.setItem("tms.theme.last", next);
  } catch { /* storage blocked: the choice lasts until the page closes */ }
  applyTheme(next, true);
});
prefersDark.addEventListener("change", (event) => {
  if (!savedTheme()) applyTheme(event.matches ? "dark" : "light", true);
});
// Signing in as someone else switches to that person's theme.
window.addEventListener("session-changed", () => {
  const theme = themeForSession();
  if (theme !== document.documentElement.dataset.theme) applyTheme(theme);
});

toggle.addEventListener("click", () => {
  const open = nav.classList.toggle("open");
  toggle.setAttribute("aria-expanded", String(open));
});
window.addEventListener("route-changed", (event) => renderNav(event.detail));
window.addEventListener("session-changed", () => renderNav());
window.addEventListener("session-expired", (event) => {
  navigate(`#/login?reason=${encodeURIComponent(event.detail || "Please sign in again.")}`);
});

// Section links on the landing page scroll in place; from any other page they open it at that section.
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-section]");
  if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (scrollToSection(link.dataset.section)) {
    event.preventDefault();
    history.replaceState(null, "", link.getAttribute("href"));
    nav.classList.remove("open");
    toggle.setAttribute("aria-expanded", "false");
  }
});

// The skip link moves focus without touching the hash, which the router owns.
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  document.getElementById("view").focus();
});

renderNav();
start();
// A reload keeps the session from sign-in; bring its name and role up to date.
// The dashboard reads the user with its own data (one call fewer); every other page checks the name and role here.
const onDashboard = ["", "/", "/dashboard"].includes(window.location.hash.slice(1).split("?")[0]);
if (session.token && !onDashboard) refreshUser().catch(() => {});
