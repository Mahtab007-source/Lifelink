// Feature 4: Emergency blood request submission & status workflow (recipient side).
import { api } from "../api.js";
import { statusSteps } from "../components.js";
import { $, badge, bloodChip, confirmDialog, empty, esc, fmtDate, formData, groupOptions, loading, setBusy, timeAgo, toast } from "../ui.js";

export default async function requestsView(view, { navigate }) {
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);
  const hospitals = await api("/facilities", { params: { facility_type: "hospital" } });

  el.innerHTML = `
    <div class="grid gap-4 lg:grid-cols-5">
      <form class="card flex flex-col gap-4 lg:col-span-2" id="req-form" novalidate>
        <div><h2>New blood request</h2><p class="text-sm text-slate-500">High &amp; critical requests alert matching donors instantly by SMS.</p></div>
        <div class="grid grid-cols-2 gap-3">
          <div><label class="label" for="blood_group">Blood group needed</label><select class="input" id="blood_group" name="blood_group" required><option value="">Select…</option>${groupOptions()}</select></div>
          <div><label class="label" for="quantity">Units (bags)</label><input class="input" id="quantity" name="quantity" type="number" min="1" max="20" step="1" value="1" required></div>
        </div>
        <fieldset><legend class="label">Urgency</legend>
          <div class="grid grid-cols-4 gap-2 text-center text-xs font-semibold">
            ${[["low", "Low"], ["medium", "Medium"], ["high", "High"], ["critical", "Critical"]].map(([v, l], i) => `
              <label class="cursor-pointer rounded-lg border-2 border-slate-200 px-2 py-2 has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                <input type="radio" class="sr-only" name="urgency_level" value="${v}" ${i === 2 ? "checked" : ""}>${l}</label>`).join("")}
          </div>
        </fieldset>
        <div><label class="label" for="facility_id">Hospital</label>
          <select class="input" id="facility_id" name="facility_id"><option value="">Other (type below)…</option>
            ${hospitals.map((h) => `<option value="${h.id}">${esc(h.name)}</option>`).join("")}</select></div>
        <div id="custom-hospital"><label class="label" for="hospital_name">Hospital name</label><input class="input" id="hospital_name" name="hospital_name" placeholder="Hospital / clinic name"></div>
        <div><label class="label" for="notes">Patient notes (optional)</label><textarea class="input" id="notes" name="notes" rows="2" maxlength="500" placeholder="e.g. Thalassemia patient, surgery at 10am"></textarea></div>
        <p class="hidden rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" id="req-error" role="alert"></p>
        <button class="btn-primary" type="submit">Submit request</button>
      </form>
      <section class="lg:col-span-3"><h2 class="mb-3">My requests</h2><div id="mine" class="flex flex-col gap-3">${loading()}</div></section>
    </div>`;

  const form = $("#req-form", el);
  form.facility_id.addEventListener("change", () => $("#custom-hospital", el).classList.toggle("hidden", !!form.facility_id.value));

  async function loadMine() {
    const mine = await api("/requests/mine");
    $("#mine", el).innerHTML = mine.length ? mine.map((r) => `
      <article class="card p-4">
        <div class="flex flex-wrap items-start gap-3">
          ${bloodChip(r.blood_group)}
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2"><span class="font-semibold">${esc(r.hospital_name)}</span>${badge(r.urgency_level)}</div>
            <div class="text-xs text-slate-500">#${r.id} · ${r.quantity} unit(s) · requested ${timeAgo(r.created_at)}
              ${r.alerts_dispatched_at ? ` · donors alerted ${timeAgo(r.alerts_dispatched_at)}` : " · alerts pending admin approval"}
              ${r.fulfilled_at ? ` · fulfilled ${fmtDate(r.fulfilled_at, true)}` : ""}</div>
            <div class="mt-2">${statusSteps(r.status)}</div>
          </div>
          <div class="flex gap-2">
            ${["pending", "approved"].includes(r.status) ? `<a class="btn-secondary btn-sm" href="#/matcher/${r.id}">Matched donors</a>
              <button class="btn-ghost btn-sm text-red-600" data-cancel="${r.id}">Cancel</button>` : ""}
          </div>
        </div>
      </article>`).join("") : `<div class="card">${empty("You haven't requested blood yet.", "🩸")}</div>`;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const d = formData(form);
    const errEl = $("#req-error", el);
    errEl.classList.add("hidden");
    if (!d.blood_group) { errEl.textContent = "Choose the blood group needed."; errEl.classList.remove("hidden"); return; }
    if (!d.facility_id && !d.hospital_name) { errEl.textContent = "Choose a hospital or type its name."; errEl.classList.remove("hidden"); return; }
    const btn = form.querySelector("button[type=submit]");
    setBusy(btn, true, "Submitting…");
    try {
      const br = await api("/requests/", { method: "POST", body: {
        blood_group: d.blood_group, quantity: d.quantity || 1, urgency_level: d.urgency_level,
        facility_id: d.facility_id ? Number(d.facility_id) : null, hospital_name: d.facility_id ? "" : d.hospital_name,
        notes: d.notes || null,
      } });
      toast(["high", "critical"].includes(br.urgency_level)
        ? `Request #${br.id} submitted - nearby compatible donors are being alerted now.`
        : `Request #${br.id} submitted - donors will be alerted once an admin approves it.`, "success");
      form.reset();
      $("#custom-hospital", el).classList.remove("hidden");
      await loadMine();
    } catch (err) { errEl.textContent = err.message; errEl.classList.remove("hidden"); }
    setBusy(btn, false);
  });

  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-cancel]");
    if (!b) return;
    if (!(await confirmDialog("Cancel request?", `Request #${b.dataset.cancel} will be cancelled and donors will stop seeing it.`, { label: "Cancel request", danger: true }))) return;
    try { await api(`/requests/${b.dataset.cancel}/cancel`, { method: "POST" }); toast("Request cancelled."); loadMine(); }
    catch (err) { toast(err.message, "error"); }
  });

  await loadMine();
  const onNew = () => loadMine().catch(() => {});
  window.addEventListener("notifications:new", onNew);
  return () => window.removeEventListener("notifications:new", onNew);
}
