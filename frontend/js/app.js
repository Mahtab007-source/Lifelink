// LifeLink SPA: hash router, role-based nav, live notification bell.
import { api, auth } from "./api.js";
import { $, $$, esc, timeAgo, toast } from "./ui.js";

import loginView from "./views/login.js";
import registerView from "./views/register.js";
import dashboardView from "./views/dashboard.js";
import profileView from "./views/profile.js";
import mapView from "./views/map.js";
import facilitiesView from "./views/facilities.js";
import inventoryView from "./views/inventory.js";
import requestsView from "./views/requests.js";
import openRequestsView from "./views/open-requests.js";
import matcherView from "./views/matcher.js";
import screenerView from "./views/screener.js";
import notificationsView from "./views/notifications.js";
import adminRequestsView from "./views/admin-requests.js";
import adminDonorsView from "./views/admin-donors.js";
import adminUsersView from "./views/admin-users.js";
import analyticsView from "./views/analytics.js";
import auditView from "./views/audit.js";
import smsView from "./views/sms.js";

const ALL = ["admin", "donor", "recipient"];
const ICON = {
  home: "M3 11l9-8 9 8M5 10v10h14V10",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-7 9a7 7 0 0 1 14 0",
  map: "M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zm0 0v14m6-12v14",
  pin: "M12 21s-7-6.2-7-11a7 7 0 1 1 14 0c0 4.8-7 11-7 11zm0-8a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  box: "M21 8 12 3 3 8m18 0v8l-9 5m9-13-9 5m0 8-9-5V8m9 13v-8M3 8l9 5",
  drop: "M12 2s7 7.6 7 12.5A7 7 0 0 1 5 14.5C5 9.6 12 2 12 2z",
  alert: "M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  spark: "M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1M5.6 18.4l2.1-2.1m8.6-8.6 2.1-2.1",
  bell: "M15 17h5l-1.4-1.4A2 2 0 0 1 18 14.2V11a6 6 0 1 0-12 0v3.2a2 2 0 0 1-.6 1.4L4 17h5m6 0a3 3 0 1 1-6 0",
  list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01",
  users: "M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m18 0v-2a4 4 0 0 0-3-3.9M14 4.1a4 4 0 0 1 0 7.8M10 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
  chart: "M3 3v18h18M7 15l4-4 3 3 5-6",
  file: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6zm0 0v6h6M8 13h8M8 17h5",
  sms: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10z",
  heart: "M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z",
};

// path, title, view, roles, nav section, icon
const ROUTES = [
  ["/login", "Log in", loginView, null],
  ["/register", "Create account", registerView, null],
  ["/dashboard", "Dashboard", dashboardView, ALL, "Overview", "home"],
  ["/open-requests", "Open requests", openRequestsView, ["donor"], "Overview", "alert"],
  ["/requests", "My blood requests", requestsView, ["recipient", "admin"], "Overview", "drop"],
  ["/profile", "My profile", profileView, ALL, "Overview", "user"],
  ["/notifications", "Notifications", notificationsView, ALL, "Overview", "bell"],
  ["/map", "Live donor map", mapView, ALL, "Geo & alerts", "map"],
  ["/facilities", "Hospitals & blood banks", facilitiesView, ALL, "Geo & alerts", "pin"],
  ["/inventory", "Blood inventory", inventoryView, ALL, "Geo & alerts", "box"],
  ["/screener", "Eligibility screener", screenerView, ALL, "AI tools", "heart"],
  ["/matcher/:id", "Smart matcher", matcherView, ["admin", "recipient"]],
  ["/admin/requests", "Manage requests", adminRequestsView, ["admin"], "Administration", "list"],
  ["/admin/donors", "Donors & donations", adminDonorsView, ["admin"], "Administration", "drop"],
  ["/admin/users", "Users", adminUsersView, ["admin"], "Administration", "users"],
  ["/analytics", "Analytics", analyticsView, ["admin"], "Administration", "chart"],
  ["/audit", "Audit logs & reports", auditView, ["admin"], "Administration", "file"],
  ["/sms", "SMS console", smsView, ["admin"], "Administration", "sms"],
];

let cleanup = null;
let renderToken = 0;

function match(path) {
  for (const r of ROUTES) {
    const keys = [];
    const re = new RegExp("^" + r[0].replace(/:(\w+)/g, (_, k) => { keys.push(k); return "([^/]+)"; }) + "$");
    const m = path.match(re);
    if (m) return { route: r, params: Object.fromEntries(keys.map((k, i) => [k, decodeURIComponent(m[i + 1])])) };
  }
  return null;
}

export function navigate(path) {
  if (location.hash === "#" + path) render();
  else location.hash = path;
}

function renderNav(path) {
  const sections = {};
  ROUTES.filter((r) => r[3] && r[4] && r[3].includes(auth.role)).forEach((r) => {
    (sections[r[4]] = sections[r[4]] || []).push(r);
  });
  $("#nav").innerHTML = Object.entries(sections).map(([name, items]) => `
    <div class="mt-3 px-3 text-[11px] font-bold uppercase tracking-wider text-slate-400 first:mt-0">${esc(name)}</div>
    ${items.map(([p, title, , , , icon]) => `
      <a href="#${p}" class="nav-link ${path === p ? "active" : ""}">
        <svg class="h-5 w-5 shrink-0" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24"><path d="${ICON[icon]}"/></svg>
        ${esc(title)}
      </a>`).join("")}`).join("");
}

