// Thin fetch wrapper: JWT header, JSON, readable errors, auto-logout on 401.
const TOKEN_KEY = "lifelink.token";
const USER_KEY = "lifelink.user";

function store(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch { /* storage unavailable: session lives in memory only */ }
}
function load(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

let memToken = load(TOKEN_KEY);
let memUser = (() => { try { return JSON.parse(load(USER_KEY) || "null"); } catch { return null; } })();

export const auth = {
  get token() { return memToken; },
  get user() { return memUser; },
  get role() { return memUser?.role; },
  set(token, user) {
    memToken = token; memUser = user;
    store(TOKEN_KEY, token); store(USER_KEY, JSON.stringify(user));
  },
  updateUser(user) { memUser = user; store(USER_KEY, JSON.stringify(user)); },
  clear() { memToken = null; memUser = null; store(TOKEN_KEY, null); store(USER_KEY, null); },
};

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

function errorMessage(data, status) {
  const d = data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d.map((e) => {
      const field = (e.loc || []).filter((p) => p !== "body").join(".");
      return (field ? field + ": " : "") + (e.msg || "").replace(/^Value error, /, "");
    }).join("; ");
  }
  return `Request failed (${status})`;
}

function buildUrl(path, params) {
  const url = new URL(path, window.location.origin);
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, v);
  });
  return url.pathname + url.search;
}

export async function api(path, { method = "GET", body, params, raw = false } = {}) {
  // After logout, late timers/listeners must not fire unauthenticated calls (they'd 401).
  if (!auth.token && !path.startsWith("/auth/")) throw new ApiError("Not logged in", 401);
  const headers = {};
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(buildUrl(path, params), { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch {
    throw new ApiError("Network error - is the server running?", 0);
  }
  if (res.status === 401 && auth.token && !path.startsWith("/auth/login")) {
    auth.clear();
    window.dispatchEvent(new CustomEvent("auth:expired"));
    throw new ApiError("Your session has expired. Please log in again.", 401);
  }
  if (!res.ok) {
    let data = null;
    try { data = await res.json(); } catch { /* non-JSON error */ }
    throw new ApiError(errorMessage(data, res.status), res.status);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}

/** Download an authenticated file (CSV export). */
export async function download(path, filename, params) {
  const res = await api(path, { params, raw: true });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
