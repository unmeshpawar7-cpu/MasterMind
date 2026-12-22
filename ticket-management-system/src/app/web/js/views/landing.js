// The landing page: what the service desk does, live totals, how a ticket moves, the SLA promise, roles and FAQ.
// Every figure comes from GET /api/v2/public/overview; nothing here is invented.
import { api, displayName, session } from "../api.js";
import { navigate } from "../router.js";
import { PRIORITY_LABELS, STATUS_COLORS, STATUS_LABELS, h, icon, priorityBadge, skeleton } from "../ui.js";

const TICKET_ID = /^T-\d{3,6}$/;
const TONES = ["blue", "teal", "violet", "amber", "green", "slate"];
const PRIORITY_ORDER = ["critical", "high", "medium", "low"];
const PRIORITY_USE = {
  critical: "A service is down or many people are blocked",
  high: "Important work is blocked with no workaround",
  medium: "A problem that has a workaround",
  low: "Questions and small requests",
};

const reduceMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Section links ("#/home?section=faq") scroll to their section instead of reloading the page.
export function scrollToSection(name, smooth = true) {
  const section = document.getElementById(`lp-${name}`);
  if (!section) return false;
  section.scrollIntoView({ behavior: smooth && !reduceMotion() ? "smooth" : "auto", block: "start" });
  const heading = section.querySelector("h2");
  if (heading) heading.focus({ preventScroll: true });
  return true;
}

const sectionLink = (name, label, props = {}) => h("a", { href: `#/home?section=${name}`, dataset: { section: name }, ...props }, label);

function categoryIcon(name) {
  const n = name.toLowerCase();
  if (/hard|device|laptop|printer/.test(n)) return "monitor";
  if (/soft|app|licen/.test(n)) return "layers";
  if (/network|wi-?fi|vpn|connect/.test(n)) return "wifi";
  if (/access|account|login|password|permission/.test(n)) return "key";
  if (/bill|invoice|payment|financ/.test(n)) return "receipt";
  return "help";
}

export function formatTarget(hours) {
  if (hours >= 48 && hours % 24 === 0) return `${hours / 24} days`;
  return `${Number.isInteger(hours) ? hours : hours.toFixed(1)} h`;
}

const number = (value) => Number(value).toLocaleString("en");

// Count up to the real figure once; with reduced motion, show it at once.
function countUp(node, value, suffix = "") {
  if (reduceMotion() || value === 0) {
    node.textContent = number(value) + suffix;
    return;
  }
  const start = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - start) / 900);
    node.textContent = number(Math.round(value * (1 - (1 - t) ** 3))) + suffix;
    if (t < 1 && node.isConnected) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// Cards rise into place as they scroll into view.
function revealOnScroll(root) {
  const items = root.querySelectorAll(".lp-reveal");
  if (reduceMotion() || !("IntersectionObserver" in window)) {
    items.forEach((item) => item.classList.add("in"));
    return;
  }
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add("in");
        observer.unobserve(entry.target);
      }
    }
  }, { rootMargin: "0px 0px -40px 0px" });
  items.forEach((item) => observer.observe(item));
}

function trackForm() {
  const input = h("input", { id: "lp-track-id", name: "ticket", autocomplete: "off", spellcheck: "false", maxlength: "12",
    placeholder: "T-1001", "aria-describedby": "lp-track-hint" });
  const error = h("p", { class: "lp-track-error", id: "lp-track-error", role: "alert" });
  const form = h("form", { class: "lp-track", novalidate: true, role: "search", "aria-label": "Track a ticket" },
    h("label", { for: "lp-track-id" }, "Ticket number"),
    h("div", { class: "lp-track-row" }, input,
      h("button", { class: "primary", type: "submit" }, icon("search", 18), h("span", {}, "Track"))),
    h("p", { class: "lp-hint", id: "lp-track-hint" },
      session.token ? "The number you got when the ticket was raised, for example T-1001."
        : "The number you got when the ticket was raised, for example T-1001. You will be asked to sign in first."),
    error);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const typed = input.value.trim().toUpperCase();
    const id = /^\d{3,6}$/.test(typed) ? `T-${typed}` : typed;
    if (!TICKET_ID.test(id)) {
      error.textContent = typed ? "Ticket numbers look like T-1001." : "Enter a ticket number, for example T-1001.";
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", "lp-track-hint lp-track-error");
      input.focus();
      return;
    }
    navigate(`#/tickets/${id}`);
  });
  return form;
}

