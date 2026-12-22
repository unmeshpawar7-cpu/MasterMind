// Pipeline monitoring (admins): run a source, the run history, data quality, rejected rows and error summaries.
import { api } from "../api.js";
import { navigate } from "../router.js";
import {
  badge, clear, emptyState, errorState, field, h, loading, meterList, pager, select, showFormError, statTile, submitting,
  timeEl, toast,
} from "../ui.js";

const RUN_LABELS = {
  running: "Running", succeeded: "Succeeded", failed: "Failed", blocked: "Blocked by quality gate", skipped: "Skipped",
};
const KIND_LABELS = { duplicate: "Duplicate", contract: "Contract", business_rule: "Business rule" };
const RULE_LABELS = {
  exact_repeat: "Exact repeat", older_version: "Older version", closed_in_app: "Closed in the app",
  estimate_too_large: "Estimate too large",
};
const ruleLabel = (rule) => RULE_LABELS[rule] || rule.replace(/^contract:(.*)$/, "Contract: $1");
const runBadge = (status) => badge("run", status, RUN_LABELS);
const percent = (share) => (share === null || share === undefined ? "—" : `${Math.round(share * 1000) / 10}%`);
const runLink = (run) => h("a", { href: `#/admin/pipeline/${run.run_id}` }, `#${run.run_id}`);
const PAGE_SIZE = 15;

function table(headings, rows) {
  return h("div", { class: "table-wrap" }, h("table", { class: "responsive" },
    h("thead", {}, h("tr", {}, headings.map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", {}, rows)));
}

function runForm(sources, onDone) {
  const options = sources.map((s) => [s.path, `${s.path} (${s.kind}${s.loaded_by_run ? `, loaded by run ${s.loaded_by_run}` : ""})`]);
  const button = h("button", { type: "submit", class: "primary" }, "Run pipeline");
  const form = h("form", { class: "form", novalidate: true },
    field("Source", select("source", options, options[0]?.[0] ?? "", { required: true }),
      { hint: "Files in data/inbox, data/landing (API extracts), data/raw and data/api" }),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "strict" }), "Strict quality gate (25 rows, fresh within 24 h)"),
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "force" }), "Process again even if already loaded"),
    h("div", { class: "actions" }, button));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const body = { source: form.elements.source.value, strict: form.elements.strict.checked, force: form.elements.force.checked };
    submitting(button, async () => {
      try {
        const run = await api("/pipeline/runs", { method: "POST", body });
        toast(`Run ${run.run_id}: ${RUN_LABELS[run.status].toLowerCase()}`, run.status === "succeeded" || run.status === "skipped" ? "success" : "error");
        onDone(run);
      } catch (error) {
        showFormError(form, error);
      }
    });
  });
  return sources.length ? form : emptyState("No source files found.");
}

