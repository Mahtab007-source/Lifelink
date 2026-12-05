import { api, auth } from "../api.js";
import { eligibilityRing, kpi, statusSteps } from "../components.js";
import { badge, bloodChip, empty, esc, km, levelBadge, loading, timeAgo } from "../ui.js";

export default async function dashboardView(el) {
  el.innerHTML = loading();
  const role = auth.role;
  const first = esc((auth.user?.name || "").split(" ")[0]);
  if (role === "donor") return donor(el, first);
  if (role === "recipient") return recipient(el, first);
  return admin(el, first);
}

function stockStrip(summary) {
  return `<div class="grid grid-cols-4 gap-2 sm:grid-cols-8">${summary.groups.map((g) => `
    <div class="rounded-xl border border-slate-200 p-2 text-center">
      <div class="text-sm font-bold">${g.blood_group}</div>
      <div class="text-lg font-extrabold">${g.units}</div>
      ${levelBadge(g.level)}
    </div>`).join("")}</div>`;
}

async function donor(el, first) {
  const [elig, open, summary] = await Promise.all([
    api("/donors/me/eligibility"),
    api("/requests/open", { params: { radius_km: 30 } }),
    api("/inventory/summary"),
  ]);
  el.innerHTML = `
    <div class="mb-6"><h1>Hi ${first} 👋</h1><p class="text-sm text-slate-500">Your blood group ${bloodChip(auth.user.blood_group, "h-6 text-xs")} can help ${open.requests.length} open request(s) near you.</p></div>
    ${!elig.is_approved ? `<div class="card mb-4 border-amber-200 bg-amber-50 text-sm text-amber-900">Your donor profile is awaiting admin approval. You'll get a notification as soon as it's approved.</div>` : ""}
    <div class="grid gap-4 lg:grid-cols-5">
      <section class="card lg:col-span-3"><h2 class="mb-4">Donation eligibility</h2>${eligibilityRing(elig)}
        <div class="mt-4 flex flex-wrap gap-2"><a href="#/profile" class="btn-secondary btn-sm">Manage availability</a><a href="#/screener" class="btn-secondary btn-sm">Run health screener</a></div>
      </section>
      <section class="card lg:col-span-2">
        <div class="mb-3 flex items-center justify-between"><h2>Urgent near you</h2><a class="text-sm font-semibold text-brand-700 hover:underline" href="#/open-requests">See all</a></div>
        ${open.requests.length ? `<ul class="flex flex-col gap-3">${open.requests.slice(0, 4).map((r) => `
          <li class="flex items-center gap-3">${bloodChip(r.blood_group)}
            <div class="min-w-0 flex-1"><div class="truncate text-sm font-semibold">${esc(r.hospital_name)}</div>
            <div class="text-xs text-slate-500">${r.quantity} unit(s) · ${km(r.distance_km)}</div></div>${badge(r.urgency_level)}</li>`).join("")}</ul>`
        : empty("No open requests match your blood group right now.", "🩸")}
      </section>
    </div>
    <section class="card mt-4"><div class="mb-3 flex items-center justify-between"><h2>City blood stock</h2><a class="text-sm font-semibold text-brand-700 hover:underline" href="#/inventory">Details</a></div>${stockStrip(summary)}</section>`;
}

async function recipient(el, first) {
  const [mine, summary] = await Promise.all([api("/requests/mine"), api("/inventory/summary")]);
  const active = mine.filter((r) => ["pending", "approved"].includes(r.status));
  el.innerHTML = `
    <div class="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1>Hi ${first}</h1><p class="text-sm text-slate-500">Request blood and we'll alert compatible donors nearby by SMS and in-app.</p></div>
      <a href="#/requests" class="btn-primary">+ New blood request</a>
    </div>
    <div class="grid gap-4 sm:grid-cols-3">
      ${kpi("Active requests", active.length)}
      ${kpi("Fulfilled", mine.filter((r) => r.status === "fulfilled").length)}
      ${kpi("City stock (units)", summary.total_units)}
    </div>
    <section class="card mt-4"><h2 class="mb-3">My active requests</h2>
      ${active.length ? `<ul class="divide-y divide-slate-100">${active.map((r) => `
        <li class="flex flex-wrap items-center gap-3 py-3">${bloodChip(r.blood_group)}
          <div class="min-w-0 flex-1"><div class="font-semibold">${esc(r.hospital_name)}</div>
          <div class="text-xs text-slate-500">#${r.id} · ${r.quantity} unit(s) · ${timeAgo(r.created_at)}</div><div class="mt-1">${statusSteps(r.status)}</div></div>
          <a class="btn-secondary btn-sm" href="#/matcher/${r.id}">View matched donors</a></li>`).join("")}</ul>`
      : empty("No active requests.", "🩸")}
    </section>
    <section class="card mt-4"><h2 class="mb-3">City blood stock</h2>${stockStrip(summary)}</section>`;
}