function quickAction(href, iconName, label, sub, props = {}) {
  return h("a", { class: "lp-quick-item", href, ...props },
    h("span", { class: "lp-quick-icon" }, icon(iconName, 18)),
    h("span", {}, h("strong", {}, label), h("span", { class: "lp-quick-sub" }, sub)));
}

function hero(user, docsLinks) {
  const signedIn = Boolean(user);
  const docs = quickAction("/docs", "code", "API docs", "Try the REST API", { class: "lp-quick-item hidden" });
  docsLinks.push(docs);
  return h("section", { class: "lp-hero", "aria-labelledby": "lp-title" },
    h("div", { class: "lp-wrap lp-hero-inner" },
      h("div", { class: "lp-hero-copy" },
        h("p", { class: "lp-eyebrow" }, h("span", { class: "lp-pulse", "aria-hidden": "true" }),
          signedIn ? `Welcome back, ${displayName(user)}` : "MasterMind Service Desk"),
        h("h1", { id: "lp-title" }, "Raise it. Track it. ", h("span", { class: "lp-grad" }, "Resolve it.")),
        h("p", { class: "lp-lead" }, "One place to report IT and service problems, follow every update and get them fixed on time. ",
          "Every ticket has an owner, a deadline and a complete history."),
        h("div", { class: "lp-ctas" },
          signedIn
            ? h("a", { class: "button lp-btn-light", href: "#/dashboard" }, "Go to your dashboard", icon("arrowRight", 18))
            : h("a", { class: "button lp-btn-light", href: "#/tickets/new" }, "Raise a ticket", icon("arrowRight", 18)),
          signedIn
            ? h("a", { class: "button lp-btn-outline", href: "#/tickets/new" }, icon("plus", 18), "Raise a ticket")
            : sectionLink("how", "See how it works", { class: "button lp-btn-outline" })),
        h("ul", { class: "lp-trust" },
          h("li", {}, icon("shield", 16), "Role-based access"),
          h("li", {}, icon("clock", 16), "SLA on every ticket"),
          h("li", {}, icon("history", 16), "Every change recorded"))),
      h("div", { class: "lp-hero-panel", id: "lp-track" },
        h("h2", { tabindex: "-1" }, "Track your ticket"),
        trackForm(),
        h("div", { class: "lp-quick" },
          quickAction("#/tickets/new", "plus", "Raise a ticket", "Takes about a minute"),
          quickAction("#/tickets", "list", "My tickets", "Status and replies"),
          quickAction("#/dashboard", "median", "Dashboard", "Your live overview"),
          docs))));
}

function statTile({ label, value, suffix = "", sub, iconName, tone }) {
  const figure = h("p", { class: "lp-stat-value", dataset: { value: String(value) } }, "0");
  const tile = h("div", { class: `lp-stat tone-${tone}` },
    h("span", { class: "lp-stat-icon" }, icon(iconName, 22)),
    h("div", {}, figure, h("p", { class: "lp-stat-label" }, label), h("p", { class: "lp-stat-sub" }, sub)));
  countUp(figure, value, suffix);
  return tile;
}

function statTiles(overview) {
  const totals = overview.tickets;
  const tiles = [];
  if (totals) {
    const share = totals.total ? Math.round((totals.resolved / totals.total) * 100) : 0;
    tiles.push(
      { label: "Tickets raised", value: totals.total, sub: "in the service desk so far", iconName: "ticket", tone: "blue" },
      { label: "Resolved or closed", value: totals.resolved, sub: `${share}% of all tickets`, iconName: "resolved", tone: "green" },
      { label: "Being worked on", value: totals.unresolved, sub: "open, in progress or pending", iconName: "progress", tone: "amber" });
  }
  tiles.push({ label: "Service categories", value: overview.categories.length, sub: "to route every request", iconName: "layers", tone: "violet" });
  if (!totals) {
    const fastest = Math.min(...Object.values(overview.sla_target_hours));
    tiles.push({ label: "Fastest resolution target", value: fastest, suffix: " h", sub: "for critical tickets", iconName: "timer", tone: "blue" });
  }
  return tiles.map(statTile);
}