export async function pipelineView(ctx) {
  const { view } = ctx;
  view.append(loading());
  let summary;
  let sources;
  try {
    [summary, sources] = await Promise.all([api("/pipeline/summary"), api("/pipeline/sources")]);
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error, () => { view.replaceChildren(); pipelineView(ctx); }));
    return;
  }
  if (!ctx.isCurrent()) return;
  const runs = Object.values(summary.runs).reduce((a, b) => a + b, 0);
  const t = summary.totals;
  const reasons = summary.rejections_by_rule.map((r) => ({ key: r.rule, label: ruleLabel(r.rule), value: r.n }));

  const history = h("div", {});
  const state = { status: "", offset: 0 };
  const filter = select("status", [["", "Every status"], ...Object.entries(RUN_LABELS)], "", { "aria-label": "Run status" });
  filter.addEventListener("change", () => { state.status = filter.value; state.offset = 0; loadRuns(); });

  async function loadRuns() {
    clear(history, loading());
    try {
      const page = await api("/pipeline/runs", { query: { status: state.status, limit: PAGE_SIZE, offset: state.offset } });
      if (!ctx.isCurrent()) return;
      if (!page.items.length) { clear(history, emptyState("No runs yet. Run a source above.")); return; }
      clear(history,
        table(["Run", "Source", "Status", "Started", "Read", "Inserted", "Updated", "Unchanged", "Duplicates", "Rejected"],
          page.items.map((run) => h("tr", {},
            h("td", { class: "title-cell" }, runLink(run)),
            h("td", { "data-label": "Source" }, h("span", { class: "record" }, run.source_name)),
            h("td", { "data-label": "Status" }, runBadge(run.status)),
            h("td", { "data-label": "Started" }, timeEl(run.started_at)),
            ...["records_read", "inserted", "updated", "unchanged", "duplicates", "rejected"].map((key) =>
              h("td", { "data-label": key.replace("records_", "").replace(/^./, (c) => c.toUpperCase()) }, String(run[key])))))),
        pager(page, (offset) => { state.offset = offset; loadRuns(); }));
    } catch (error) {
      if (ctx.isCurrent()) clear(history, errorState(error, loadRuns));
    }
  }

  view.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", {}, "Data pipeline"),
        h("p", { class: "muted" }, "Ticket feeds checked against the data contract and loaded into the tickets you work on."))),
    ...(summary.stale_runs.length ? [h("div", { class: "notice warning", role: "alert" },
      `Still "running" after ${summary.stale_after_minutes} minutes, so probably stopped: `,
      summary.stale_runs.map((id, i) => [i ? ", " : "", h("a", { href: `#/admin/pipeline/${id}` }, `run #${id}`)]),
      ". Open the run and resume it.")] : []),
    h("section", { class: "tiles", "aria-label": "Pipeline totals" },
      statTile("Runs", runs),
      statTile("Succeeded", summary.runs.succeeded),
      statTile("Blocked or failed", summary.runs.blocked + summary.runs.failed),
      statTile("Rows read", t.records_read),
      statTile("Tickets inserted", t.inserted),
      statTile("Tickets updated", t.updated),
      statTile("Duplicates set aside", t.duplicates),
      statTile("Rows rejected", t.rejected)),
    h("div", { class: "grid grid-2" },
      h("section", { class: "card" }, h("h2", {}, "Run a source"), runForm(sources, (run) => { if (ctx.isCurrent()) navigate(`#/admin/pipeline/${run.run_id}`); })),
      h("section", { class: "card" }, h("h2", {}, "Rows set aside, by rule"),
        reasons.length ? h("div", { class: "wide-names" }, meterList(reasons, { unit: "rows" })) : emptyState("Nothing set aside yet."))),
    h("section", { class: "card" },
      h("div", { class: "page-head" }, h("h2", {}, "Run history"), filter),
      history));
  await loadRuns();
}

function qualityCard(run) {
  const m = run.metrics;
  if (!m) return h("section", { class: "card" }, h("h2", {}, "Data quality"), emptyState("Not measured: the run stopped before validation."));
  const completeness = Object.entries(m.completeness).map(([column, share]) =>
    h("li", {}, h("span", { class: "muted" }, column), " ", percent(share)));
  const rec = m.reconciliation;
  return h("section", { class: "card" }, h("h2", {}, "Data quality"),
    h("div", { class: "tiles" },
      statTile("Validity", percent(m.validity)),
      statTile("Uniqueness", percent(m.uniqueness)),
      statTile("Freshness", m.freshness_hours === null ? "unknown" : `${m.freshness_hours} h`),
      statTile("Gate", m.thresholds === "strict" ? "Strict" : "Feed")),
    h("p", { class: "muted small" }, "Completeness by column"),
    h("ul", { class: "problems" }, completeness),
    m.gate_failures.length
      ? [h("p", {}, h("strong", {}, "Quality gate failures")), h("ul", { class: "problems" }, m.gate_failures.map((f) => h("li", {}, f)))]
      : h("p", {}, "Quality gate passed."),
    rec ? h("p", {}, `Reconciliation: ${rec.matched} of ${rec.checked} accepted rows match the database.`) : null,
    rec && rec.mismatches.length ? h("ul", { class: "problems" }, rec.mismatches.slice(0, 10).map((x) => h("li", {}, x))) : null);
}

