// The signed-in user's profile: details and password.
import { api, session } from "../api.js";
import {
  ROLE_LABELS, clearErrors, errorState, field, formValues, formatDateTime, h, loading, showFormError, showProblems,
  submitting, toast,
} from "../ui.js";
import { nameProblem, passwordProblem, tidyName } from "./auth.js";

export async function profileView(ctx) {
  const { view } = ctx;
  view.append(loading());
  let me;
  try {
    me = await api("/auth/me");
  } catch (error) {
    if (ctx.isCurrent()) view.replaceChildren(errorState(error));
    return;
  }
  if (!ctx.isCurrent()) return;

  const saveDetails = h("button", { class: "primary", type: "submit" }, "Save details");
  const details = h("form", { class: "form", novalidate: true },
    field("Full name", h("input", { name: "full_name", value: me.full_name, maxlength: "100", autocomplete: "name" })),
    field("Email", h("input", { name: "email", type: "email", value: me.email || "", maxlength: "254", autocomplete: "email" })),
    h("div", { class: "actions" }, saveDetails));

  const savePassword = h("button", { class: "primary", type: "submit" }, "Change password");
  const password = h("form", { class: "form", novalidate: true },
    field("Current password", h("input", { name: "current_password", type: "password", autocomplete: "current-password" })),
    field("New password", h("input", { name: "new_password", type: "password", autocomplete: "new-password" }),
      { hint: "At least 8 characters, with a letter and a digit. Other sessions will be signed out." }),
    field("Confirm new password", h("input", { name: "confirm", type: "password", autocomplete: "new-password" })),
    h("div", { class: "actions" }, savePassword));

  view.replaceChildren(
    h("div", { class: "page-head" }, h("h1", {}, "Your profile")),
    h("div", { class: "grid grid-2" },
      h("section", { class: "card" }, h("h2", {}, "Details"),
        h("dl", { class: "meta" },
          h("dt", {}, "Username"), h("dd", {}, me.username),
          h("dt", {}, "Role"), h("dd", {}, ROLE_LABELS[me.role] || me.role),
          h("dt", {}, "Member since"), h("dd", {}, formatDateTime(me.created_at))),
        h("hr", { class: "muted" }), details),
      h("section", { class: "card" }, h("h2", {}, "Password"), password)));

  details.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(details);
    const values = formValues(details);
    values.full_name = tidyName(values.full_name);
    if (showProblems(details, { full_name: nameProblem(values.full_name) })) return;
    const body = {};
    if (values.full_name !== me.full_name) body.full_name = values.full_name;
    if (values.email && values.email !== (me.email || "")) body.email = values.email;
    if (!Object.keys(body).length) { toast("Nothing changed"); return; }
    try {
      me = await submitting(saveDetails, () => api("/auth/me", { method: "PATCH", body }));
      session.save(null, me);
      toast("Profile saved");
    } catch (error) {
      showFormError(details, error);
    }
  });

  password.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(password);
    const values = formValues(password);
    const problems = {
      current_password: values.current_password ? null : "Enter your current password.",
      new_password: passwordProblem(values.new_password),
      confirm: values.confirm === values.new_password ? null : "The passwords do not match.",
    };
    if (showProblems(password, problems)) return;
    try {
      const result = await submitting(savePassword, () => api("/auth/me/password", {
        method: "POST", body: { current_password: values.current_password, new_password: values.new_password },
      }));
      session.save(result.access_token, result.user);
      password.reset();
      toast("Password changed");
    } catch (error) {
      showFormError(password, error);
    }
  });
}