function serviceCard(category, index) {
  return h("article", { class: `lp-service tone-${TONES[index % TONES.length]} lp-reveal` },
    h("span", { class: "lp-service-icon" }, icon(categoryIcon(category.name), 24)),
    h("h3", {}, category.name),
    h("p", { class: "lp-service-text" }, category.description || "Requests in this category."),
    h("div", { class: "lp-service-foot" },
      category.tickets === null ? h("span") : h("span", { class: "lp-count" },
        `${number(category.tickets)} ${category.tickets === 1 ? "ticket" : "tickets"}`),
      h("a", { class: "lp-link", href: `#/tickets/new?category=${category.category_id}`,
        "aria-label": `Raise a ticket about ${category.name}` }, "Raise a ticket", icon("arrowRight", 16))));
}

function slaCard(priority, hours, longest) {
  const fill = h("span");
  fill.style.width = `${Math.max(3, (hours / longest) * 100)}%`;
  fill.style.background = `var(--c-${priority})`;
  return h("article", { class: "lp-sla-card lp-reveal" },
    h("div", { class: "lp-sla-head" }, priorityBadge(priority)),
    h("p", { class: "lp-sla-time" }, formatTarget(hours)),
    h("p", { class: "lp-sla-caption" }, "to resolve, counted from the moment it is raised"),
    h("div", { class: "lp-sla-meter", role: "img", "aria-label": `${PRIORITY_LABELS[priority]}: ${formatTarget(hours)}, `
      + `the longest target is ${formatTarget(longest)}` }, fill),
    h("p", { class: "lp-sla-use" }, PRIORITY_USE[priority]));
}

function sectionHead(id, eyebrow, title, text) {
  return h("div", { class: "lp-head" },
    h("p", { class: "lp-kicker" }, eyebrow),
    h("h2", { id, tabindex: "-1" }, title),
    text ? h("p", { class: "lp-sub" }, text) : null);
}

function howItWorks() {
  const steps = [
    ["plus", "Raise", "Describe the problem and pick a category and a priority. You get a ticket number straight away."],
    ["userCheck", "Assign", "A support agent takes it on. The SLA clock is already running, so nothing waits unseen."],
    ["chat", "Track", "Follow each status change and reply in the comments. Every change is recorded with who and when."],
    ["resolved", "Resolve", "The fix is confirmed and the ticket is resolved, then closed. Dashboards show how fast it went."],
  ];
  return h("section", { class: "lp-section lp-alt", id: "lp-how", "aria-labelledby": "lp-how-title" },
    h("div", { class: "lp-wrap" },
      sectionHead("lp-how-title", "How it works", "From problem to fixed, in four steps",
        "The same clear path for every request, whoever raises it."),
      h("ol", { class: "lp-steps" }, steps.map(([iconName, title, text], i) =>
        h("li", { class: "lp-step lp-reveal", dataset: { step: String(i + 1) } },
          h("span", { class: "lp-step-icon" }, icon(iconName, 22)),
          h("h3", {}, title), h("p", {}, text)))),
      h("div", { class: "lp-flow lp-reveal" },
        h("p", { class: "lp-flow-title" }, "Every ticket moves through the same statuses:"),
        h("ol", { class: "lp-flow-list" }, Object.entries(STATUS_LABELS).map(([status, label]) => {
          const dot = h("span", { class: "lp-dot", "aria-hidden": "true" });
          dot.style.background = STATUS_COLORS[status];
          return h("li", {}, dot, label);
        })))));
}

function roles() {
  const cards = [
    ["ticket", "Requesters", ["Raise tickets in any category", "Follow and comment on your own tickets", "A dashboard of your own work"]],
    ["headset", "Support agents", ["See and pick up every ticket", "Assign, prioritise and change status", "Reply to requesters in comments"]],
    ["eye", "Viewers", ["Read every ticket and its history", "Dashboards and ticket analytics", "Ask the assistant, change nothing"]],
    ["shield", "Admins", ["Manage users, roles and categories", "Set the SLA targets", "Run and monitor data imports"]],
  ];
  return h("section", { class: "lp-section lp-alt", id: "lp-roles", "aria-labelledby": "lp-roles-title" },
    h("div", { class: "lp-wrap" },
      sectionHead("lp-roles-title", "Built for everyone involved", "The right view for each role",
        "The server checks every request against your role, so people see exactly what they should."),
      h("div", { class: "lp-grid lp-roles-grid" }, cards.map(([iconName, title, points], i) =>
        h("article", { class: `lp-role tone-${TONES[i]} lp-reveal` },
          h("span", { class: "lp-service-icon" }, icon(iconName, 24)),
          h("h3", {}, title),
          h("ul", {}, points.map((point) => h("li", {}, icon("check", 16), point))))))));
}