export async function pipelineRunView(ctx) {
  const { view, params } = ctx;
  view.append(loading());
  let run;
  try {
    run = await api(`/pipeline/runs/${encodeURIComponent(params.id)}`);
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error, () => { view.replaceChildren(); pipelineRunView(ctx); }));
    return;
  }
  if (!ctx.isCurrent()) return;

  const actions = h("div", { class: "actions" }, h("a", { class: "button", href: "#/admin/pipeline" }, "All runs"));
  if (run.status === "failed" || run.status === "running") {
    const resume = h("button", { type: "button", class: "primary" }, "Resume from checkpoint");
    resume.addEventListener("click", () => submitting(resume, async () => {
      try {
        const again = await api(`/pipeline/runs/${run.run_id}/resume`, { method: "POST" });
        if (!ctx.isCurrent()) return;            // the user has moved on; do not redraw over another page
        toast(`Run ${again.run_id}: ${RUN_LABELS[again.status].toLowerCase()}`, again.status === "succeeded" ? "success" : "error");
        view.replaceChildren();
        pipelineRunView(ctx);
      } catch (error) {
        if (ctx.isCurrent()) toast(error.message, "error");
      }
    }));
    actions.append(resume);
  }

  const rejected = h("div", {});
  const state = { kind: "", offset: 0 };
  const kindFilter = select("kind", [["", "Every kind"], ...Object.entries(KIND_LABELS)], "", { "aria-label": "Rejection kind" });
  kindFilter.addEventListener("change", () => { state.kind = kindFilter.value; state.offset = 0; loadRejected(); });

  async function loadRejected() {
    clear(rejected, loading());
    try {
      const page = await api(`/pipeline/runs/${run.run_id}/rejections`, { query: { kind: state.kind, limit: PAGE_SIZE, offset: state.offset } });
      if (!ctx.isCurrent()) return;
      if (!page.items.length) { clear(rejected, emptyState("No rows were set aside.")); return; }
      clear(rejected,
        table(["Row", "Ticket", "Rule", "Reason", "Row as received"], page.items.map((r) => h("tr", {},
          h("td", { class: "title-cell" }, String(r.row_number)),
          h("td", { "data-label": "Ticket" }, r.ticket_id || "—"),
          h("td", { "data-label": "Rule" }, ruleLabel(r.rule)),
          h("td", { "data-label": "Reason" }, r.reason),
          h("td", { "data-label": "Row as received" }, h("span", { class: "record" },
            Object.entries(r.record).map(([k, v]) => `${k}=${v ?? ""}`).join(", ")))))),
        pager(page, (offset) => { state.offset = offset; loadRejected(); }));
    } catch (error) {
      if (ctx.isCurrent()) clear(rejected, errorState(error, loadRejected));
    }
  }

  view.replaceChildren(
    h("div", { class: "page-head" },
      h("div", {}, h("h1", {}, `Run #${run.run_id} `, runBadge(run.status)),
        h("p", { class: "muted" }, `${run.source_name} · ${run.source_kind} · started `, timeEl(run.started_at),
          run.triggered_by_username ? ` by ${run.triggered_by_username}` : " from the command line")),
      actions),
    run.error ? h("div", { class: "notice", role: "status" }, run.failed_stage ? `Failed in ${run.failed_stage}: ${run.error}` : run.error) : null,
    h("section", { class: "tiles", "aria-label": "Run counts" },
      ...[["Rows read", "records_read"], ["Duplicates", "duplicates"], ["Rejected", "rejected"], ["Accepted", "accepted"],
        ["Inserted", "inserted"], ["Updated", "updated"], ["Unchanged", "unchanged"], ["Not loaded (failed)", "failed"]]
        .map(([label, key]) => statTile(label, run[key]))),
    h("div", { class: "grid grid-2" },
      qualityCard(run),
      h("section", { class: "card" }, h("h2", {}, "Stages and log"),
        h("p", { class: "muted small" }, `Completed: ${run.completed_stages.join(" → ") || "none"} · load attempts: ${run.load_attempts}`),
        h("ul", { class: "log" }, run.log.map((entry) => h("li", {},
          h("span", { class: "muted" }, entry.at.slice(11, 19)), h("strong", {}, entry.stage), h("span", {}, entry.message)))))),
    h("section", { class: "card" },
      h("div", { class: "page-head" }, h("h2", {}, "Rows set aside"), kindFilter),
      rejected));
  await loadRejected();
}
