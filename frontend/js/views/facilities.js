// Feature 6: Hospital & blood bank geo-locator.
import { api, auth } from "../api.js";
import { $, BLOOD_GROUPS, DHAKA, badge, directionsUrl, disposeMap, esc, getLocation, groupOptions, km, makeMap, setBusy, toast } from "../ui.js";

export default async function facilitiesView(el) {
  const state = { type: "", group: "", minUnits: 1, radius: 15, q: "",
    center: auth.user?.latitude != null ? [auth.user.latitude, auth.user.longitude] : DHAKA };

  el.innerHTML = `
    <div class="mb-4"><h1>Hospitals & blood banks</h1><p class="text-sm text-slate-500">Find the nearest facility, optionally one that has your blood group in stock.</p></div>
    <form class="card mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-6" id="filters">
      <div class="lg:col-span-2"><label class="label" for="q">Search</label><input class="input" id="q" name="q" placeholder="e.g. Square, Quantum"></div>
      <div><label class="label" for="type">Type</label><select class="input" id="type" name="type"><option value="">All</option><option value="hospital">Hospitals</option><option value="blood_bank">Blood banks</option></select></div>
      <div><label class="label" for="group">Has blood group</label><select class="input" id="group" name="group">${groupOptions("", { includeAll: true, allLabel: "Any" })}</select></div>
      <div><label class="label" for="radius">Within</label><select class="input" id="radius" name="radius">${[5, 10, 15, 25, 50].map((r) => `<option value="${r}" ${r === state.radius ? "selected" : ""}>${r} km</option>`).join("")}</select></div>
      <div class="flex items-end"><button type="button" class="btn-secondary w-full" id="locate">📍 Near me</button></div>
    </form>
    <div class="grid gap-4 lg:grid-cols-5">
      <div class="lg:col-span-3"><div id="fac-map" class="map"></div></div>
      <div class="flex max-h-[520px] flex-col gap-3 overflow-y-auto lg:col-span-2" id="fac-list"></div>
    </div>`;

  const map = makeMap($("#fac-map", el), state.center, 12);
  const layer = L.layerGroup().addTo(map);
  const me = L.circleMarker(state.center, { radius: 7, color: "#0f172a", weight: 3, fillColor: "#fff", fillOpacity: 1 }).addTo(map).bindTooltip("You");
  const markers = new Map();

  const icon = (type) => L.divIcon({ className: "", iconSize: [24, 24], iconAnchor: [12, 12],
    html: `<div style="font-size:22px;line-height:24px;filter:drop-shadow(0 1px 1px rgba(0,0,0,.35))">${type === "hospital" ? "🏥" : "🩸"}</div>` });

  async function load() {
    if (map.__disposed) return;
    let rows;
    try {
      rows = await api("/facilities", { params: {
        lat: state.center[0], lon: state.center[1], radius_km: state.radius,
        facility_type: state.type, blood_group: state.group, min_units: state.group ? state.minUnits : undefined, q: state.q,
      } });
    } catch (err) { toast(err.message, "error"); return; }
    if (map.__disposed) return;
    layer.clearLayers();
    markers.clear();
    const list = $("#fac-list", el);
    if (!rows.length) {
      list.innerHTML = `<div class="card text-center text-sm text-slate-500">No facilities match. Try a wider radius or another blood group.</div>`;
      return;
    }
    rows.forEach((f) => {
      const m = L.marker([f.latitude, f.longitude], { icon: icon(f.facility_type) })
        .bindPopup(`<div class="text-sm"><div class="font-semibold">${esc(f.name)}</div><div class="text-xs">${km(f.distance_km)} away</div></div>`).addTo(layer);
      markers.set(f.id, m);
    });
    list.innerHTML = rows.map((f) => `
      <article class="card p-4" data-fac="${f.id}">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0"><h3 class="truncate font-semibold">${esc(f.name)}</h3>
            <p class="truncate text-xs text-slate-500">${esc(f.address || "")}</p></div>
          <div class="shrink-0 text-right"><div class="text-sm font-bold">${km(f.distance_km)}</div>${badge(f.facility_type === "hospital" ? "approved" : "available", f.facility_type === "hospital" ? "hospital" : "blood bank")}</div>
        </div>
        <div class="mt-3 grid grid-cols-8 gap-1 text-center text-[11px]">
          ${BLOOD_GROUPS.map((g) => `<div class="rounded-md py-1 ${f.stock[g] === 0 ? "bg-slate-100 text-slate-400" : f.stock[g] < 3 ? "bg-amber-100 text-amber-800" : "bg-emerald-50 text-emerald-800"} ${g === state.group ? "ring-2 ring-brand-500" : ""}">
            <div class="font-bold">${g}</div><div>${f.stock[g]}</div></div>`).join("")}
        </div>
        <div class="mt-3 flex flex-wrap items-center gap-2 text-xs">
          ${f.open_24h ? badge("available", "open 24h") : ""}
          ${f.phone ? `<span class="font-semibold text-slate-700">☎ ${esc(f.phone)}</span>` : ""}
          <button class="btn-ghost btn-sm ml-auto" data-show="${f.id}">Show on map</button>
          <a class="btn-secondary btn-sm" target="_blank" rel="noopener" href="${directionsUrl(f.latitude, f.longitude, state.center[0], state.center[1])}">Directions ↗</a>
        </div>
      </article>`).join("");
    const group = L.featureGroup([...markers.values(), me]);
    map.fitBounds(group.getBounds(), { padding: [30, 30], maxZoom: 14 });
  }

  const form = $("#filters", el);
  let debounce;
  form.addEventListener("input", (e) => {
    clearTimeout(debounce);
    debounce = setTimeout(() => {
      state.q = form.q.value.trim(); state.type = form.type.value; state.group = form.group.value; state.radius = Number(form.radius.value);
      load();
    }, e.target.id === "q" ? 350 : 0);
  });
  form.addEventListener("submit", (e) => e.preventDefault());
  $("#locate", el).addEventListener("click", async (e) => {
    setBusy(e.currentTarget, true, "Locating…");
    const pos = await getLocation();
    setBusy(e.currentTarget, false);
    if (!pos) return toast("Location unavailable - using your saved location.", "error");
    state.center = pos; me.setLatLng(pos); load();
  });
  $("#fac-list", el).addEventListener("click", (e) => {
    const b = e.target.closest("[data-show]");
    const m = b && markers.get(Number(b.dataset.show));
    if (m) { map.flyTo(m.getLatLng(), 15, { duration: 0.5 }); m.openPopup(); }
  });
  map.on("click", (e) => { state.center = [e.latlng.lat, e.latlng.lng]; me.setLatLng(state.center); load(); });

  await load();
  return () => disposeMap(map);
}