function faq() {
  const items = [
    ["How do I raise a ticket?", "Sign in and choose New ticket. Describe the problem, pick a category and a priority, and you get a "
      + "ticket number such as T-1001 straight away. No account yet? Register, or ask an administrator if registration is closed."],
    ["How can I track my ticket?", "Type its number into Track your ticket at the top of this page, or open Tickets after signing in. "
      + "Every status change, assignment and comment is listed in the ticket's history with its time."],
    ["What do the statuses mean?", "Open: received and waiting for a support agent. In progress: someone is working on it. Pending: "
      + "waiting for information or for someone else. Resolved: fixed. Closed: finished, and no longer edited."],
    ["How quickly will my ticket be resolved?", "It depends on the priority; the targets are in Our response promise above. The "
      + "clock starts when the ticket is raised, and the support team sees which tickets are close to their deadline."],
    ["Who can see my ticket?", "You and the support team. Requesters only ever see their own tickets; viewers can read every ticket "
      + "but cannot change anything."],
    ["I forgot my password. What now?", "Ask an administrator to set a new one from the Users page. Once you are signed in, you can "
      + "change it yourself on your Profile page."],
    ["Can other systems connect to the service desk?", "Yes. Everything on this site goes through a documented REST API, so other "
      + "systems can raise and read tickets with their own accounts."],
  ];
  return h("section", { class: "lp-section", id: "lp-faq", "aria-labelledby": "lp-faq-title" },
    h("div", { class: "lp-wrap lp-faq-wrap" },
      sectionHead("lp-faq-title", "FAQ", "Frequently asked questions", null),
      h("div", { class: "lp-faq" }, items.map(([question, answer]) =>
        h("details", { class: "lp-faq-item" },
          h("summary", {}, h("span", {}, question), h("span", { class: "lp-faq-sign", "aria-hidden": "true" })),
          h("p", {}, answer))))));
}

function ctaBand(user, registerLinks) {
  const register = h("a", { class: "button lp-btn-outline", href: "#/register" }, "Create an account");
  if (!user) registerLinks.push(register);
  return h("section", { class: "lp-section lp-cta-wrap", "aria-labelledby": "lp-cta-title" },
    h("div", { class: "lp-wrap" },
      h("div", { class: "lp-cta lp-reveal" },
        h("div", {},
          h("h2", { id: "lp-cta-title" }, "Have a problem? Let's get it fixed."),
          h("p", {}, "Raise a ticket in about a minute and follow it all the way to resolved.")),
        h("div", { class: "lp-ctas" },
          h("a", { class: "button lp-btn-light", href: "#/tickets/new" }, "Raise a ticket", icon("arrowRight", 18)),
          user ? h("a", { class: "button lp-btn-outline", href: "#/dashboard" }, "Open the dashboard") : register))));
}

function footer(user, docsLinks, registerLinks) {
  const docs = h("li", { class: "hidden" }, h("a", { href: "/docs" }, "API docs (Swagger)"));
  const redoc = h("li", { class: "hidden" }, h("a", { href: "/redoc" }, "API reference (ReDoc)"));
  docsLinks.push(docs, redoc);
  const register = h("li", {}, h("a", { href: "#/register" }, "Register"));
  if (!user) registerLinks.push(register);
  const column = (label, links) => h("nav", { class: "lp-footer-col", "aria-label": `${label} links` },
    h("h2", {}, label), h("ul", {}, links));
  return h("footer", { class: "lp-footer" },
    h("div", { class: "lp-wrap lp-footer-grid" },
      h("div", { class: "lp-footer-brand" },
        h("p", { class: "lp-footer-name" }, h("span", { class: "brand-mark", "aria-hidden": "true" }, "TM"), "MasterMind Service Desk"),
        h("p", {}, "Ticket management for teams that want every request owned, on time and on record.")),
      column("Service desk", [
        h("li", {}, h("a", { href: "#/tickets/new" }, "Raise a ticket")),
        h("li", {}, sectionLink("track", "Track a ticket")),
        h("li", {}, sectionLink("how", "How it works")),
        h("li", {}, sectionLink("sla", "Response promise")),
        h("li", {}, sectionLink("faq", "FAQ"))]),
      column("Account", user
        ? [h("li", {}, h("a", { href: "#/dashboard" }, "Dashboard")), h("li", {}, h("a", { href: "#/profile" }, "Profile"))]
        : [h("li", {}, h("a", { href: "#/login" }, "Sign in")), register]),
      column("Developers", [docs, redoc, h("li", {}, h("a", { href: "/health" }, "Service status"))])));
}

