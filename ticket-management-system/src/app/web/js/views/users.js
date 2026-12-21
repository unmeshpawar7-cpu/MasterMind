// User management (admins): search, add, change role, deactivate, reset a password.
import { api, refreshUser, session } from "../api.js";
import { forgetLookups } from "../lookups.js";
import { replaceQuery } from "../router.js";
import {
  ROLE_LABELS, clear, clearErrors, emptyState, errorState, field, formValues, h, loading, pager, roleBadge, select,
  showFormError, showProblems, submitting, timeEl, toast,
} from "../ui.js";
import { nameProblem, passwordProblem, tidyName } from "./auth.js";

const PAGE_SIZE = 20;
const ROLE_OPTIONS = Object.entries(ROLE_LABELS);

function userDialog(user, onSaved) {
  const creating = !user;
  const save = h("button", { class: "primary", type: "submit" }, creating ? "Add user" : "Save");
  const close = h("button", { type: "button" }, "Cancel");
  const isSelf = user && user.user_id === session.user.user_id;
  const form = h("form", { class: "form", novalidate: true },
    h("h2", {}, creating ? "Add a user" : `Edit ${user.username}`),
    creating ? field("Username", h("input", { name: "username", maxlength: "30", required: true }),
      { hint: "3–30 lowercase letters, digits, '.', '_' or '-'" }) : null,
    field("Full name", h("input", { name: "full_name", maxlength: "100", value: user ? user.full_name : "" })),
    field("Email", h("input", { name: "email", type: "email", maxlength: "254", value: user && user.email ? user.email : "" })),
    field("Role", select("role", ROLE_OPTIONS, user ? user.role : "user", { disabled: isSelf }),
      { hint: isSelf ? "You cannot change your own role" : null }),
    creating ? null : h("label", { class: "check" },
      h("input", { type: "checkbox", name: "is_active", checked: user.is_active, disabled: isSelf }), "Account is active"),
    field(creating ? "Password" : "New password", h("input", { name: "password", type: "password", autocomplete: "new-password" }),
      { hint: creating ? "At least 8 characters, with a letter and a digit" : "Leave empty to keep the current password" }),
    h("div", { class: "actions" }, save, close));
  const dialog = h("dialog", {}, form);
  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => dialog.remove());

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    values.full_name = tidyName(values.full_name);
    const problems = { full_name: nameProblem(values.full_name) };
    if (creating) {
      problems.username = /^[a-z0-9][a-z0-9_.-]{2,29}$/.test(values.username) ? null : "Use 3–30 lowercase letters, digits, '.', '_' or '-'.";
      problems.password = passwordProblem(values.password || "");
    } else if (values.password) {
      problems.password = passwordProblem(values.password);
    }
    if (showProblems(form, problems)) return;
    const body = { full_name: values.full_name, email: values.email || null };
    if (creating) body.username = values.username;
    if ("role" in values) body.role = values.role;            // absent when disabled (your own account)
    if ("is_active" in values) body.is_active = values.is_active;
    if (values.password) body.password = values.password;
    if (creating) {
      if (body.email === null) delete body.email;
    } else {
      for (const name of ["full_name", "email", "role", "is_active"]) {
        if (name in body && body[name] === user[name]) delete body[name];
      }
      if (!Object.keys(body).length) { dialog.close(); return; }
    }
    try {
      await submitting(save, () => (creating
        ? api("/users", { method: "POST", body })
        : api(`/users/${user.user_id}`, { method: "PATCH", body })));
      toast(creating ? "User added" : "User updated");
      if (!creating && user.user_id === session.user?.user_id) refreshUser().catch(() => {});   // your own name or details
      forgetLookups();
      dialog.close();
      onSaved();
    } catch (error) {
      showFormError(form, error);
    }
  });
  document.body.append(dialog);
  dialog.showModal();
}

export async function usersView(ctx) {
  const { view, query } = ctx;
  const state = { q: query.get("q") || "", role: query.get("role") || "", is_active: query.get("is_active") || "", offset: 0 };
  const results = h("div", { class: "card" });
  const form = h("form", { class: "filters", role: "search" },
    h("div", { class: "field search" }, h("label", { for: "u-q" }, "Search"),
      h("input", { id: "u-q", name: "q", type: "search", value: state.q, placeholder: "Username, name or email" })),
    h("div", { class: "field" }, h("label", { for: "u-role" }, "Role"),
      select("role", [["", "Any role"], ...ROLE_OPTIONS], state.role, { id: "u-role" })),
    h("div", { class: "field" }, h("label", { for: "u-active" }, "Status"),
      select("is_active", [["", "Any status"], ["true", "Active"], ["false", "Deactivated"]], state.is_active, { id: "u-active" })));
  view.append(
    h("div", { class: "page-head" }, h("h1", {}, "Users"),
      h("button", { class: "primary", type: "button", on: { click: () => userDialog(null, load) } }, "Add user")),
    form, results);

  async function load() {
    if (!ctx.isCurrent()) return;
    clear(results, loading());
    const params = { q: form.elements.q.value.trim(), role: form.elements.role.value, is_active: form.elements.is_active.value };
    replaceQuery(params);
    try {
      const page = await api("/users", { query: { ...params, limit: PAGE_SIZE, offset: state.offset } });
      if (!ctx.isCurrent()) return;
      if (!page.items.length) { clear(results, emptyState("No users match.")); return; }
      clear(results,
        h("div", { class: "table-wrap" }, h("table", { class: "responsive" },
          h("thead", {}, h("tr", {}, ["User", "Email", "Role", "Status", "Joined", h("span", { class: "visually-hidden" }, "Actions")].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, page.items.map((user) => h("tr", {},
            h("td", { class: "title-cell" }, h("strong", {}, user.full_name), h("span", { class: "muted" }, user.username)),
            h("td", { "data-label": "Email" }, user.email || "—"),
            h("td", { "data-label": "Role" }, roleBadge(user.role)),
            h("td", { "data-label": "Status" }, user.is_active ? "Active" : h("span", { class: "badge inactive-badge" }, "Deactivated")),
            h("td", { "data-label": "Joined" }, timeEl(user.created_at)),
            h("td", {}, h("button", { type: "button", on: { click: () => userDialog(user, load) } }, "Edit"))))))),
        pager(page, (offset) => { state.offset = offset; load(); }));
    } catch (error) {
      if (ctx.isCurrent()) clear(results, errorState(error, load));
    }
  }

  let typing;
  form.addEventListener("input", (event) => {
    state.offset = 0;
    clearTimeout(typing);
    typing = setTimeout(load, event.target.name === "q" ? 300 : 0);
  });
  form.addEventListener("submit", (event) => { event.preventDefault(); load(); });
  await load();
}
