// Feature 11: Admin analytics dashboard (Chart.js).
// Palette: validated categorical slots 1-3 (blue, orange, aqua) - see dataviz reference palette.
// Aqua is < 3:1 on the surface, so every chart ships a table view (relief rule).
import { api, download } from "../api.js";
import { kpi } from "../components.js";
import { $, esc, loading, toast } from "../ui.js";

const C = { s1: "#2a78d6", s2: "#eb6834", s3: "#1baf7a", ink: "#0b0b0b", ink2: "#52514e", muted: "#8a8984", grid: "#ecebe8", surface: "#fcfcfb" };

function baseOptions(extra = {}) {
  return {
    responsive: true, maintainAspectRatio: false, animation: { duration: 300 },
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { position: "top", align: "start", labels: { color: C.ink2, boxWidth: 10, boxHeight: 10, useBorderRadius: true, borderRadius: 2, font: { size: 12 } } },
      tooltip: { backgroundColor: "#ffffff", titleColor: C.ink, bodyColor: C.ink2, borderColor: "#e2e8f0", borderWidth: 1, padding: 10, boxPadding: 4, usePointStyle: true },
    },
    scales: {
      x: { grid: { display: false }, border: { color: C.grid }, ticks: { color: C.ink2 } },
      y: { beginAtZero: true, grid: { color: C.grid }, border: { display: false }, ticks: { color: C.muted, precision: 0 } },
    },
    ...extra,
  };
}

const bar = (label, data, color) => ({ label, data, backgroundColor: color, borderRadius: 4, borderSkipped: "start", borderColor: C.surface, borderWidth: 1, maxBarThickness: 28 });
const line = (label, data, color) => ({ label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, pointBorderColor: C.surface, pointBorderWidth: 2, tension: 0.3, cubicInterpolationMode: "monotone" });

