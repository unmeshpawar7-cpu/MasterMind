// Sign in and registration.
import { api, displayName, session } from "../api.js";
import { navigate } from "../router.js";
import { clearErrors, field, formValues, h, showFormError, showProblems, submitting, toast } from "../ui.js";

const USERNAME = /^[a-z0-9][a-z0-9_.-]{2,29}$/;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

// Mirrors the server: letters in any language, with spaces, apostrophes, hyphens and full stops.
const NAME = /^\p{L}[\p{L}\p{M} .'\u2019-]*$/u;

export function tidyName(name) {
  return name.split(/\s+/).filter(Boolean).join(" ");
}

export function nameProblem(name) {
  if (!name) return "Enter a name.";
  if (name.length < 2) return "Use at least 2 characters.";
  if (name.length > 100) return "Use at most 100 characters.";
  if (!/^\p{L}/u.test(name)) return "Start with a letter.";
  if (!NAME.test(name)) return "Use letters, spaces, apostrophes ('), hyphens (-) or full stops (.) only.";
  return null;
}

export function passwordProblem(password) {
  if (password.length < 8) return "Use at least 8 characters.";
  if (password.length > 128) return "Use at most 128 characters.";
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) return "Use at least one letter and one digit.";
  return null;
}

export function loginView({ view, query }) {
  const button = h("button", { class: "primary", type: "submit" }, "Sign in");
  const form = h("form", { class: "form", novalidate: true },
    field("Username", h("input", { name: "username", autocomplete: "username", required: true, autofocus: true })),
    field("Password", h("input", { name: "password", type: "password", autocomplete: "current-password", required: true })),
    button);
  const reason = query.get("reason");
  view.append(h("div", { class: "auth-wrap" },
    h("div", { class: "auth-art", "aria-hidden": "true" }, h("img", { src: "ticket.svg", alt: "" })),
    h("div", { class: "card" },
      h("h1", {}, "Sign in"),
      h("p", { class: "muted" }, "Track and resolve support tickets."),
      reason ? h("div", { class: "notice warning" }, reason) : null,
      form,
      h("p", { class: "small muted" }, "No account yet? ", h("a", { href: "#/register" }, "Create one")))));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    const problems = { username: values.username ? null : "Enter your username.",
      password: values.password ? null : "Enter your password." };
    if (showProblems(form, problems)) return;
    try {
      const result = await submitting(button, () => api("/auth/login", { method: "POST", body: values }));
      session.save(result.access_token, result.user);
      toast(`Welcome, ${displayName(result.user)}`);
      const next = query.get("next");
      navigate(next && next.startsWith("#/") ? next : "#/dashboard");
    } catch (error) {
      if (error.status === 429 && error.retryAfter) {
        error.message = `${error.message} (about ${Math.ceil(Number(error.retryAfter) / 60)} min).`;
      }
      showFormError(form, error);
    }
  });
}

export function registerView({ view }) {
  const button = h("button", { class: "primary", type: "submit" }, "Create account");
  const form = h("form", { class: "form", novalidate: true },
    field("Full name", h("input", { name: "full_name", autocomplete: "name", maxlength: "100", required: true })),
    field("Username", h("input", { name: "username", autocomplete: "username", maxlength: "30", required: true }),
      { hint: "3–30 characters: lowercase letters, digits, '.', '_' or '-'" }),
    field("Email", h("input", { name: "email", type: "email", autocomplete: "email", maxlength: "254", required: true })),
    field("Password", h("input", { name: "password", type: "password", autocomplete: "new-password", required: true }),
      { hint: "At least 8 characters, with a letter and a digit" }),
    field("Confirm password", h("input", { name: "confirm", type: "password", autocomplete: "new-password", required: true })),
    button);
  view.append(h("div", { class: "auth-wrap" },
    h("div", { class: "auth-art", "aria-hidden": "true" }, h("img", { src: "ticket.svg", alt: "" })),
    h("div", { class: "card" },
      h("h1", {}, "Create an account"),
      h("p", { class: "muted" }, "Raise tickets and follow their progress."),
      form,
      h("p", { class: "small muted" }, "Already registered? ", h("a", { href: "#/login" }, "Sign in")))));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const values = formValues(form);
    values.username = values.username.toLowerCase();
    values.full_name = tidyName(values.full_name);
    const problems = {
      full_name: nameProblem(values.full_name),
      username: USERNAME.test(values.username) ? null : "Use 3–30 lowercase letters, digits, '.', '_' or '-'.",
      email: EMAIL.test(values.email) ? null : "Enter a valid email address.",
      password: passwordProblem(values.password),
      confirm: values.confirm === values.password ? null : "The passwords do not match.",
    };
    if (showProblems(form, problems)) return;
    const { confirm, ...body } = values;
    try {
      const result = await submitting(button, () => api("/auth/register", { method: "POST", body }));
      session.save(result.access_token, result.user);
      toast(`Welcome, ${displayName(result.user)}. Your account is ready`);
      navigate("#/dashboard");
    } catch (error) {
      showFormError(form, error);
    }
  });
}
