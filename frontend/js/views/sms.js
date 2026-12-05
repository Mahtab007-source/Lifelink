// Feature 7: SMS dispatch console (Textbelt + demo-mode log).
import { api } from "../api.js";
import { $, badge, esc, fmtDate, formData, loading, setBusy, toast } from "../ui.js";

export default async function smsView(view) {
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);
  const status = await api("/admin/sms/status");

  el.innerHTML = `
    <div class="mb-4"><h1>SMS alert console</h1><p class="text-sm text-slate-500">Every alert SMS (emergency requests, matches, approvals, donation thank-yous) appears here.</p></div>
    <div class="grid gap-4 lg:grid-cols-3">
      <section class="card ${status.mode === "demo" ? "border-sky-200 bg-sky-50" : "border-emerald-200 bg-emerald-50"}">
        <h2>Mode: ${status.mode === "demo" ? "Demo console" : "Textbelt (live)"}</h2>
        <p class="mt-1 text-sm">${esc(status.provider)}</p>
        <p class="mt-2 text-xs text-slate-600">${esc(status.note)}</p>
      </section>
      <form class="card flex flex-col gap-3 lg:col-span-2" id="test-form" novalidate>
        <h2>Send a test SMS</h2>
        <div class="grid gap-3 sm:grid-cols-3">
          <div><label class="label" for="phone">Phone</label><input class="input" id="phone" name="phone" type="tel" value="01711000000" required></div>
          <div class="sm:col-span-2"><label class="label" for="message">Message</label><input class="input" id="message" name="message" maxlength="320" value="LifeLink test alert: SMS pipeline is working."></div>
        </div>
        <button class="btn-primary self-start" type="submit">Send test SMS</button>
      </form>
    </div>
    <div class="mb-3 mt-6 flex items-center justify-between"><h2>Message log</h2><span class="text-xs text-slate-500" id="log-updated"></span></div>
    <div id="log">${loading()}</div>`;

  async function load() {
    const rows = await api("/admin/sms-log", { params: { limit: 100 } });
    $("#log", el).innerHTML = `<div class="table-wrap"><table class="table"><thead><tr><th>Time</th><th>To</th><th>Message</th><th>Provider</th><th>Status</th></tr></thead><tbody>
      ${rows.map((r) => `<tr>
        <td class="text-xs">${fmtDate(r.created_at, true)}</td>
        <td><div class="text-sm">${esc(r.user_name || "")}</div><div class="font-mono text-xs text-slate-500">${esc(r.phone || "")}</div></td>
        <td class="max-w-[28rem] whitespace-normal text-xs"><span class="font-semibold">${esc(r.title || "")}:</span> ${esc(r.message)}
          ${r.error ? `<div class="mt-0.5 text-[11px] text-amber-700">Textbelt: ${esc(r.error)} → logged to demo console</div>` : ""}</td>
        <td class="text-xs capitalize">${esc(r.provider || "")}</td><td>${badge(r.status)}</td></tr>`).join("")
        || `<tr><td colspan="5" class="py-8 text-center text-slate-500">No SMS sent yet.</td></tr>`}</tbody></table></div>`;
    $("#log-updated", el).textContent = `Auto-refreshing · ${new Date().toLocaleTimeString()}`;
  }

  $("#test-form", el).addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = e.currentTarget.querySelector("button[type=submit]");
    setBusy(btn, true, "Sending…");
    try {
      const r = await api("/admin/sms/test", { method: "POST", body: formData(e.currentTarget) });
      toast(r.status === "sent" ? `Sent via Textbelt (quota left: ${r.quota_remaining ?? "?"})` : r.status === "demo" ? "Logged to the demo console (no credits used)." : `Textbelt failed (${r.textbelt_error}) - logged to demo console.`, r.status === "failed" ? "error" : "success");
      await load();
    } catch (err) { toast(err.message, "error"); }
    setBusy(btn, false);
  });

  await load();
  const timer = setInterval(() => { if (!document.hidden) load().catch(() => {}); }, 10000);
  return () => clearInterval(timer);
}
