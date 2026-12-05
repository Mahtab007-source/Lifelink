// Feature 9: AI Tool #1 - Smart donor-recipient matcher.
import { api, auth } from "../api.js";
import { statusSteps } from "../components.js";
import { $, DHAKA, badge, bloodChip, disposeMap, empty, esc, fmtDate, km, loading, makeMap, setBusy, toast } from "../ui.js";

const FACTOR_LABELS = { compatibility: "Compatibility", distance: "Distance", reliability: "Track record", readiness: "Readiness" };

export default async function matcherView(view, { params }) {
  const el = document.createElement("div");
  el.innerHTML = loading("Ranking donors…");
  view.replaceChildren(el);
  const isAdmin = auth.role === "admin";
  const [req, res] = await Promise.all([
    api(`/requests/${params.id}`),
    api(`/matcher/requests/${params.id}`, { params: { limit: 25 } }),
  ]);
  const matches = res.matches;

  el.innerHTML = `
    <div class="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div><a href="${isAdmin ? "#/admin/requests" : "#/requests"}" class="text-sm font-semibold text-brand-700 hover:underline">← Back</a>
        <h1 class="mt-1">Smart matcher · Request #${req.id}</h1>
        <p class="text-sm text-slate-500">Donors ranked by blood compatibility, distance, urgency, track record and readiness. Only donors past their 90-day cooldown are considered.</p></div>
      ${isAdmin && matches.length ? `<button class="btn-primary" id="alert-btn" disabled>Alert selected donors (SMS + in-app)</button>` : ""}
    </div>
    <div class="grid gap-4 lg:grid-cols-3">
      <section class="card">
        <div class="flex items-center gap-3">${bloodChip(req.blood_group)}<div><div class="font-semibold">${esc(req.hospital_name)}</div>
          <div class="text-xs text-slate-500">${req.quantity} unit(s) · ${badge(req.urgency_level)}</div></div></div>
        <div class="mt-3">${statusSteps(req.status)}</div>
        <dl class="mt-4 grid grid-cols-2 gap-2 text-sm">
          <div><dt class="text-xs text-slate-500">Compatible groups</dt><dd class="font-semibold">${res.compatible_groups.join(", ")}</dd></div>
          <div><dt class="text-xs text-slate-500">Search radius</dt><dd class="font-semibold">${res.radius_km} km</dd></div>
          <div><dt class="text-xs text-slate-500">Candidates</dt><dd class="font-semibold">${res.total_candidates}</dd></div>
          <div><dt class="text-xs text-slate-500">Excluded</dt><dd class="text-xs">${res.excluded.cooldown} cooldown · ${res.excluded.out_of_range} out of range</dd></div>
        </dl>
        <h3 class="mb-2 mt-4 text-sm font-semibold">Weights for “${esc(res.urgency_level)}” urgency</h3>
        ${Object.entries(res.weights).map(([k, w]) => `
          <div class="mb-1.5 flex items-center gap-2 text-xs"><span class="w-24 text-slate-600">${FACTOR_LABELS[k]}</span>
          <div class="h-2 flex-1 rounded-full bg-slate-100"><div class="h-2 rounded-full bg-brand-500" style="width:${w * 100}%"></div></div><span class="w-8 text-right font-semibold">${Math.round(w * 100)}%</span></div>`).join("")}
        <p class="mt-3 text-xs text-slate-500">Critical requests weigh distance most and use a tighter radius; O- donors are ranked slightly lower for non-O- patients to preserve universal-donor supply.</p>
      </section>
      <div class="lg:col-span-2"><div id="match-map" class="map"></div></div>
    </div>
    <section class="mt-4">
      <h2 class="mb-3">${matches.length} ranked donor(s)</h2>
      ${matches.length ? `<div class="flex flex-col gap-3">${matches.map((m, i) => `
        <article class="card flex flex-wrap items-start gap-4 p-4">
          <div class="flex items-center gap-3">
            ${isAdmin ? `<input type="checkbox" class="h-4 w-4 accent-brand-600" data-pick="${m.donor_id}" ${i < 5 ? "checked" : ""} aria-label="Select ${esc(m.name)}">` : ""}
            <div class="text-2xl font-extrabold text-slate-300">#${i + 1}</div>${bloodChip(m.blood_group)}
          </div>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2"><span class="font-semibold">${esc(m.name)}</span>
              <span class="text-xs text-slate-500">${km(m.distance_km)} · ${esc(m.location || "")}</span>
              ${m.phone ? `<span class="text-xs font-semibold">☎ ${esc(m.phone)}</span>` : ""}</div>
            <ul class="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-slate-600">${m.reasons.map((r) => `<li>• ${esc(r)}</li>`).join("")}</ul>
            <div class="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">${Object.entries(m.factors).map(([k, v]) => `
              <div class="text-[11px]"><div class="flex justify-between text-slate-500"><span>${FACTOR_LABELS[k]}</span><span>${Math.round(v * 100)}</span></div>
              <div class="h-1.5 rounded-full bg-slate-100"><div class="h-1.5 rounded-full bg-sky-500" style="width:${v * 100}%"></div></div></div>`).join("")}</div>
          </div>
          <div class="text-right"><div class="text-3xl font-extrabold text-brand-600">${m.score}</div><div class="text-xs text-slate-500">match score</div>
            <div class="mt-1 text-[11px] text-slate-400">last donated ${fmtDate(m.last_donation_date)}</div></div>
        </article>`).join("")}</div>`
      : `<div class="card">${empty("No eligible compatible donors in range right now. Try again later or contact nearby blood banks.", "🔎")}</div>`}
    </section>`;

  const map = makeMap($("#match-map", el), req.latitude != null ? [req.latitude, req.longitude] : DHAKA, 12);
  const pts = [];
  if (req.latitude != null) {
    L.marker([req.latitude, req.longitude], { icon: L.divIcon({ className: "", iconSize: [26, 26], iconAnchor: [13, 13], html: '<div style="font-size:24px;line-height:26px">🏥</div>' }) })
      .bindPopup(esc(req.hospital_name)).addTo(map);
    L.circle([req.latitude, req.longitude], { radius: res.radius_km * 1000, color: "#e11d48", weight: 1, fillOpacity: 0.03 }).addTo(map);
    pts.push([req.latitude, req.longitude]);
  }
  matches.forEach((m, i) => {
    if (m.latitude == null) return;
    L.circleMarker([m.latitude, m.longitude], { radius: i < 5 ? 10 : 7, color: "#fff", weight: 2, fillColor: i < 5 ? "#e11d48" : "#64748b", fillOpacity: 0.95 })
      .bindTooltip(`#${i + 1} ${esc(m.name)} (${m.score})`).addTo(map);
    pts.push([m.latitude, m.longitude]);
  });
  if (pts.length > 1) map.fitBounds(pts, { padding: [30, 30], maxZoom: 14, animate: false });

  const alertBtn = $("#alert-btn", el);
  const picked = () => [...el.querySelectorAll("[data-pick]:checked")].map((c) => Number(c.dataset.pick));
  const sync = () => { if (alertBtn) { const n = picked().length; alertBtn.disabled = !n; alertBtn.textContent = `Alert ${n} selected donor(s)`; } };
  el.querySelectorAll("[data-pick]").forEach((c) => c.addEventListener("change", sync));
  sync();
  alertBtn?.addEventListener("click", async () => {
    setBusy(alertBtn, true, "Sending alerts…");
    try {
      const r = await api(`/matcher/requests/${req.id}/notify`, { method: "POST", body: { donor_ids: picked(), sms: true } });
      toast(`${r.alerted} donor(s) alerted by SMS and in-app notification.`, "success");
    } catch (err) { toast(err.message, "error"); }
    setBusy(alertBtn, false);
    sync();
  });
  return () => disposeMap(map);
}
