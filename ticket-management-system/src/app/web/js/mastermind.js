// Tab-local, bounded history. Discard every reference when the authenticated session changes.
import { api, session } from "./api.js";
import { h, clear, icon } from "./ui.js";
import { askCard, riskCard } from "./assistant-tools.js";
import { navigate } from "./router.js";

// Only explicit navigation requests bypass chat. An issue description still needs a preview.
function wantsTicketForm(message) {
  const words = message.trim().toLowerCase().replace(/[.!?]+$/, "").replace(/\s+/g, " ");
  const intent = words.replace(/^(?:(?:can|could|would) you |i (?:want|need) (?:to )?|please )+/, "")
    .replace(/ (?:for me|please)$/, "");
  return /^(?:(?:create|raise|open|file|submit|log|make|start|go to|take me to|show me) (?:me )?)?(?:(?:a|the|new|support|helpdesk) )*ticket(?: creation)?(?: form| page)?$/.test(intent)
    && !["ticket", "a ticket", "the ticket", "support ticket"].includes(intent);
}

// A random UUID. Browsers offer crypto.randomUUID only over HTTPS or on localhost; getRandomValues works everywhere.
function newId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

const base = "/api/v1/assistant";
const quick = ["Create a ticket", "Track my tickets", "Troubleshoot an issue", "Summarize a ticket",
  "Show my pending tickets", "Explore dashboard"];
const mascot = () => h("img", { alt: "", src: "ticket.svg", width: 42, height: 42 });
const button = (text, title, click, cls = "") => h("button",
  { type: "button", class: cls, title, "aria-label": title, on: { click } }, text);

