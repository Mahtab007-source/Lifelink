import { api, auth } from "../api.js";
import { eligibilityRing } from "../components.js";
import { $, AREAS, areaOptions, badge, empty, esc, fmtDate, formData, getLocation, groupOptions, loading, setBusy, toast } from "../ui.js";

export default async function profileView(el) {
  el.innerHTML = loading();
  const isDonor = auth.role === "donor";
  const me = await api("/auth/me");
  auth.updateUser(me);
  const [elig, donations] = isDonor ? await Promise.all([api("/donors/me/eligibility"), api("/donors/me/donations")]) : [null, null];
  const areaName = AREAS.find(([n]) => (me.location || "").startsWith(n))?.[0];

  el.innerHTML = `
    <div class="grid gap-4 lg:grid-cols-5">
      <form class="card flex flex-col gap-4 lg:col-span-2" id="profile-form" novalidate>
        <h2>Profile</h2>
        <div><label class="label" for="name">Name</label><input class="input" id="name" name="name" value="${esc(me.name)}" required></div>
        <div><label class="label">Email</label><input class="input bg-slate-50" value="${esc(me.email)}" disabled></div>
        <div><label class="label" for="phone">Mobile (for SMS alerts)</label><input class="input" id="phone" name="phone" type="tel" value="${esc(me.phone || "")}" placeholder="01XXXXXXXXX"></div>
        <div><label class="label" for="blood_group">Blood group</label><select class="input" id="blood_group" name="blood_group">${isDonor ? "" : '<option value="">Unknown</option>'}${groupOptions(me.blood_group)}</select></div>
        <div>
          <label class="label" for="area">Location</label>
          <div class="flex gap-2"><select class="input" id="area">${areaOptions(areaName)}</select><button type="button" class="btn-secondary shrink-0" id="gps-btn">📍 GPS</button></div>
          <p class="mt-1 text-xs text-slate-500" id="loc-text">${me.latitude != null ? `${esc(me.location || "Saved")} · ${me.latitude.toFixed(4)}, ${me.longitude.toFixed(4)}` : "No location saved - you won't receive nearby alerts."}</p>
        </div>
        <button class="btn-primary" type="submit">Save profile</button>
      </form>

      <div class="flex flex-col gap-4 lg:col-span-3">
        ${isDonor ? `
        <section class="card"><h2 class="mb-4">90-day eligibility tracker</h2>${eligibilityRing(elig)}</section>
        <section class="card">
          <h2 class="mb-1">Availability</h2>
          <p class="mb-3 text-sm text-slate-500">Only available donors appear on the live map and receive emergency alerts.</p>
          <div class="flex flex-wrap items-center gap-3">
            <span>Current: ${badge(elig.availability_status)}</span>
            ${elig.availability_status === "available"
              ? `<button class="btn-secondary" data-avail="unavailable">Pause - mark unavailable</button>`
              : `<button class="btn-success" data-avail="available" ${elig.eligible ? "" : "disabled"}>Mark available</button>
                 ${elig.eligible ? "" : `<span class="text-xs text-slate-500">Locked until ${fmtDate(elig.next_eligible_date)} (cooldown)</span>`}`}
          </div>
        </section>
        <section class="card"><h2 class="mb-3">Donation history</h2>
          ${donations.length ? `<div class="table-wrap"><table class="table"><thead><tr><th>Date</th><th>Units</th><th>For request</th></tr></thead><tbody>
            ${donations.map((d) => `<tr><td>${fmtDate(d.donation_date)}</td><td>${d.units}</td><td>${d.blood_request_id ? "#" + d.blood_request_id : "Blood bank stock"}</td></tr>`).join("")}
          </tbody></table></div>` : empty("No donations recorded yet.", "🩸")}
        </section>` : `
        <section class="card"><h2 class="mb-2">Account</h2>
          <dl class="grid grid-cols-2 gap-3 text-sm">
            <div><dt class="text-xs text-slate-500">Role</dt><dd class="font-semibold capitalize">${esc(me.role)}</dd></div>
            <div><dt class="text-xs text-slate-500">Member since</dt><dd class="font-semibold">${fmtDate(me.created_at)}</dd></div>
          </dl>
        </section>`}
      </div>
    </div>`;

  const form = $("#profile-form", el);
  let coords = me.latitude != null ? [me.latitude, me.longitude] : null;
  let locName = me.location;
  $("#area", el).addEventListener("change", (e) => {
    if (!e.target.value) return;
    coords = e.target.value.split(",").map(Number);
    locName = `${e.target.selectedOptions[0].dataset.name}, Dhaka`;
    $("#loc-text", el).textContent = `${locName} · ${coords[0].toFixed(4)}, ${coords[1].toFixed(4)} (unsaved)`;
  });
  $("#gps-btn", el).addEventListener("click", async (e) => {
    setBusy(e.currentTarget, true, "…");
    const pos = await getLocation();
    setBusy(e.currentTarget, false);
    if (!pos) return toast("Location unavailable - choose your area from the list.", "error");
    coords = pos;
    locName = "Current location";
    $("#loc-text", el).textContent = `GPS · ${pos[0].toFixed(4)}, ${pos[1].toFixed(4)} (unsaved)`;
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const d = formData(form);
    const btn = form.querySelector("button[type=submit]");
    setBusy(btn, true, "Saving…");
    try {
      const updated = await api("/auth/me", { method: "PUT", body: {
        name: d.name, phone: d.phone || null, blood_group: d.blood_group || null, location: locName || null,
        latitude: coords ? coords[0] : null, longitude: coords ? coords[1] : null,
      } });
      auth.updateUser(updated);
      document.getElementById("user-name").textContent = updated.name;
      toast("Profile saved.", "success");
      $("#loc-text", el).textContent = updated.latitude != null ? `${updated.location || "Saved"} · ${updated.latitude.toFixed(4)}, ${updated.longitude.toFixed(4)}` : "No location saved.";
    } catch (err) { toast(err.message, "error"); }
    setBusy(btn, false);
  });
  el.querySelectorAll("[data-avail]").forEach((b) => b.addEventListener("click", async () => {
    setBusy(b, true, "Updating…");
    try {
      await api("/donors/me/availability", { method: "PUT", body: { availability_status: b.dataset.avail } });
      toast("Availability updated.", "success");
      profileView(el);
    } catch (err) { toast(err.message, "error"); setBusy(b, false); }
  }));
}