function table(headers, rows) {
  return `<div class="table-wrap mt-3"><table class="table"><thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function chartCard(id, title, subtitle, tableHtml, cls = "") {
  return `<section class="card ${cls}">
    <div class="mb-2"><h2>${esc(title)}</h2><p class="text-xs text-slate-500">${esc(subtitle)}</p></div>
    <div class="relative h-72"><canvas id="${id}" role="img" aria-label="${esc(title)}"></canvas></div>
    <details class="mt-2 text-sm"><summary class="cursor-pointer text-xs font-semibold text-slate-500">View as table</summary>${tableHtml}</details>
  </section>`;
}

export default async function analyticsView(view) {
  const el = document.createElement("div");
  el.innerHTML = loading("Crunching numbers…");
  view.replaceChildren(el);
  const charts = [];
  const destroy = () => { charts.forEach((c) => c.destroy()); charts.length = 0; };

  async function render(months) {
    const a = await api("/admin/analytics/overview", { params: { months } });
    destroy();
    const k = a.kpis;
    const f = a.fulfillment;
    const sd = a.supply_demand;
    const statusOrder = ["pending", "approved", "fulfilled", "rejected", "cancelled"];

    el.innerHTML = `
      <div class="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div><h1>Analytics</h1><p class="text-sm text-slate-500">Supply, demand and request outcomes across Dhaka.</p></div>
        <div class="flex flex-wrap items-center gap-2">
          <label class="text-xs font-semibold uppercase text-slate-500" for="months">Range</label>
          <select id="months" class="input w-auto py-1">${[3, 6, 12].map((m) => `<option value="${m}" ${m === months ? "selected" : ""}>Last ${m} months</option>`).join("")}</select>
          <button class="btn-secondary btn-sm" data-report="requests">Export requests CSV</button>
          <button class="btn-secondary btn-sm" data-report="inventory">Export inventory CSV</button>
        </div>
      </div>
      <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div class="stat"><div class="stat-label">Request fulfillment rate</div>
          <div class="text-4xl font-extrabold text-slate-900">${Math.round(f.fulfillment_rate * 100)}%</div>
          <div class="text-xs text-slate-500">${f.by_status.fulfilled} of ${f.total_requests - f.by_status.cancelled} non-cancelled requests${f.avg_hours_to_fulfill != null ? ` · avg ${f.avg_hours_to_fulfill} h to fulfil` : ""}</div></div>
        ${kpi("Open requests", k.open_requests)}
        ${kpi("Eligible donors now", k.eligible_donors_now, `${k.donors_in_cooldown} in 90-day cooldown · ${k.pending_donors} pending approval`)}
        ${kpi("Blood in stock", `${k.total_stock_units} units`, `${k.total_donations} donations recorded`)}
      </div>
      <div class="mt-4 grid gap-4 xl:grid-cols-2">
        ${chartCard("c-supply", "Blood supply vs. demand", "Supply = units in stock + eligible available donors; demand = units in pending/approved requests.",
          table(["Group", "Stock", "Eligible donors", "Supply", "Open demand", "Gap"], sd.map((s) => [s.blood_group, s.stock_units, s.eligible_donors, s.supply_units, s.open_demand_units, s.gap])), "xl:col-span-2")}
        ${chartCard("c-trend", "Monthly activity", "Requests created, requests fulfilled and donations recorded per month.",
          table(["Month", "Requests", "Fulfilled", "Donations", "Units donated"], a.monthly.map((m) => [m.month, m.requests, m.fulfilled, m.donations, m.units_donated])))}
        ${chartCard("c-status", "Requests by outcome", `${f.total_requests} requests in total.`,
          table(["Status", "Requests"], statusOrder.map((s) => [s, f.by_status[s]])))}
        ${chartCard("c-donations", "Donations by blood group", "All recorded donations.",
          table(["Group", "Donations"], Object.entries(a.donations_by_group)))}
        <section class="card"><h2 class="mb-1">Alert delivery (SMS)</h2><p class="mb-3 text-xs text-slate-500">Textbelt deliveries vs. demo-console messages.</p>
          ${table(["Status", "Messages"], Object.entries(a.sms).length ? Object.entries(a.sms).map(([s, n]) => [s.replace("_", " "), n]) : [["none yet", 0]])}
          <a href="#/sms" class="btn-secondary btn-sm mt-3">Open SMS console</a></section>
      </div>`;

    const labels = sd.map((s) => s.blood_group);
    charts.push(new Chart($("#c-supply", el), {
      type: "bar",
      data: { labels, datasets: [bar("Supply (units + donors)", sd.map((s) => s.supply_units), C.s1), bar("Open demand (units)", sd.map((s) => s.open_demand_units), C.s2)] },
      options: baseOptions(),
    }));
    charts.push(new Chart($("#c-trend", el), {
      type: "line",
      data: { labels: a.monthly.map((m) => m.month), datasets: [
        line("Requests", a.monthly.map((m) => m.requests), C.s1),
        line("Fulfilled", a.monthly.map((m) => m.fulfilled), C.s2),
        line("Donations", a.monthly.map((m) => m.donations), C.s3),
      ] },
      options: baseOptions(),
    }));
    charts.push(new Chart($("#c-status", el), {
      type: "bar",
      data: { labels: statusOrder, datasets: [bar("Requests", statusOrder.map((s) => f.by_status[s]), C.s1)] },
      options: baseOptions({ indexAxis: "y", plugins: { ...baseOptions().plugins, legend: { display: false } },
        scales: { x: { beginAtZero: true, grid: { color: C.grid }, border: { display: false }, ticks: { color: C.muted, precision: 0 } }, y: { grid: { display: false }, ticks: { color: C.ink2 } } } }),
    }));
    charts.push(new Chart($("#c-donations", el), {
      type: "bar",
      data: { labels: Object.keys(a.donations_by_group), datasets: [bar("Donations", Object.values(a.donations_by_group), C.s1)] },
      options: baseOptions({ plugins: { ...baseOptions().plugins, legend: { display: false } } }),
    }));

    $("#months", el).addEventListener("change", (e) => render(Number(e.target.value)).catch((err) => toast(err.message, "error")));
    el.querySelectorAll("[data-report]").forEach((b) => b.addEventListener("click", () =>
      download(`/admin/reports/${b.dataset.report}.csv`, `${b.dataset.report}.csv`).catch((err) => toast(err.message, "error"))));
  }

  await render(6);
  return destroy;
}
