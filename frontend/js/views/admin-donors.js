// Admin: donor approvals, donor roster with eligibility, record donations to blood bank stock.
import { api } from "../api.js";
import { $, badge, bloodChip, empty, esc, fmtDate, loading, modal, toast } from "../ui.js";

const COOLDOWN_MS = 90 * 86400000;

export default async function adminDonorsView(view) {
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);
  let banks = [];

  async function render() {
    const [pending, all, recent, facilities] = await Promise.all([
      api("/admin/donors/pending"),
      api("/admin/donors/all", { params: { is_approved: true, limit: 100 } }),
      api("/admin/donations", { params: { limit: 10 } }),
      banks.length ? banks : api("/facilities", { params: { facility_type: "blood_bank" } }),
    ]);
    banks = facilities;
    const now = Date.now();
    el.innerHTML = `
      <div class="mb-4"><h1>Donors & donations</h1></div>
      <section class="card mb-4"><h2 class="mb-3">Pending approvals (${pending.length})</h2>
        ${pending.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>Donor</th><th>Group</th><th>Phone</th><th>Location</th><th>Registered</th><th class="text-right">Actions</th></tr></thead><tbody>
          ${pending.map((d) => `<tr><td><div class="font-semibold">${esc(d.user.name)}</div><div class="text-xs text-slate-500">${esc(d.user.email)}</div></td>
            <td>${bloodChip(d.user.blood_group, "h-6 text-xs")}</td><td>${esc(d.user.phone || "—")}</td><td>${esc(d.user.location || "—")}</td><td class="text-xs">${fmtDate(d.created_at)}</td>
            <td><div class="flex justify-end gap-1.5"><button class="btn-success btn-sm" data-approve="${d.id}">Approve</button><button class="btn-secondary btn-sm" data-reject="${d.id}">Reject</button></div></td></tr>`).join("")}
        </tbody></table></div>` : empty("No donors waiting for approval.", "✅")}
      </section>
      <div class="grid gap-4 xl:grid-cols-3">
        <section class="card xl:col-span-2"><h2 class="mb-3">Approved donors</h2>
          <div class="table-wrap max-h-[560px] overflow-y-auto"><table class="table"><thead><tr><th>Donor</th><th>Group</th><th>Status</th><th>Donations</th><th>Last donated</th><th>Eligible</th><th></th></tr></thead><tbody>
          ${all.map((d) => {
            const last = d.last_donation_date ? new Date(d.last_donation_date).getTime() : null;
            const eligible = !last || now - last >= COOLDOWN_MS;
            const nextDate = last ? new Date(last + COOLDOWN_MS) : null;
            return `<tr><td><div class="font-semibold">${esc(d.user.name)}</div><div class="text-xs text-slate-500">${esc(d.user.location || "")}</div></td>
              <td>${bloodChip(d.user.blood_group, "h-6 text-xs")}</td><td>${badge(d.availability_status)}</td><td>${d.total_donations}</td>
              <td class="text-xs">${fmtDate(d.last_donation_date)}</td><td class="text-xs">${eligible ? badge("eligible", "now") : fmtDate(nextDate)}</td>
              <td class="text-right"><button class="btn-secondary btn-sm" data-donate="${d.id}" data-name="${esc(d.user.name)}" ${eligible ? "" : "disabled title='In 90-day cooldown'"}>Record donation</button></td></tr>`;
          }).join("")}</tbody></table></div>
        </section>
        <section class="card"><h2 class="mb-3">Recent donations</h2>
          ${recent.length ? `<ul class="divide-y divide-slate-100">${recent.map((r) => `<li class="flex items-center gap-3 py-2">${bloodChip(r.blood_group, "h-6 text-xs")}
            <div class="min-w-0 flex-1"><div class="truncate text-sm font-semibold">${esc(r.donor_name || "")}</div><div class="text-xs text-slate-500">${r.units} unit · ${r.blood_request_id ? "request #" + r.blood_request_id : "blood bank stock"}</div></div>
            <span class="text-xs text-slate-500">${fmtDate(r.donation_date)}</span></li>`).join("")}</ul>` : empty("No donations yet.")}
        </section>
      </div>`;
  }

  el.addEventListener("click", async (e) => {
    const t = e.target.closest("[data-approve],[data-reject],[data-donate]");
    if (!t) return;
    try {
      if (t.dataset.approve) {
        t.disabled = true;
        await api(`/admin/donors/${t.dataset.approve}/approve`, { method: "POST" });
        toast("Donor approved and notified by SMS.", "success");
      } else if (t.dataset.reject) {
        t.disabled = true;
        await api(`/admin/donors/${t.dataset.reject}/reject`, { method: "POST" });
        toast("Donor registration rejected.");
      } else {
        const out = await modal(`Record donation · ${t.dataset.name}`, `
          <div><label class="label" for="d-fac">Collected at (blood bank)</label><select class="input" id="d-fac" name="facility_id">
            ${banks.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("")}</select></div>
          <div><label class="label" for="d-units">Units</label><input class="input" id="d-units" name="units" type="number" min="0.5" max="2" step="0.5" value="1"></div>
          <p class="text-xs text-slate-500">Adds the unit to the blood bank's stock and starts the donor's 90-day cooldown.</p>`, {
          submitLabel: "Record donation",
          onSubmit: (d) => api("/admin/donations", { method: "POST", body: { donor_id: Number(t.dataset.donate), units: d.units || 1, facility_id: Number(d.facility_id) } }),
        });
        if (!out) return;
        toast(`Donation recorded. Next eligible: ${out.next_eligible_date}.`, "success");
      }
      await render();
    } catch (err) { toast(err.message, "error"); t.disabled = false; }
  });

  await render();
}
