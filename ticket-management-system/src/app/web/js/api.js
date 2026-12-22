// The API client and the browser session. Requests go to /api/v2 (or another base, such as /api/v1) with the bearer token.
// The token lives in sessionStorage: it disappears when the tab closes.

const BASE = "/api/v2";
const TOKEN_KEY = "tms.token";
const USER_KEY = "tms.user";
export const ROLES = { user: 1, viewer: 2, clerk: 3, admin: 4 };

export class ApiError extends Error {
  constructor(status, code, message, details = [], retryAfter = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details || [];
    this.retryAfter = retryAfter;
  }
}

export const session = {
  get token() { return sessionStorage.getItem(TOKEN_KEY); },
  get user() {
    const raw = sessionStorage.getItem(USER_KEY);
    try { return raw ? JSON.parse(raw) : null; } catch { return null; }
  },
  save(token, user) {
    if (token) sessionStorage.setItem(TOKEN_KEY, token);
    sessionStorage.setItem(USER_KEY, JSON.stringify(user));
    window.dispatchEvent(new CustomEvent("session-changed"));
  },
  clear() {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
    window.dispatchEvent(new CustomEvent("session-changed"));
  },
  hasRole(role) {
    const user = this.user;
    return Boolean(user) && (ROLES[user.role] || 0) >= ROLES[role];
  },
};

function buildUrl(path, query, base = BASE) {
  const url = new URL(base + path, window.location.origin);
  for (const [key, value] of Object.entries(query || {})) {
    if (value !== undefined && value !== null && value !== "" && value !== false) url.searchParams.set(key, value);
  }
  return url;
}

export async function api(path, { method = "GET", body, query, base = BASE } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const sentToken = session.token;
  if (sentToken) headers.Authorization = `Bearer ${sentToken}`;
  let response;
  try {
    response = await fetch(buildUrl(path, query, base), {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection and try again.");
  }
  if (response.status === 204) return null;
  let data = null;
  try { data = await response.json(); } catch { data = null; }
  if (response.ok) return data;

  const error = (data && data.error) || {};
  const apiError = new ApiError(response.status, error.code || "error", error.message || `Request failed (${response.status})`,
    error.details, response.headers.get("Retry-After"));
  // Only the session that sent the request can expire: an old request answered after a new sign-in leaves it alone.
  if (response.status === 401 && sentToken && session.token === sentToken && !path.startsWith("/auth/login")) {
    session.clear();
    window.dispatchEvent(new CustomEvent("session-expired", { detail: apiError.message }));
  }
  throw apiError;
}

// The name to greet someone by.
export function displayName(user) {
  return (user && (user.full_name || user.username)) || "";
}

// Names and roles can change after sign-in (in Profile, or by an admin), so read them again from the server.
// Calls made while one is under way share it.
let refreshing = null;
export function refreshUser() {
  refreshing ??= (async () => {
    const token = session.token;
    return rememberUser(await api("/auth/me"), token);
  })().finally(() => { refreshing = null; });
  return refreshing;
}

// Keep the signed-in user as the server described them (by /auth/me, or the dashboard's "me"), if it changed.
export function rememberUser(me, token = session.token) {
  const known = session.user;
  const changed = !known || ["user_id", "username", "full_name", "email", "role"].some((key) => me[key] !== undefined && known[key] !== me[key]);
  if (token && session.token === token && changed) session.save(null, { ...known, ...me });
  return me;
}
