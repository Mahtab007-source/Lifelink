// Feature 3: Blood inventory & stock level monitor (admins can adjust stock).
import { api, auth } from "../api.js";
import { $, BLOOD_GROUPS, esc, levelBadge, loading, modal, toast } from "../ui.js";

export default async function inventoryView(view) {
  const isAdmin = auth.role === "admin";
  // render into a per-visit root so the delegated click handler dies with the page
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);

  async function render() {
    const [summary, rows] = await Promise.all([api("/inventory/summary"), api("/inventory")]);
    const t = summary.thresholds;
    el.innerHTML = `
      <div class="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div><h1>Blood inventory</h1><p class="text-sm text-slate-500">${summary.total_units} units across ${rows.length} facilities. Levels: critical &lt; ${t.critical_below}, low &lt; ${t.low_below} units city-wide.</p></div>
        ${isAdmin ? `<p class="text-xs text-slate-500">Tip: click any cell to update stock.</p>` : ""}
      </div>
      ${summary.alerts.length ? `<div class="card mb-4 border-red-200 bg-red-50 text-sm text-red-900"><strong>Stock alert:</strong> ${summary.alerts.map((a) => `${a.blood_group} is ${a.level} (${a.units} units)`).join(" · ")}</div>` : ""}
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
        ${summary.groups.map((g) => {
          const pct = Math.min(100, Math.round((g.units / (t.low_below * 2)) * 100));
          const bar = g.level === "critical" ? "bg-red-500" : g.level === "low" ? "bg-amber-500" : "bg-emerald-500";
          return `<div class="card p-4">
            <div class="flex items-center justify-between"><span class="text-lg font-extrabold">${g.blood_group}</span>${levelBadge(g.level)}</div>
            <div class="mt-2 text-3xl font-extrabold">${g.units}</div><div class="text-xs text-slate-500">units in stock</div>
            <div class="mt-2 h-2 overflow-hidden rounded-full bg-slate-100"><div class="h-full ${bar}" style="width:${pct}%"></div></div>
            <div class="mt-2 text-xs text-slate-500">Open demand: <strong>${g.open_demand_units}</strong></div>
          </div>`;
        }).join("")}
      </div>
      <h2 class="mb-3 mt-6">Stock by facility</h2>
      <div class="table-wrap"><table class="table" id="stock-table">
        <thead><tr><th>Facility</th><th>Type</th>${BLOOD_GROUPS.map((g) => `<th class="text-center">${g}</th>`).join("")}<th class="text-center">Total</th></tr></thead>
        <tbody>${rows.map((f) => `<tr>
          <td class="max-w-[16rem] truncate font-medium" title="${esc(f.name)}">${esc(f.name)}</td>
          <td class="text-xs capitalize text-slate-500">${esc(f.facility_type.replace("_", " "))}</td>
          ${BLOOD_GROUPS.map((g) => {
            const u = f.stock[g];
            const cls = u === 0 ? "bg-red-50 text-red-700" : u < t.facility_low_below ? "bg-amber-50 text-amber-800" : "";
            return `<td class="p-0 text-center ${cls}">${isAdmin
              ? `<button class="h-full w-full px-3 py-2 font-semibold hover:bg-brand-100" data-fac="${f.id}" data-name="${esc(f.name)}" data-group="${g}" data-units="${u}" aria-label="Edit ${g} at ${esc(f.name)}">${u}</button>`
              : `<span class="block px-3 py-2 font-semibold">${u}</span>`}</td>`;
          }).join("")}
          <td class="text-center font-bold">${f.total_units}</td></tr>`).join("")}
        </tbody></table></div>`;
  }

  el.addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-fac]");
    if (!b) return;
    const { fac, name, group, units } = b.dataset;
    const res = await modal(`${group} at ${name}`, `
      <p class="text-sm text-slate-600">Current stock: <strong>${units}</strong> unit(s).</p>
      <div class="grid grid-cols-2 gap-3">
        <div><label class="label" for="m-mode">Action</label><select class="input" id="m-mode" name="mode"><option value="delta">Add / remove</option><option value="units">Set exact</option></select></div>
        <div><label class="label" for="m-val">Units</label><input class="input" id="m-val" name="value" type="number" step="1" value="1" required></div>
      </div>
      <div><label class="label" for="m-reason">Reason</label><input class="input" id="m-reason" name="reason" placeholder="e.g. received from donation camp / issued to patient"></div>
      <p class="text-xs text-slate-500">Use a negative number to remove units. Every change is written to the audit log.</p>`, {
      submitLabel: "Update stock",
      onSubmit: (d) => {
        if (d.value === null) throw new Error("Enter a number of units.");
        const body = { blood_group: group, reason: d.reason || null };
        body[d.mode] = d.value;
        return api(`/admin/inventory/${fac}`, { method: "PUT", body });
      },
    });
    if (res) { toast(`${group} at ${name}: ${res.before} → ${res.units} units`, "success"); render(); }
  });

  await render();
}