async function admin(el, first) {
  const [a, pending, reqs] = await Promise.all([
    api("/admin/analytics/overview"),
    api("/admin/donors/pending"),
    api("/admin/blood-requests", { params: { status: "pending", limit: 5 } }),
  ]);
  const k = a.kpis;
  el.innerHTML = `
    <div class="mb-6"><h1>Admin overview</h1><p class="text-sm text-slate-500">Welcome back, ${first}.</p></div>
    <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
      ${kpi("Open requests", k.open_requests)}
      ${kpi("Fulfillment rate", `${Math.round(k.fulfillment_rate * 100)}%`)}
      ${kpi("Eligible donors now", k.eligible_donors_now, `${k.donors_in_cooldown} in cooldown`)}
      ${kpi("Stock (units)", k.total_stock_units)}
    </div>
    <div class="mt-4 grid gap-4 lg:grid-cols-2">
      <section class="card"><div class="mb-3 flex items-center justify-between"><h2>Requests awaiting review</h2><a class="text-sm font-semibold text-brand-700 hover:underline" href="#/admin/requests">Manage</a></div>
        ${reqs.length ? `<ul class="divide-y divide-slate-100">${reqs.map((r) => `
          <li class="flex items-center gap-3 py-2">${bloodChip(r.blood_group)}<div class="min-w-0 flex-1"><div class="truncate text-sm font-semibold">${esc(r.hospital_name)}</div>
          <div class="text-xs text-slate-500">#${r.id} · ${r.quantity} unit(s) · ${timeAgo(r.created_at)}</div></div>${badge(r.urgency_level)}</li>`).join("")}</ul>`
        : empty("Nothing pending.", "✅")}
      </section>
      <section class="card"><div class="mb-3 flex items-center justify-between"><h2>Donor approvals</h2><a class="text-sm font-semibold text-brand-700 hover:underline" href="#/admin/donors">Review</a></div>
        ${pending.length ? `<ul class="divide-y divide-slate-100">${pending.slice(0, 5).map((d) => `
          <li class="flex items-center gap-3 py-2">${bloodChip(d.user.blood_group)}<div class="min-w-0 flex-1"><div class="truncate text-sm font-semibold">${esc(d.user.name)}</div>
          <div class="text-xs text-slate-500">${esc(d.user.location || "No location")}</div></div>${badge("pending")}</li>`).join("")}</ul>`
        : empty("No donors awaiting approval.", "✅")}
      </section>
    </div>
    <section class="card mt-4"><div class="mb-3 flex items-center justify-between"><h2>Supply vs. open demand</h2><a class="text-sm font-semibold text-brand-700 hover:underline" href="#/analytics">Full analytics</a></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Group</th><th>Stock</th><th>Eligible donors</th><th>Open demand</th><th>Gap</th></tr></thead><tbody>
      ${a.supply_demand.map((s) => `<tr><td>${bloodChip(s.blood_group, "h-6 text-xs")}</td><td>${s.stock_units}</td><td>${s.eligible_donors}</td><td>${s.open_demand_units}</td>
        <td class="font-semibold ${s.gap < 0 ? "text-red-600" : "text-emerald-700"}">${s.gap > 0 ? "+" : ""}${s.gap}</td></tr>`).join("")}
      </tbody></table></div>
    </section>`;
}
