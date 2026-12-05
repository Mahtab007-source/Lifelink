// Feature 12: Automated audit logs & CSV report export.
import { api, download } from "../api.js";
import { $, badge, esc, fmtDate, formData, loading, setBusy, toast } from "../ui.js";

const PAGE = 25;
const REPORTS = [
  ["donors", "Donors", "Roster with eligibility & next donation date"],
  ["requests", "Blood requests", "All requests with status & fulfilment time"],
  ["inventory", "Inventory", "Units per blood group per facility"],
  ["donations", "Donations", "Every recorded donation"],
];

export default async function auditView(view) {
  const el = document.createElement("div");
  view.replaceChildren(el);
  let filters = {};
  let offset = 0;

  el.innerHTML = `
    <div class="mb-4"><h1>Audit logs & reports</h1><p class="text-sm text-slate-500">Every create/update/delete and every export is logged automatically with user, IP and outcome.</p></div>
    <section class="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      ${REPORTS.map(([k, t, d]) => `<div class="card flex flex-col gap-2 p-4"><div class="font-semibold">${t}</div><div class="flex-1 text-xs text-slate-500">${d}</div>
        <button class="btn-secondary btn-sm self-start" data-report="${k}">⬇ Download CSV</button></div>`).join("")}
    </section>
    <form class="card mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-6" id="audit-filters">
      <div class="lg:col-span-2"><label class="label" for="action">Action contains</label><input class="input" id="action" name="action" placeholder="e.g. approve, login, stock"></div>
      <div><label class="label" for="method">Method</label><select class="input" id="method" name="method"><option value="">Any</option><option>POST</option><option>PUT</option><option>DELETE</option><option>GET</option></select></div>
      <div><label class="label" for="date_from">From</label><input class="input" id="date_from" name="date_from" type="date"></div>
      <div><label class="label" for="date_to">To</label><input class="input" id="date_to" name="date_to" type="date"></div>
      <div class="flex items-end gap-2"><button class="btn-primary flex-1" type="submit">Filter</button><button class="btn-secondary" type="button" id="export">Export</button></div>
    </form>
    <div id="logs">${loading()}</div>`;

  async function load() {
    const data = await api("/admin/audit-logs", { params: { ...filters, limit: PAGE, offset } });
    const pages = Math.max(1, Math.ceil(data.total / PAGE));
    const page = Math.floor(offset / PAGE) + 1;
    $("#logs", el).innerHTML = `
      <div class="table-wrap"><table class="table"><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Endpoint</th><th>Result</th><th>IP</th><th>Details</th></tr></thead>
      <tbody>${data.items.map((a) => `<tr>
        <td class="text-xs">${fmtDate(a.created_at, true)}</td>
        <td class="text-xs">${esc(a.user_email || (a.user_id ? "#" + a.user_id : "anonymous"))}</td>
        <td class="font-medium capitalize">${esc(a.action)}</td>
        <td class="font-mono text-xs"><span class="mr-1 font-bold">${esc(a.method)}</span>${esc(a.path)}</td>
        <td>${badge(a.status_code < 400 ? "sent" : a.status_code < 500 ? "demo_fallback" : "failed", String(a.status_code))}</td>
        <td class="text-xs text-slate-500">${esc(a.ip_address || "")}</td>
        <td class="max-w-[16rem] truncate font-mono text-xs text-slate-500" title="${esc(a.details ? JSON.stringify(a.details) : "")}">${esc(a.details ? JSON.stringify(a.details) : "")}</td></tr>`).join("")
        || `<tr><td colspan="7" class="py-8 text-center text-slate-500">No log entries match.</td></tr>`}</tbody></table></div>
      <div class="mt-3 flex items-center justify-between text-sm"><span class="text-slate-500">${data.total} entries · page ${page} of ${pages}</span>
        <div class="flex gap-2"><button class="btn-secondary btn-sm" data-page="-1" ${offset === 0 ? "disabled" : ""}>← Newer</button>
          <button class="btn-secondary btn-sm" data-page="1" ${page >= pages ? "disabled" : ""}>Older →</button></div></div>`;
  }

  const form = $("#audit-filters", el);
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const d = formData(form);
    filters = { action: d.action, method: d.method, date_from: d.date_from ? `${d.date_from}T00:00:00` : "", date_to: d.date_to ? `${d.date_to}T00:00:00` : "" };
    offset = 0;
    load().catch((err) => toast(err.message, "error"));
  });
  $("#export", el).addEventListener("click", async (e) => {
    setBusy(e.currentTarget, true, "…");
    try { await download("/admin/audit-logs/export", "audit_logs.csv", filters); toast("Audit log exported.", "success"); }
    catch (err) { toast(err.message, "error"); }
    setBusy(e.currentTarget, false);
  });
  el.addEventListener("click", async (e) => {
    const p = e.target.closest("[data-page]");
    if (p) { offset = Math.max(0, offset + Number(p.dataset.page) * PAGE); return load(); }
    const r = e.target.closest("[data-report]");
    if (r) {
      setBusy(r, true, "Preparing…");
      try { await download(`/admin/reports/${r.dataset.report}.csv`, `${r.dataset.report}.csv`); toast("Report downloaded.", "success"); load(); }
      catch (err) { toast(err.message, "error"); }
      setBusy(r, false);
    }
  });
  await load();
}
