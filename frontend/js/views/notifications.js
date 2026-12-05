// Feature 8: Live in-app notification feed.
import { api } from "../api.js";
import { esc, empty, fmtDate, loading, timeAgo, toast } from "../ui.js";

const KIND = {
  request: ["🩸", "Blood request"], match: ["🤝", "Donor match"], status: ["📋", "Request status"], stock: ["📦", "Stock alert"],
  donation: ["💉", "Donation"], donor: ["🧑", "Donor"], system: ["🔔", "System"],
};

export default async function notificationsView(view, { refreshBell }) {
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);
  let filter = "all";

  async function render() {
    const data = await api("/notifications", { params: { limit: 100, unread_only: filter === "unread" } });
    el.innerHTML = `
      <div class="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div><h1>Notifications</h1><p class="text-sm text-slate-500">${data.unread_count} unread · updates live every few seconds.</p></div>
        <div class="flex gap-2">
          <button class="chip ${filter === "all" ? "on" : ""}" data-filter="all">All</button>
          <button class="chip ${filter === "unread" ? "on" : ""}" data-filter="unread">Unread</button>
          <button class="btn-secondary btn-sm" data-read-all ${data.unread_count ? "" : "disabled"}>Mark all read</button>
        </div>
      </div>
      <div class="card p-0">${data.items.length ? `<ul class="divide-y divide-slate-100">${data.items.map((n) => {
        const [icon, label] = KIND[n.kind] || KIND.system;
        return `<li class="flex gap-3 px-5 py-4 ${n.is_read ? "" : "bg-brand-50/40"}">
          <div class="text-2xl leading-none">${icon}</div>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2"><span class="font-semibold">${esc(n.title || label)}</span>
              ${n.is_read ? "" : '<span class="h-2 w-2 rounded-full bg-brand-600" aria-label="unread"></span>'}
              <span class="text-xs text-slate-400" title="${esc(fmtDate(n.created_at, true))}">${timeAgo(n.created_at)}</span></div>
            <p class="text-sm text-slate-600">${esc(n.message)}</p>
            ${n.meta?.request_id ? `<a class="text-xs font-semibold text-brand-700 hover:underline" href="#/${n.kind === "request" ? "open-requests" : "requests"}">Request #${n.meta.request_id}</a>` : ""}
          </div>
          ${n.is_read ? "" : `<button class="btn-ghost btn-sm self-start" data-read="${n.id}">Mark read</button>`}
        </li>`;
      }).join("")}</ul>` : empty(filter === "unread" ? "No unread notifications." : "No notifications yet.", "🔔")}</div>`;
  }

  el.addEventListener("click", async (e) => {
    const t = e.target.closest("[data-filter],[data-read],[data-read-all]");
    if (!t) return;
    try {
      if (t.dataset.filter) filter = t.dataset.filter;
      else if (t.dataset.read) await api(`/notifications/${t.dataset.read}/read`, { method: "POST" });
      else await api("/notifications/read-all", { method: "POST" });
      await render();
      refreshBell(true);
    } catch (err) { toast(err.message, "error"); }
  });

  await render();
  const onNew = () => render().catch(() => {});
  window.addEventListener("notifications:new", onNew);
  return () => window.removeEventListener("notifications:new", onNew);
}
