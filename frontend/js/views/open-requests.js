// Donor side of the request workflow: compatible open requests nearby + respond.
import { api, auth } from "../api.js";
import { $, DHAKA, badge, bloodChip, directionsUrl, disposeMap, empty, esc, fmtDate, km, loading, makeMap, setBusy, timeAgo, toast } from "../ui.js";

export default async function openRequestsView(view) {
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);
  const me = auth.user;
  let map = null;

  async function render() {
    const data = await api("/requests/open", { params: { radius_km: 50 } });
    disposeMap(map);
    el.innerHTML = `
      <div class="mb-4"><h1>Open requests you can help</h1>
        <p class="text-sm text-slate-500">Requests your blood group (${esc(me.blood_group)}) is compatible with, most urgent and nearest first.</p></div>
      ${data.eligible ? "" : `<div class="card mb-4 border-amber-200 bg-amber-50 text-sm text-amber-900">
        ${data.next_eligible_date ? `You're in the 90-day cooldown until <strong>${fmtDate(data.next_eligible_date)}</strong>.` : "Your donor profile is awaiting admin approval."}
        You can browse requests but can't respond yet.</div>`}
      <div class="grid gap-4 lg:grid-cols-5">
        <div class="flex flex-col gap-3 lg:col-span-3" id="list">
          ${data.requests.length ? data.requests.map((r) => `
            <article class="card p-4 ${r.urgency_level === "critical" ? "border-red-300" : ""}">
              <div class="flex flex-wrap items-start gap-3">
                ${bloodChip(r.blood_group)}
                <div class="min-w-0 flex-1">
                  <div class="flex flex-wrap items-center gap-2"><span class="font-semibold">${esc(r.hospital_name)}</span>${badge(r.urgency_level)}${r.exact_match ? badge("eligible", "exact match") : ""}</div>
                  <div class="text-xs text-slate-500">${r.quantity} unit(s) · ${km(r.distance_km)} · ${timeAgo(r.created_at)} · ${badge(r.status)}</div>
                  ${r.notes ? `<p class="mt-1 text-sm text-slate-600">${esc(r.notes)}</p>` : ""}
                </div>
              </div>
              <div class="mt-3 flex flex-wrap gap-2">
                <button class="btn-primary btn-sm" data-respond="${r.id}" ${data.eligible ? "" : "disabled"}>I can donate</button>
                ${r.latitude != null ? `<button class="btn-ghost btn-sm" data-show="${r.id}">Show on map</button>
                  <a class="btn-secondary btn-sm" target="_blank" rel="noopener" href="${directionsUrl(r.latitude, r.longitude, me.latitude, me.longitude)}">Directions ↗</a>` : ""}
              </div>
            </article>`).join("") : `<div class="card">${empty("No open requests match your blood group right now. We'll notify you when one comes in.", "🎉")}</div>`}
        </div>
        <div class="lg:col-span-2"><div id="req-map" class="map lg:sticky lg:top-20"></div></div>
      </div>`;

    map = makeMap($("#req-map", el), me.latitude != null ? [me.latitude, me.longitude] : DHAKA, 12);
    const markers = new Map();
    if (me.latitude != null) L.circleMarker([me.latitude, me.longitude], { radius: 7, color: "#0f172a", weight: 3, fillColor: "#fff", fillOpacity: 1 }).addTo(map).bindTooltip("You");
    data.requests.filter((r) => r.latitude != null).forEach((r) => {
      markers.set(r.id, L.circleMarker([r.latitude, r.longitude], { radius: 10, color: "#fff", weight: 2, fillColor: r.urgency_level === "critical" ? "#dc2626" : "#f97316", fillOpacity: 0.95 })
        .bindPopup(`<b>${esc(r.blood_group)}</b> · ${esc(r.hospital_name)}<br>${r.quantity} unit(s) · ${esc(r.urgency_level)}`).addTo(map));
    });

    el.querySelectorAll("[data-show]").forEach((b) => b.addEventListener("click", () => {
      const m = markers.get(Number(b.dataset.show));
      if (m) { map.flyTo(m.getLatLng(), 15, { duration: 0.5 }); m.openPopup(); }
    }));
    el.querySelectorAll("[data-respond]").forEach((b) => b.addEventListener("click", async () => {
      setBusy(b, true, "Sending…");
      try {
        await api(`/requests/${b.dataset.respond}/respond`, { method: "POST" });
        toast("Thank you! The requester has been notified with your contact number.", "success");
        b.textContent = "Responded ✓";
      } catch (err) { toast(err.message, "error"); setBusy(b, false); }
    }));
  }

  await render();
  return () => disposeMap(map);
}