export function mount() {
  const shortcuts = session.hasRole("viewer") ? [...quick, "Ask assistant", "SLA risk"] : quick;
  const root = h("div", { class: "mm" });
  const launcher = button(mascot(), "Open MasterMind AI", () => show(true), "mm-launch");
  const status = h("small", {}, "Checking local model…");
  const log = h("div", { class: "mm-log", role: "log", "aria-label": "Conversation", "aria-live": "polite" });
  const input = h("textarea", { rows: 1, maxlength: 900, placeholder: "Ask about a ticket…", "aria-label": "Message MasterMind AI" });
  const submit = h("button", { type: "submit", "aria-label": "Send message", class: "mm-send" }, "↑");
  const form = h("form", { class: "mm-form" }, input, submit);
  const history = h("div", { class: "mm-history", hidden: true });
  const header = h("div", { class: "mm-head" }, mascot(), h("div", {}, h("strong", {}, "MasterMind AI"), status),
    button("+", "New chat", () => begin()), button("−", "Minimize", () => show(false)),
    button("×", "Close chat", () => { stop(); show(false); }));
  const tools = h("div", { class: "mm-tools" },
    button("History", "Chat history", () => { history.hidden = !history.hidden; }),
    button("Clear chat", "Clear chat", () => { chats = chats.filter(c => c !== current); begin(); }));
  const panel = h("section", { class: "mm-panel", "aria-label": "MasterMind AI", id: "mm-panel", hidden: true },
    header, tools, history, log, form);
  launcher.setAttribute("aria-controls", panel.id);
  launcher.setAttribute("aria-expanded", "false");
  root.append(launcher, panel);
  document.body.append(root);
  let chats = [], current, controller, timer, closing;
  const now = () => new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  function scroll() { log.scrollTop = log.scrollHeight; }
  function stop() {
    controller?.abort();
    controller = null;
    submit.disabled = false;
    log.querySelector("div.mm-typing:not(.mm-text)")?.remove();
    const incomplete = log.querySelector(".mm-text.mm-typing");
    if (incomplete) {
      incomplete.classList.remove("mm-typing");
      incomplete.textContent = "Response stopped.";
    }
  }
  function begin(chat) {
    stop();
    if (!chat) {
      chat = { items: [], context: {}, name: "New conversation" };
      chats = [chat, ...chats.filter(c => c.items.length)].slice(0, 5);
    }
    current = chat;
    history.hidden = true;
    input.value = "";
    clear(log, h("div", { class: "mm-welcome" }, mascot(), h("strong", {}, "Hi! I’m MasterMind AI."),
      h("p", {}, "How can I help you today? Please leave out passwords and private details.")),
      h("div", { class: "mm-suggestions" }, shortcuts.map((q, i) => button([icon(["inbox", "progress", "open", "resolved", "clock", "median", "shield", "alert"][i], 16), q], q, () => send(q, true)))));
    current.items.forEach(render);
    refreshHistory();
    scroll();
    input.focus();
  }
  function refreshHistory() {
    clear(history, chats.map(c => button(c.name, c.name, () => begin(c))));
  }
  function online(ok, model) {
    status.classList.toggle("ready", ok);
    status.textContent = ok ? "Online · " + model : "Offline · ticket tools available";
  }
  async function ping() {
    try {
      const data = await api("/health", { base });
      online(data.online, data.model);
    } catch { online(false); }
  }
  function show(open) {
    clearTimeout(closing);
    clearInterval(timer);
    launcher.setAttribute("aria-expanded", String(open));
    panel.classList.toggle("leaving", !open);
    if (open) {
      launcher.hidden = true;
      panel.hidden = false;
      if (!current) begin();
      input.focus();
      scroll();
      ping();
      timer = setInterval(ping, 60000);
    } else {
      closing = setTimeout(() => {
        panel.hidden = true;
        launcher.hidden = false;
        launcher.focus();
      }, matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 160);
    }
  }
  function render(item) {
    if (item.tool && session.hasRole("viewer")) {
      if (!item.panel) {
        const card = item.tool === "risk" ? riskCard(item.estimate) : askCard(true);
        // Several messages can show the same form at once, so each copy gets its own ids.
        const prefix = newId() + "-";
        for (const control of card.querySelectorAll("[id]")) control.id = prefix + control.id;
        for (const label of card.querySelectorAll("label[for]")) label.htmlFor = prefix + label.htmlFor;
        const output = card.querySelector(".assistant-output");
        new MutationObserver(() => {
          if (output.isConnected && output.childElementCount) output.scrollIntoView({ block: "nearest" });
        }).observe(output, { childList: true });
        item.panel = h("div", { class: "mm-msg mm-tool" }, card,
          h("div", { class: "mm-meta" }, item.time));
      }
      log.append(item.panel);
      log.scrollTop = Math.max(0, log.scrollHeight - Math.max(item.panel.offsetHeight, log.clientHeight));
      return;
    }
    const text = h("div", { class: "mm-text" }, item.text);
    const bubble = h("div", { class: "mm-bubble" }, text);
    const meta = h("div", { class: "mm-meta" }, item.time);
    const wrap = h("div", { class: item.mine ? "mm-msg mine" : "mm-msg" }, bubble, meta);
    if (!item.mine) {
      const copy = button("Copy", "Copy response", async () => {
        try { await navigator.clipboard.writeText(bubble.innerText); copy.textContent = "Copied"; }
        catch { copy.textContent = "Select text to copy"; }
      });
      meta.append(copy);
    }
    if (item.offer && item.cards?.length) bubble.append(h("strong", {}, "Related resolved tickets"));
    for (const card of item.cards || []) {
      bubble.append(h("a", { class: "mm-ticket", href: "#/tickets/" + encodeURIComponent(card.id) },
        h("strong", {}, card.id + " · " + card.status), card.title, h("small", {}, card.priority + " priority"),
        card.excerpt ? h("small", {}, "Latest comment: " + card.excerpt) : null));
    }
    if (item.link) bubble.append(h("a", { href: "#/" + item.link }, "Open " + item.link.replace("/", " ")));
    if (item.ticket && !item.cards && !item.preview) bubble.append(h("a", { href: "#/tickets/" + item.ticket }, item.ticket));
    if (item.sources?.length) bubble.append(h("small", {}, "Handbook · " + item.sources.join(", ")));
    if (item.offer) bubble.append(button("Draft in chat", "Draft a ticket for this issue",
      () => send("Create a ticket for " + item.issue), "mm-action"));
    if (item.preview) {
      const draft = item.preview;
      const controls = h("div", { class: "mm-buttons" });
      const dismiss = state => {
        item.state = state;
        delete draft.token;
        clear(controls, state);
      };
      bubble.append(h("strong", {}, draft.title),
        ...Object.entries(draft.fields).map(([k, v]) => h("div", {}, h("b", {}, k + ": "), String(v))),
        controls);
      if (item.state) controls.append(item.state);
      else controls.append(button("Confirm", "Confirm " + draft.title, async () => {
        if (controller || !draft.token) return;
        const token = draft.token;
        dismiss("Submitting…");
        await request(async add => {
          try {
            const answer = await api("/confirm", { base, method: "POST", body: { confirmed: true, token } });
            dismiss("Confirmed");
            add(answer);
          } catch (err) {
            dismiss("Check ticket history before retrying.");
            throw err;
          }
        });
      }, "mm-action"), button("Cancel", "Cancel change", () => { current.context = {}; dismiss("Cancelled"); }));
    }
    log.append(wrap);
    scroll();
    return text;
  }
  async function request(task) {
    if (controller) return;
    const abort = controller = new AbortController();
    submit.disabled = true;
    const typing = h("div", { class: "mm-typing", role: "status" }, "Thinking", h("span", {}, "•••"));
    log.append(typing);
    scroll();
    function add(data) {
      if (abort.signal.aborted) return;
      typing.remove();
      const item = { ...data, time: now() };
      current.items.push(item);
      if (data.deleted) current.context = {};
      else if (data.preview && data.follow !== "draft") current.context = { ticket: data.ticket };
      else current.context = { ticket: data.ticket, issue: data.issue, follow: data.follow };
      return { item, node: render(item) };
    }
    try { await task(add, abort.signal); }
    catch (err) { add({ text: err.message || "Could not finish the response." }); }
    finally {
      if (controller === abort) {
        stop();
        if (!panel.hidden) input.focus();
      }
    }
  }
  function send(message, fresh = false) {
    if (wantsTicketForm(message)) {
      stop();
      input.value = "";
      current.context = {};
      show(false);
      // Navigating to the same route would reset any unsaved form fields.
      if (location.hash.split("?")[0] !== "#/tickets/new") navigate("#/tickets/new");
      return;
    }
    if (controller || !message.trim()) return;
    input.setCustomValidity("");
    if (message.length > 1000) {
      input.setCustomValidity("Shorten your message to 1,000 characters.");
      input.reportValidity();
      return;
    }
    if (fresh) current.context = {};
    if (current.items.at(-1)?.preview?.token && /^(yes|confirm|ok)$/i.test(message)) {
      log.querySelector(".mm-buttons .mm-action")?.focus();
      return;
    }
    // An edited or superseded preview must not remain actionable.
    for (const item of current.items) {
      if (item.preview?.token) {
        delete item.preview.token;
        item.state = "Superseded";
      }
    }
    log.querySelectorAll(".mm-buttons:has(button)").forEach(el => clear(el, "Superseded"));
    if (!current.items.length) current.name = message.slice(0, 44);
    const mine = { text: message, time: now(), mine: true };
    current.items.push(mine);
    while (current.items.length > 39) {
      current.items.shift();
      log.querySelector(".mm-msg")?.remove();
    }
    render(mine);
    refreshHistory();
    input.value = "";
    const { issue, follow } = current.context;
    const onScreen = location.hash.match(/^#\/tickets\/(T-\d+)(?:[/?]|$)/);
    const ticket = (!fresh && onScreen ? onScreen[1] : current.context.ticket);
    let question = message;
    if (follow === "create" && !/^(create|raise|open|file)\b/i.test(message)) question = "Create a ticket for " + message;
    if (follow === "assign" && /^@?[\w.-]+$/.test(message)) question = "Assign it to " + message;
    if (follow === "draft" && !/^(show|track|how|create|cancel|delete|assign|close|update|summar|confirm|yes|no)/i.test(message))
      question = "Create a ticket for " + issue + "\n" + message;
    return request(async (add, signal) => {
      if (message === "Ask assistant" && session.hasRole("viewer")) {
        add({ tool: "ask" });
        return;
      }
      if (question.length > 1000) throw new Error("Your combined description is too long. Start a new ticket with a shorter description.");
      const response = await fetch(base + "/chat", {
        method: "POST", signal, headers: { Authorization: "Bearer " + session.token, "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, ticket, issue, request_id: newId() })
      });
      if (response.status === 401) { session.clear(); window.dispatchEvent(new CustomEvent("session-expired", { detail: "Sign in again." })); return; }
      if (!response.ok) {
        const problem = await response.json();
        throw new Error(response.status === 422 ? "Check your message and remove private details." : problem.error?.message || "Request failed.");
      }
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "", reply, finished = false;
      while (!signal.aborted) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop();
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.done) finished = true;
          if (event.result) {
            reply = add(event.result);
            if (event.result.offer && reply) {
              reply.node.textContent = "Thinking?";
              reply.node.classList.add("mm-typing");
            }
          }
          if (event.offline) online(false);
          if (event.delta && reply) {
            reply.node.classList.remove("mm-typing");
            reply.item.text += event.delta;
            reply.node.textContent = reply.item.text;
            scroll();
          }
        }
      }
      if (!finished && !signal.aborted) throw new Error("Connection interrupted. Please retry.");
    });
  }
  input.addEventListener("input", () => input.setCustomValidity(""));
  form.addEventListener("submit", e => { e.preventDefault(); send(input.value.trim()); });
  input.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });
  panel.addEventListener("keydown", e => { if (e.key === "Escape") show(false); });
  log.addEventListener("click", e => { if (e.target.closest("a")) show(false); });
  function onRoute() {
    if (!panel.hidden && window.innerWidth < 1280) show(false);
  }
  window.addEventListener("route-changed", onRoute);
  return () => { window.removeEventListener("route-changed", onRoute); stop(); clearTimeout(closing); clearInterval(timer); root.remove(); chats = []; current = null; };
}
