// The assistant page: ask about tickets or the handbook (Module 21), and score a ticket's SLA risk (Module 19).
// Both call the v1 API with the signed-in user's token; viewers and above may use them.
import { api } from "../api.js";
import { clearErrors, field, formValues, h, select, showFormError, showProblems, submitting } from "../ui.js";

const V1 = { base: "/api/v1" };
const EXAMPLES = ["How many tickets have status pending?", "Show me T-101",
  "How quickly must an urgent ticket get a first response?", "What do I need before escalating to engineering?"];

function metaRows(rows) {
  return h("dl", { class: "meta" }, rows.flatMap(([label, value]) => [h("dt", {}, label), h("dd", {}, value)]));
}

function answerCard(result) {
  return h("div", { class: "assistant-answer", role: "status" },
    h("p", { class: "answer-text" }, result.answer),
    metaRows([
      ["Tools used", result.tools.length ? result.tools.join(", ") : "none"],
      ["Handbook sources", result.sources.length ? result.sources.join(", ") : "none"],
      ["Personal data removed", result.redacted.length ? result.redacted.join(", ") : "none"],
      ["Model", `${result.route}${result.cached ? " (from the cache, no cost)" : ""}`],
      ["Trace", `${result.trace_id} · prompt ${result.prompt_version}`],
    ]));
}

export function askCard(localOnly = false) {
  const button = h("button", { class: "primary", type: "submit" }, "Ask");
  const question = h("textarea", { name: "question", maxlength: "1000", rows: "3", placeholder: EXAMPLES[0] });
  const output = h("div", { class: "assistant-output" });
  const form = h("form", { class: "form", novalidate: true },
    field("Your question", question, { wide: true,
      hint: "Ticket counts by status, one ticket by its ID, or the support handbook. Emails, phone numbers, "
        + "card and PAN numbers are removed before the assistant sees the question." }),
    h("div", { class: "chip-row" }, EXAMPLES.map((text) =>
      h("button", { type: "button", class: "chip", on: { click: () => { question.value = text; question.focus(); } } }, text))),
    h("div", { class: "actions" }, button));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const text = formValues(form).question;
    if (showProblems(form, { question: text.length < 3 ? "Type a question of at least 3 characters." : null })) return;
    output.replaceChildren();
    try {
      const result = await submitting(button, () => api("/assistant/ask", { ...V1, query: localOnly ? { local_only: true } : {}, method: "POST", body: { question: text } }));
      output.replaceChildren(answerCard(result));
    } catch (error) {
      showFormError(form, error);
    }
  });
  return h("section", { class: "card" }, h("h2", {}, "Ask the assistant"),
    h("p", { class: "muted" }, "Answers come only from read-only tools over the live tickets and from the handbook."),
    form, output);
}

function number(name, value, extra = {}) {
  return h("input", { name, type: "number", inputmode: "decimal", value, required: true, ...extra });
}

export function riskCard(estimate = null) {
  const button = h("button", { class: "primary", type: "submit" }, "Score the risk");
  const output = h("div", { class: "assistant-output" });
  const form = h("form", { class: "form form-grid", novalidate: true },
    field("Estimated hours", number("estimate_hours", estimate ?? "8", { min: "0", step: "0.5" })),
    field("Attachments", number("attachments", "1", { min: "1", step: "1" })),
    field("Marked urgent", select("is_urgent", [["0", "No"], ["1", "Yes"]], "0")),
    field("Customer's past SLA misses", number("customer_past_breaches", "0", { min: "0", step: "1" })),
    field("Tickets in the queue", number("queue_size", "10", { min: "0", step: "1" })),
    field("Channel", select("channel", [["email", "Email"], ["phone", "Phone"]], "email")),
    h("div", { class: "actions wide" }, button));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const v = formValues(form);
    const problems = {
      estimate_hours: v.estimate_hours === "" || Number(v.estimate_hours) < 0 ? "Enter 0 or more hours." : null,
      attachments: !Number.isInteger(Number(v.attachments)) || Number(v.attachments) < 1 ? "Enter a whole number, 1 or more." : null,
      customer_past_breaches: !Number.isInteger(Number(v.customer_past_breaches)) || v.customer_past_breaches === ""
        || Number(v.customer_past_breaches) < 0 ? "Enter a whole number, 0 or more." : null,
      queue_size: !Number.isInteger(Number(v.queue_size)) || v.queue_size === "" || Number(v.queue_size) < 0
        ? "Enter a whole number, 0 or more." : null,
    };
    if (showProblems(form, problems)) return;
    const body = {
      estimate_hours: Number(v.estimate_hours), attachments: Number(v.attachments), is_urgent: Number(v.is_urgent),
      customer_past_breaches: Number(v.customer_past_breaches), queue_size: Number(v.queue_size), channel: v.channel,
    };
    output.replaceChildren();
    try {
      const result = await submitting(button, () => api("/tickets/score", { ...V1, method: "POST", body }));
      output.replaceChildren(h("div", { class: `assistant-answer risk ${result.flag ? "flagged" : "clear"}`, role: "status" },
        h("p", { class: "score-value" }, `${Math.round(result.score * 100)}%`),
        h("p", {}, result.flag ? "Likely to miss its response deadline: give it to a senior agent now."
          : "Not flagged: the usual queue is fine."),
        metaRows([["Model", result.model], ["Flag at", `${Math.round(result.threshold * 100)}% or more`]])));
    } catch (error) {
      showFormError(form, error);
    }
  });
  return h("section", { class: "card" }, h("h2", {}, "SLA breach risk"),
    h("p", { class: "muted" }, "The deployed model (Modules 18 and 19) scores how likely a ticket is to miss its "
      + "response deadline. It was trained on the course's 600 example tickets, not on this desk's tickets."),
    form, output);
}

export function assistantView(ctx) {
  ctx.view.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, "Assistant")),
    h("div", { class: "grid grid-2" }, askCard(), riskCard()));
}