export async function landingView(ctx) {
  const { view, query } = ctx;
  const user = session.token ? session.user : null;
  const docsLinks = [];
  const registerLinks = [];

  const stats = h("div", { class: "lp-stats-grid", "aria-busy": "true" }, [1, 2, 3, 4].map(() => skeleton("lp-stat-skeleton")));
  const statsNote = h("p", { class: "lp-stats-note" });
  const services = h("div", { class: "lp-grid lp-services-grid", "aria-busy": "true" },
    [1, 2, 3, 4, 5, 6].map(() => skeleton("lp-card-skeleton")));
  const sla = h("div", { class: "lp-grid lp-sla-grid", "aria-busy": "true" }, [1, 2, 3, 4].map(() => skeleton("lp-card-skeleton")));

  const root = h("div", { class: "landing" },
    hero(user, docsLinks),
    h("section", { class: "lp-stats", "aria-labelledby": "lp-stats-title" },
      h("div", { class: "lp-wrap" },
        h("h2", { id: "lp-stats-title", class: "visually-hidden" }, "The service desk in numbers"),
        stats, statsNote)),
    h("section", { class: "lp-section", id: "lp-services", "aria-labelledby": "lp-services-title" },
      h("div", { class: "lp-wrap" },
        sectionHead("lp-services-title", "Services", "What we can help with",
          "Pick the closest category when you raise a ticket, and it reaches the right people first time."),
        services)),
    howItWorks(),
    h("section", { class: "lp-section", id: "lp-sla", "aria-labelledby": "lp-sla-title" },
      h("div", { class: "lp-wrap" },
        sectionHead("lp-sla-title", "Our response promise", "Resolution targets by priority",
          "Each priority has a target time to resolve. The support team sees which tickets are on track, at risk or overdue."),
        sla)),
    roles(),
    faq(),
    ctaBand(user, registerLinks),
    footer(user, docsLinks, registerLinks));
  view.append(root);
  revealOnScroll(root);

  let overview = null;
  try {
    overview = await api("/public/overview");
  } catch {
    overview = null;
  }
  if (!ctx.isCurrent()) return;

  if (overview) {
    stats.replaceChildren(...statTiles(overview));
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    statsNote.textContent = overview.tickets ? `Live from the service desk database at ${time}.` : "";
    services.replaceChildren(...overview.categories.map(serviceCard));
    if (!overview.categories.length) services.replaceChildren(h("p", { class: "muted" }, "No service categories have been set up yet."));
    const targets = overview.sla_target_hours;
    const longest = Math.max(...Object.values(targets));
    sla.replaceChildren(...PRIORITY_ORDER.filter((p) => p in targets).map((p) => slaCard(p, targets[p], longest)));
    if (overview.api_docs) docsLinks.forEach((link) => link.classList.remove("hidden"));
    if (!overview.registration_open) registerLinks.forEach((link) => link.remove());
  } else {
    stats.replaceChildren();
    statsNote.textContent = "Live figures are unavailable right now.";
    const retry = h("button", { type: "button", class: "ghost", on: { click: () => navigate(window.location.hash) } }, "Try again");
    services.replaceChildren(h("div", { class: "notice warning" }, "The service list could not be loaded. ", retry));
    sla.replaceChildren(h("p", { class: "muted" }, "The resolution targets could not be loaded."));
  }
  for (const node of [stats, services, sla]) node.removeAttribute("aria-busy");
  revealOnScroll(root);

  const section = query.get("section");
  if (section) scrollToSection(section, false);
}
