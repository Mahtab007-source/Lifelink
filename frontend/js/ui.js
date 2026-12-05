// Shared UI helpers: escaping, toasts, modal, badges, formatting, geolocation.
export const BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
export const DHAKA = [23.7808, 90.4000];

// Dhaka neighbourhood presets so users without GPS can still set a location.
export const AREAS = [
  ["Dhanmondi", 23.7461, 90.3742], ["Gulshan", 23.7925, 90.4078], ["Banani", 23.7937, 90.4066],
  ["Mirpur", 23.8223, 90.3654], ["Uttara", 23.8759, 90.3795], ["Mohammadpur", 23.7662, 90.3589],
  ["Motijheel", 23.7330, 90.4172], ["Bashundhara R/A", 23.8193, 90.4526], ["Badda", 23.7806, 90.4261],
  ["Lalbagh", 23.7189, 90.3882], ["Tejgaon", 23.7639, 90.3925], ["Khilgaon", 23.7516, 90.4251],
  ["Rampura", 23.7612, 90.4209], ["Shyamoli", 23.7746, 90.3657], ["Wari", 23.7176, 90.4210],
  ["Jatrabari", 23.7104, 90.4349], ["Malibagh", 23.7490, 90.4125], ["Mohakhali", 23.7783, 90.4007],
  ["Farmgate", 23.7577, 90.3897], ["Azimpur", 23.7290, 90.3854],
];

export const GROUP_COLORS = {
  "A+": "#e11d48", "A-": "#f97316", "B+": "#2563eb", "B-": "#0891b2",
  "AB+": "#7c3aed", "AB-": "#c026d3", "O+": "#059669", "O-": "#ca8a04",
};

export function esc(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

export function toast(message, type = "info") {
  const styles = {
    info: "border-slate-200 bg-white text-slate-800",
    success: "border-emerald-200 bg-emerald-50 text-emerald-900",
    error: "border-red-200 bg-red-50 text-red-900",
    alert: "border-brand-200 bg-brand-50 text-brand-900",
  };
  const el = document.createElement("div");
  el.className = `pointer-events-auto rounded-xl border px-4 py-3 text-sm shadow-lg transition ${styles[type] || styles.info}`;
  el.setAttribute("role", type === "error" ? "alert" : "status");
  el.innerHTML = esc(message).replace(/\n/g, "<br>");
  $("#toasts").appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; setTimeout(() => el.remove(), 300); }, type === "error" ? 6000 : 4000);
}

/** Show a modal. `body` is HTML. If it contains a <form>, resolves with its data on submit; else resolves on OK. */
export function modal(title, body, { submitLabel = "Save", danger = false, onSubmit } = {}) {
  return new Promise((resolve) => {
    const root = $("#modal-root");
    root.innerHTML = `
      <div class="fixed inset-0 z-[900] flex items-end justify-center bg-slate-900/50 p-4 sm:items-center" data-close>
        <div class="w-full max-w-lg rounded-2xl bg-white shadow-2xl" role="dialog" aria-modal="true" aria-label="${esc(title)}">
          <form class="flex flex-col gap-4 p-5" novalidate>
            <div class="flex items-start justify-between gap-4">
              <h2>${esc(title)}</h2>
              <button type="button" class="btn-ghost -mr-2 -mt-1 px-2 py-1" data-close aria-label="Close">&times;</button>
            </div>
            <div class="flex flex-col gap-3">${body}</div>
            <p class="hidden text-sm text-red-600" data-error></p>
            <div class="flex justify-end gap-2">
              <button type="button" class="btn-secondary" data-close>Cancel</button>
              <button type="submit" class="${danger ? "btn-danger" : "btn-primary"}">${esc(submitLabel)}</button>
            </div>
          </form>
        </div>
      </div>`;
    const form = $("form", root);
    const close = (val) => { root.innerHTML = ""; resolve(val); };
    root.querySelectorAll("[data-close]").forEach((el) =>
      el.addEventListener("click", (e) => { if (e.target === el) close(null); }));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const data = formData(form);
      if (!onSubmit) return close(data);
      const btn = $("button[type=submit]", form);
      btn.disabled = true;
      try {
        close(await onSubmit(data));
      } catch (err) {
        const p = $("[data-error]", form);
        p.textContent = err.message;
        p.classList.remove("hidden");
        btn.disabled = false;
      }
    });
    const first = $("input, select, textarea", form);
    (first || $("button[type=submit]", form)).focus();
  });
}

export function confirmDialog(title, message, { label = "Confirm", danger = false } = {}) {
  return modal(title, `<p class="text-sm text-slate-600">${esc(message)}</p>`, { submitLabel: label, danger }).then((v) => v !== null);
}

/** Read a form into an object: numbers for type=number, booleans for checkboxes, arrays for name[]. */
export function formData(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name || el.disabled) continue;
    if (el.name.endsWith("[]")) {
      const k = el.name.slice(0, -2);
      out[k] = out[k] || [];
      if (el.checked) out[k].push(el.value);
    } else if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.type === "radio") { if (el.checked) out[el.name] = el.value; }
    else if (el.type === "number") out[el.name] = el.value === "" ? null : Number(el.value);
    else out[el.name] = el.value.trim();
  }
  return out;
}