async function render() {
  const token = ++renderToken;
  const path = (location.hash.replace(/^#/, "") || "/dashboard").split("?")[0];
  const found = match(path);
  if (typeof cleanup === "function") { try { cleanup(); } catch { /* ignore */ } }
  cleanup = null;
  closeDrawer();
  $("#bell-panel").classList.add("hidden");

  if (!found) return navigate(auth.token ? "/dashboard" : "/login");
  const [, title, view, roles] = found.route;
  const isPublic = roles === null;

  if (!isPublic && !auth.token) return navigate("/login");
  if (isPublic && auth.token) return navigate("/dashboard");
  if (!isPublic && !roles.includes(auth.role)) {
    toast("You don't have access to that page.", "error");
    return navigate("/dashboard");
  }

  document.title = `${title} · LifeLink`;
  $("#auth-layout").classList.toggle("hidden", !isPublic);
  $("#app-layout").classList.toggle("hidden", isPublic);
  // Each visit gets its own root, so a slow view that resolves late draws into a detached node.
  const el = document.createElement("div");
  (isPublic ? $("#auth-view") : $("#view")).replaceChildren(el);
  if (!isPublic) {
    renderNav(path);
    $("#page-title").textContent = title;
    $("#user-name").textContent = auth.user?.name || "";
    $("#user-role").textContent = auth.role || "";
    startPolling();
  } else {
    stopPolling();
  }
  try {
    const result = await view(el, { params: found.params, navigate, refreshBell: pollNotifications });
    if (token === renderToken) cleanup = result;
    else if (typeof result === "function") result();
  } catch (err) {
    if (err.status === 401 || token !== renderToken) return;
    el.innerHTML = `<div class="card border-red-200 bg-red-50 text-sm text-red-800">${esc(err.message)}</div>`;
  }
  if (token === renderToken) window.scrollTo(0, 0);
}

// ---------------------------------------------------------------- notifications bell
let pollTimer = null;
let lastSeenId = null;

function startPolling() {
  if (pollTimer) return;
  pollNotifications(true);
  pollTimer = setInterval(() => pollNotifications(false), 10000);
}
function stopPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
  lastSeenId = null;
}

async function pollNotifications(initial = false) {
  if (!auth.token || document.hidden && !initial) return;
  let data;
  try { data = await api("/notifications", { params: { limit: 8 } }); } catch { return; }
  const count = $("#bell-count");
  count.textContent = data.unread_count > 99 ? "99+" : data.unread_count;
  count.classList.toggle("hidden", data.unread_count === 0);
  const newest = data.items[0]?.id || 0;
  if (lastSeenId !== null && newest > lastSeenId) {
    data.items.filter((n) => n.id > lastSeenId && !n.is_read).slice(0, 3).reverse()
      .forEach((n) => toast(`${n.title}\n${n.message}`, n.kind === "request" || n.kind === "stock" ? "alert" : "info"));
    window.dispatchEvent(new CustomEvent("notifications:new"));
  }
  lastSeenId = Math.max(lastSeenId || 0, newest);
  renderBellPanel(data);
}

function renderBellPanel(data) {
  $("#bell-panel").innerHTML = `
    <div class="flex items-center justify-between border-b border-slate-100 px-4 py-3">
      <span class="text-sm font-semibold">Notifications</span>
      <button class="text-xs font-semibold text-brand-700 hover:underline" data-read-all>Mark all read</button>
    </div>
    <div class="max-h-96 overflow-y-auto">
      ${data.items.length ? data.items.map((n) => `
        <div class="border-b border-slate-50 px-4 py-3 ${n.is_read ? "" : "bg-brand-50/50"}">
          <div class="flex items-start justify-between gap-2">
            <div class="text-sm font-semibold">${esc(n.title || "Notification")}</div>
            <div class="shrink-0 text-xs text-slate-400">${timeAgo(n.created_at)}</div>
          </div>
          <div class="mt-0.5 text-xs text-slate-600">${esc(n.message)}</div>
        </div>`).join("") : `<div class="px-4 py-8 text-center text-sm text-slate-500">You're all caught up.</div>`}
    </div>
    <a href="#/notifications" class="block rounded-b-2xl px-4 py-3 text-center text-sm font-semibold text-brand-700 hover:bg-slate-50">View all</a>`;
}

// ---------------------------------------------------------------- chrome
function openDrawer() { $("#sidebar").classList.remove("-translate-x-full"); $("#backdrop").classList.remove("hidden"); }
function closeDrawer() { $("#sidebar").classList.add("-translate-x-full"); $("#backdrop").classList.add("hidden"); }

function bindChrome() {
  $("#menu-btn").addEventListener("click", openDrawer);
  $("#backdrop").addEventListener("click", closeDrawer);
  $("#logout-btn").addEventListener("click", () => { auth.clear(); stopPolling(); toast("Logged out."); navigate("/login"); });
  $("#bell-btn").addEventListener("click", (e) => { e.stopPropagation(); $("#bell-panel").classList.toggle("hidden"); });
  $("#bell-panel").addEventListener("click", async (e) => {
    e.stopPropagation();
    if (e.target.closest("[data-read-all]")) {
      try { await api("/notifications/read-all", { method: "POST" }); pollNotifications(true); window.dispatchEvent(new CustomEvent("notifications:new")); }
      catch (err) { toast(err.message, "error"); }
    }
  });
  document.addEventListener("click", () => $("#bell-panel").classList.add("hidden"));
  document.addEventListener("visibilitychange", () => { if (!document.hidden && auth.token) pollNotifications(false); });
  window.addEventListener("auth:expired", () => { stopPolling(); toast("Session expired - please log in again.", "error"); navigate("/login"); });
  window.addEventListener("hashchange", render);
}

bindChrome();
render();

export { pollNotifications, $$ };
