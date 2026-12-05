// Reusable rendered components.
import { badge, esc, fmtDate } from "./ui.js";

/** 90-day cooldown ring. */
export function eligibilityRing(e) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const pct = Math.max(0, Math.min(1, e.progress ?? 1));
  const color = e.eligible ? "#059669" : "#e11d48";
  const center = e.eligible
    ? `<div class="text-xl font-extrabold text-emerald-600">Ready</div><div class="text-xs text-slate-500">to donate</div>`
    : `<div class="text-3xl font-extrabold text-slate-900">${e.days_remaining}</div><div class="text-xs text-slate-500">days left</div>`;
  return `
    <div class="flex flex-col items-center gap-4 sm:flex-row">
      <div class="relative h-36 w-36 shrink-0">
        <svg class="h-36 w-36 -rotate-90" viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="${r}" fill="none" stroke="#f1f5f9" stroke-width="10"/>
          <circle cx="60" cy="60" r="${r}" fill="none" stroke="${color}" stroke-width="10" stroke-linecap="round"
            stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${(c * (1 - pct)).toFixed(1)}"/>
        </svg>
        <div class="absolute inset-0 flex flex-col items-center justify-center">${center}</div>
      </div>
      <dl class="grid w-full grid-cols-2 gap-3 text-sm">
        <div><dt class="text-xs text-slate-500">Status</dt><dd>${e.eligible ? badge("eligible") : badge("donated_recently", "in cooldown")}</dd></div>
        <div><dt class="text-xs text-slate-500">Cooldown rule</dt><dd class="font-semibold">${e.cooldown_days} days</dd></div>
        <div><dt class="text-xs text-slate-500">Last donation</dt><dd class="font-semibold">${fmtDate(e.last_donation_date)}</dd></div>
        <div><dt class="text-xs text-slate-500">Next eligible</dt><dd class="font-semibold">${e.eligible ? "Now" : fmtDate(e.next_eligible_date)}</dd></div>
        <div><dt class="text-xs text-slate-500">Total donations</dt><dd class="font-semibold">${e.total_donations}</dd></div>
        <div><dt class="text-xs text-slate-500">Approval</dt><dd>${e.is_approved ? badge("approved") : badge("pending", "awaiting admin")}</dd></div>
      </dl>
    </div>`;
}

/** Request status timeline. */
export function statusSteps(status) {
  const terminalBad = status === "rejected" || status === "cancelled";
  const steps = ["pending", "approved", "fulfilled"];
  const idx = steps.indexOf(status);
  return `<ol class="flex items-center gap-1 text-xs">${steps.map((s, i) => {
    const done = !terminalBad && i <= idx;
    return `<li class="flex items-center gap-1">
      <span class="h-2.5 w-2.5 rounded-full ${done ? "bg-emerald-500" : "bg-slate-300"}"></span>
      <span class="${done ? "font-semibold text-slate-800" : "text-slate-400"}">${s}</span>
      ${i < steps.length - 1 ? '<span class="mx-1 h-px w-4 bg-slate-300"></span>' : ""}
    </li>`;
  }).join("")}${terminalBad ? `<li class="ml-2">${badge(status)}</li>` : ""}</ol>`;
}

export function kpi(label, value, sub = "", accent = "") {
  return `<div class="stat"><div class="stat-label">${esc(label)}</div><div class="stat-value ${accent}">${esc(value)}</div>${sub ? `<div class="text-xs text-slate-500">${sub}</div>` : ""}</div>`;
}
