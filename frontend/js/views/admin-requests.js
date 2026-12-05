// Admin side of the request workflow (approve / reject / fulfil / cancel) + matcher + record donation.
import { api } from "../api.js";
import { $, BLOOD_GROUPS, badge, bloodChip, confirmDialog, empty, esc, loading, modal, timeAgo, toast } from "../ui.js";

// Mirrors app/services/workflow.py ALLOWED transitions.
const ACTIONS = {
  pending: [["approved", "Approve", "btn-success"], ["rejected", "Reject", "btn-secondary"]],
  approved: [["fulfilled", "Mark fulfilled", "btn-success"], ["cancelled", "Cancel", "btn-secondary"], ["rejected", "Reject", "btn-secondary"]],
  rejected: [["approved", "Re-approve", "btn-secondary"]],
  fulfilled: [], cancelled: [],
};

export default async function adminRequestsView(view) {
  const el = document.createElement("div");
  view.replaceChildren(el);
  const state = { status: "pending", group: "" };

  el.innerHTML = `
    <div class="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div><h1>Manage blood requests</h1><p class="text-sm text-slate-500">Approving a low/medium request alerts the top-matched donors automatically.</p></div>
      <a class="btn-primary" href="#/requests">+ Create request</a>
    </div>
    <div class="mb-4 flex flex-wrap items-center gap-2" id="filters">
      ${["pending", "approved", "fulfilled", "rejected", "cancelled", ""].map((s) => `<button class="chip ${s === state.status ? "on" : ""}" data-status="${s}">${s || "all"}</button>`).join("")}
      <select class="input ml-auto w-auto py-1" id="group" aria-label="Blood group"><option value="">All groups</option>${BLOOD_GROUPS.map((g) => `<option>${g}</option>`).join("")}</select>
    </div>
    <div id="rows">${loading()}</div>`;

  async function load() {
    const rows = await api("/admin/blood-requests", { params: { status: state.status, blood_group: state.group, limit: 100 } });
    $("#rows", el).innerHTML = rows.length ? `<div class="table-wrap"><table class="table">
      <thead><tr><th>#</th><th>Group</th><th>Units</th><th>Urgency</th><th>Hospital</th><th>Requester</th><th>Created</th><th>Status</th><th>Alerts</th><th class="text-right">Actions</th></tr></thead>
      <tbody>${rows.map((r) => `<tr>
        <td class="font-semibold">${r.id}</td><td>${bloodChip(r.blood_group, "h-6 text-xs")}</td><td>${r.quantity}</td><td>${badge(r.urgency_level)}</td>
        <td class="max-w-[14rem] truncate" title="${esc(r.hospital_name)}">${esc(r.hospital_name)}</td>
        <td><div class="text-sm">${esc(r.requester.name)}</div><div class="text-xs text-slate-500">${esc(r.requester.phone || r.requester.email)}</div></td>
        <td class="text-xs text-slate-500">${timeAgo(r.created_at)}</td><td>${badge(r.status)}</td>
        <td class="text-xs">${r.alerts_dispatched_at ? "✅ " + timeAgo(r.alerts_dispatched_at) : "—"}</td>
        <td><div class="flex justify-end gap-1.5">
          ${["pending", "approved"].includes(r.status) ? `<a class="btn-secondary btn-sm" href="#/matcher/${r.id}">Match</a>` : ""}
          ${r.status === "approved" ? `<button class="btn-secondary btn-sm" data-donate="${r.id}" data-group="${r.blood_group}">Record donation</button>` : ""}
          ${(ACTIONS[r.status] || []).map(([to, label, cls]) => `<button class="${cls} btn-sm" data-id="${r.id}" data-to="${to}">${label}</button>`).join("")}
        </div></td></tr>`).join("")}</tbody></table></div>` : `<div class="card">${empty("No requests in this view.", "📭")}</div>`;
  }

  el.addEventListener("click", async (e) => {
    const chip = e.target.closest("[data-status]");
    if (chip) {
      state.status = chip.dataset.status;
      el.querySelectorAll("[data-status]").forEach((c) => c.classList.toggle("on", c === chip));
      return load();
    }
    const act = e.target.closest("[data-to]");
    if (act) {
      const { id, to } = act.dataset;
      if (["rejected", "cancelled"].includes(to) &&
          !(await confirmDialog(`${to === "rejected" ? "Reject" : "Cancel"} request #${id}?`, "The requester will be notified.", { label: to === "rejected" ? "Reject" : "Cancel request", danger: true }))) return;
      act.disabled = true;
      try {
        await api(`/admin/blood-requests/${id}/status`, { method: "PUT", body: { status: to } });
        toast(`Request #${id} → ${to}${to === "approved" ? " · matched donors are being alerted" : ""}`, "success");
        load();
      } catch (err) { toast(err.message, "error"); act.disabled = false; }
      return;
    }
    const don = e.target.closest("[data-donate]");
    if (don) {
      const id = don.dataset.donate;
      const res = await api(`/matcher/requests/${id}`, { params: { limit: 30 } });
      if (!res.matches.length) return toast("No eligible compatible donors found for this request.", "error");
      const out = await modal(`Record donation for request #${id}`, `
        <div><label class="label" for="d-donor">Donor who donated</label><select class="input" id="d-donor" name="donor_id">
          ${res.matches.map((m) => `<option value="${m.donor_id}">${esc(m.name)} · ${esc(m.blood_group)} · ${m.distance_km ?? "?"} km</option>`).join("")}</select></div>
        <div><label class="label" for="d-units">Units</label><input class="input" id="d-units" name="units" type="number" min="0.5" max="2" step="0.5" value="1"></div>
        <p class="text-xs text-slate-500">This starts the donor's 90-day cooldown and sends them a thank-you SMS.</p>`, {
        submitLabel: "Record donation",
        onSubmit: (d) => api("/admin/donations", { method: "POST", body: { donor_id: Number(d.donor_id), units: d.units || 1, blood_request_id: Number(id) } }),
      });
      if (out) toast(`Donation recorded. Donor eligible again from ${out.next_eligible_date}.`, "success");
    }
  });
  $("#group", el).addEventListener("change", (e) => { state.group = e.target.value; load(); });
  await load();
}
