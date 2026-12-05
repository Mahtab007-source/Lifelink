// Feature 5: Interactive live donor map (Leaflet + OpenStreetMap, no API key).
import { api, auth } from "../api.js";
import { $, BLOOD_GROUPS, DHAKA, GROUP_COLORS, bloodChip, disposeMap, esc, fmtDate, getLocation, km, makeMap, setBusy, toast } from "../ui.js";

const REFRESH_MS = 20000;

export default async function mapView(el) {
  const state = {
    group: "", mode: "exact", radius: 5,
    center: auth.user?.latitude != null ? [auth.user.latitude, auth.user.longitude] : DHAKA,
    showHospitals: true, showBanks: true,
  };

  el.innerHTML = `
    <div class="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div><h1>Live donor map</h1>
        <p class="text-sm text-slate-500">Available donors past their 90-day cooldown. Click the map to move the search centre.</p></div>
      <div class="flex items-center gap-2 text-xs text-slate-500"><span class="relative flex h-2.5 w-2.5"><span class="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75"></span><span class="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500"></span></span><span id="updated">Live</span></div>
    </div>
    <div class="card mb-4 flex flex-col gap-3">
      <div class="flex flex-wrap items-center gap-2" id="group-chips">
        <span class="mr-1 text-xs font-semibold uppercase text-slate-500">Blood group</span>
        <button class="chip on" data-group="">All</button>
        ${BLOOD_GROUPS.map((g) => `<button class="chip" data-group="${g}">${g}</button>`).join("")}
      </div>
      <div class="flex flex-wrap items-center gap-4">
        <label class="flex items-center gap-2 text-sm"><span class="text-xs font-semibold uppercase text-slate-500">Match</span>
          <select class="input w-auto py-1" id="mode"><option value="exact">Exact group</option><option value="compatible">Can donate to this group</option></select></label>
        <label class="flex flex-1 items-center gap-3 text-sm"><span class="text-xs font-semibold uppercase text-slate-500">Radius</span>
          <input type="range" min="1" max="30" step="1" value="${state.radius}" id="radius" class="w-full max-w-xs accent-brand-600"><span id="radius-val" class="w-14 font-semibold">${state.radius} km</span></label>
        <label class="flex items-center gap-1.5 text-sm"><input type="checkbox" id="show-h" checked class="accent-brand-600"> Hospitals</label>
        <label class="flex items-center gap-1.5 text-sm"><input type="checkbox" id="show-b" checked class="accent-brand-600"> Blood banks</label>
        <button class="btn-secondary btn-sm" id="locate">📍 Use my location</button>
      </div>
    </div>
    <div class="grid gap-4 lg:grid-cols-3">
      <div class="lg:col-span-2"><div id="donor-map" class="map"></div></div>
      <aside class="card flex max-h-[520px] flex-col p-0">
        <div class="border-b border-slate-100 px-4 py-3"><span class="font-semibold" id="count">0</span> <span class="text-sm text-slate-500">donors in range</span></div>
        <ul id="donor-list" class="flex-1 divide-y divide-slate-100 overflow-y-auto"></ul>
      </aside>
    </div>`;

  const map = makeMap($("#donor-map", el), state.center, 13);
  const donorLayer = L.layerGroup().addTo(map);
  const facilityLayer = L.layerGroup().addTo(map);
  const centerMarker = L.circleMarker(state.center, { radius: 7, color: "#0f172a", weight: 3, fillColor: "#fff", fillOpacity: 1 }).addTo(map).bindTooltip("Search centre");
  const circle = L.circle(state.center, { radius: state.radius * 1000, color: "#e11d48", weight: 1.5, fillOpacity: 0.05 }).addTo(map);
  const markers = new Map();
  let facilities = [];

  function facilityIcon(type) {
    const emoji = type === "hospital" ? "🏥" : "🩸";
    return L.divIcon({ className: "", html: `<div style="font-size:20px;line-height:20px;filter:drop-shadow(0 1px 1px rgba(0,0,0,.3))">${emoji}</div>`, iconSize: [20, 20], iconAnchor: [10, 10] });
  }

  function drawFacilities() {
    facilityLayer.clearLayers();
    facilities.filter((f) => (f.facility_type === "hospital" ? state.showHospitals : state.showBanks)).forEach((f) => {
      L.marker([f.latitude, f.longitude], { icon: facilityIcon(f.facility_type) })
        .bindPopup(`<div class="text-sm"><div class="font-semibold">${esc(f.name)}</div><div class="text-xs text-slate-500">${esc(f.address || "")}</div>
          <div class="mt-1 text-xs">${f.total_units} units in stock${f.open_24h ? " · open 24h" : ""}</div></div>`)
        .addTo(facilityLayer);
    });
  }

  async function loadDonors() {
    const params = { lat: state.center[0], lon: state.center[1], radius_km: state.radius, limit: 300 };
    if (state.group) params[state.mode === "exact" ? "blood_group" : "compatible_with"] = state.group;
    let donors;
    try { donors = await api("/donors/search", { params }); } catch (err) { toast(err.message, "error"); return; }
    if (map.__disposed) return;
    donorLayer.clearLayers();
    markers.clear();
    donors.forEach((d) => {
      if (d.latitude == null) return;
      const m = L.circleMarker([d.latitude, d.longitude], {
        radius: 8, color: "#fff", weight: 2, fillColor: GROUP_COLORS[d.blood_group] || "#e11d48", fillOpacity: 0.95,
      }).bindPopup(`<div class="text-sm"><div class="font-semibold">${esc(d.name)} · ${esc(d.blood_group)}</div>
        <div class="text-xs text-slate-500">${esc(d.location || "")} · ${km(d.distance_km)}</div>
        <div class="mt-1 text-xs">${d.total_donations} donation(s) · last ${fmtDate(d.last_donation_date)}</div>
        ${d.phone ? `<div class="mt-1 text-xs font-semibold">${esc(d.phone)}</div>` : ""}</div>`).addTo(donorLayer);
      markers.set(d.donor_id, m);
    });
    $("#count", el).textContent = donors.length;
    $("#donor-list", el).innerHTML = donors.length ? donors.slice(0, 100).map((d) => `
      <li><button class="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-slate-50" data-donor="${d.donor_id}">
        ${bloodChip(d.blood_group, "h-7 text-xs")}
        <div class="min-w-0 flex-1"><div class="truncate text-sm font-semibold">${esc(d.name)}</div><div class="truncate text-xs text-slate-500">${esc(d.location || "")}</div></div>
        <span class="text-xs font-semibold text-slate-600">${km(d.distance_km)}</span></button></li>`).join("")
      : `<li class="px-4 py-10 text-center text-sm text-slate-500">No available donors in this radius. Try widening it.</li>`;
    $("#updated", el).textContent = `Updated ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`;
  }

  function setCenter(latlng, fly = false) {
    state.center = latlng;
    centerMarker.setLatLng(latlng);
    circle.setLatLng(latlng);
    if (fly) map.flyTo(latlng, 13, { duration: 0.6 });
    loadDonors();
  }

  // ---- events
  $("#group-chips", el).addEventListener("click", (e) => {
    const b = e.target.closest("[data-group]");
    if (!b) return;
    el.querySelectorAll("[data-group]").forEach((c) => c.classList.toggle("on", c === b));
    state.group = b.dataset.group;
    loadDonors();
  });
  $("#mode", el).addEventListener("change", (e) => { state.mode = e.target.value; if (state.group) loadDonors(); });
  const radius = $("#radius", el);
  radius.addEventListener("input", () => { $("#radius-val", el).textContent = `${radius.value} km`; circle.setRadius(radius.value * 1000); });
  radius.addEventListener("change", () => { state.radius = Number(radius.value); map.fitBounds(circle.getBounds(), { padding: [20, 20] }); loadDonors(); });
  $("#show-h", el).addEventListener("change", (e) => { state.showHospitals = e.target.checked; drawFacilities(); });
  $("#show-b", el).addEventListener("change", (e) => { state.showBanks = e.target.checked; drawFacilities(); });
  $("#locate", el).addEventListener("click", async (e) => {
    setBusy(e.currentTarget, true, "Locating…");
    const pos = await getLocation();
    setBusy(e.currentTarget, false);
    if (pos) setCenter(pos, true); else toast("Location unavailable - click the map to choose a centre instead.", "error");
  });
  map.on("click", (e) => setCenter([e.latlng.lat, e.latlng.lng]));
  $("#donor-list", el).addEventListener("click", (e) => {
    const b = e.target.closest("[data-donor]");
    const m = b && markers.get(Number(b.dataset.donor));
    if (m) { map.panTo(m.getLatLng()); m.openPopup(); }
  });

  try { facilities = await api("/facilities"); drawFacilities(); } catch (err) { toast(err.message, "error"); }
  await loadDonors();
  const timer = setInterval(() => { if (!document.hidden) loadDonors(); }, REFRESH_MS);
  return () => { clearInterval(timer); disposeMap(map); };
}