export function setBusy(btn, busy, text) {
  if (!btn) return;
  if (busy) { btn.dataset.label = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent"></span>${esc(text || "Working…")}`; }
  else { btn.disabled = false; if (btn.dataset.label) btn.innerHTML = btn.dataset.label; }
}

// ---------- formatting ----------
export function fmtDate(v, withTime = false) {
  if (!v) return "—";
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}) });
}

export function timeAgo(v) {
  if (!v) return "";
  const s = Math.max(0, (Date.now() - new Date(v).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
  return fmtDate(v);
}

export const km = (v) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(1)} km`);

const STATUS = {
  pending: "bg-amber-100 text-amber-800", approved: "bg-sky-100 text-sky-800", fulfilled: "bg-emerald-100 text-emerald-800",
  rejected: "bg-red-100 text-red-800", cancelled: "bg-slate-200 text-slate-700",
  available: "bg-emerald-100 text-emerald-800", unavailable: "bg-slate-200 text-slate-700", donated_recently: "bg-amber-100 text-amber-800",
  critical: "bg-red-600 text-white", high: "bg-orange-100 text-orange-800", medium: "bg-amber-100 text-amber-800", low: "bg-slate-100 text-slate-700",
  low_stock: "bg-amber-100 text-amber-800", adequate: "bg-emerald-100 text-emerald-800",
  eligible: "bg-emerald-100 text-emerald-800", temporarily_deferred: "bg-amber-100 text-amber-800", not_eligible: "bg-red-100 text-red-800",
  sent: "bg-emerald-100 text-emerald-800", demo: "bg-sky-100 text-sky-800", demo_fallback: "bg-amber-100 text-amber-800", failed: "bg-red-100 text-red-800",
  pass: "bg-emerald-100 text-emerald-800", defer: "bg-amber-100 text-amber-800", fail: "bg-red-100 text-red-800",
};

export function badge(value, label) {
  const key = String(value || "").toLowerCase();
  return `<span class="badge ${STATUS[key] || "bg-slate-100 text-slate-700"}">${esc(label || key.replace(/_/g, " "))}</span>`;
}

export function levelBadge(level) {
  return badge(level === "low" ? "low_stock" : level, level);
}

export function bloodChip(group, extra = "") {
  return `<span class="blood-chip ${extra}" style="background:${GROUP_COLORS[group] || "#e11d48"}">${esc(group || "?")}</span>`;
}

export function empty(text, icon = "∅") {
  return `<div class="flex flex-col items-center gap-2 py-10 text-center text-sm text-slate-500"><div class="text-3xl opacity-40">${icon}</div>${esc(text)}</div>`;
}

export function loading(text = "Loading…") {
  return `<div class="flex items-center justify-center gap-3 py-16 text-sm text-slate-500"><span class="h-5 w-5 animate-spin rounded-full border-2 border-brand-500 border-t-transparent"></span>${esc(text)}</div>`;
}

export function groupOptions(selected, { includeAll = false, allLabel = "All groups" } = {}) {
  return (includeAll ? `<option value="">${esc(allLabel)}</option>` : "") +
    BLOOD_GROUPS.map((g) => `<option value="${g}" ${g === selected ? "selected" : ""}>${g}</option>`).join("");
}

export function areaOptions(selectedName) {
  return `<option value="">Choose your area…</option>` +
    AREAS.map(([n, la, lo]) => `<option value="${la},${lo}" data-name="${esc(n)}" ${n === selectedName ? "selected" : ""}>${esc(n)}</option>`).join("");
}

/** Browser geolocation, resolving null (never rejecting) if denied/unavailable. */
export function getLocation(timeout = 8000) {
  return new Promise((resolve) => {
    if (!("geolocation" in navigator)) return resolve(null);
    navigator.geolocation.getCurrentPosition(
      (p) => resolve([p.coords.latitude, p.coords.longitude]),
      () => resolve(null),
      { enableHighAccuracy: false, timeout, maximumAge: 300000 },
    );
  });
}

export const osmTiles = () => L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
});

export function directionsUrl(lat, lon, fromLat, fromLon) {
  const from = fromLat != null ? `${fromLat},${fromLon}` : "";
  return `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${from}%3B${lat},${lon}`;
}

/** Create a Leaflet map with OSM tiles. Pair with disposeMap() in the view's cleanup. */
export function makeMap(container, center, zoom = 12) {
  const map = L.map(container).setView(center, zoom);
  osmTiles().addTo(map);
  // the container may have just been laid out; re-measure once, unless the view is already gone
  setTimeout(() => { if (!map.__disposed) map.invalidateSize(); }, 50);
  return map;
}

/** Stop animations and remove a map exactly once (avoids Leaflet's _leaflet_pos error on fast navigation). */
export function disposeMap(map) {
  if (!map || map.__disposed) return;
  map.__disposed = true;
  try { map.stop(); map.off(); map.remove(); } catch { /* already torn down */ }
}
