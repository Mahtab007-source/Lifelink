// Feature 10: AI Tool #2 - Donor eligibility & health screener (form + chat).
import { api } from "../api.js";
import { $, badge, esc, fmtDate, formData, setBusy, toast } from "../ui.js";

const QUESTIONS = [
  ["feeling_unwell", "I'm not feeling well today"],
  ["fever_or_infection_14d", "Fever, cold or infection in the last 14 days"],
  ["on_antibiotics", "Currently taking antibiotics"],
  ["tattoo_or_piercing_6m", "Tattoo or piercing in the last 6 months"],
  ["surgery_6m", "Major surgery in the last 6 months"],
  ["malaria_or_dengue_6m", "Malaria or dengue in the last 6 months"],
  ["pregnant_or_breastfeeding", "Pregnant or breastfeeding"],
  ["alcohol_24h", "Alcohol in the last 24 hours"],
  ["poor_sleep", "Slept less than 6 hours last night"],
];
const CONDITIONS = [
  ["hiv_hepatitis", "HIV / Hepatitis B or C"], ["cancer", "Cancer"], ["heart_disease", "Heart disease"],
  ["bleeding_disorder", "Bleeding disorder"], ["diabetes_insulin", "Diabetes on insulin"], ["epilepsy", "Epilepsy"],
];
const PROVIDER_LABEL = { gemini: "Google Gemini", groq: "Groq (Llama)", fallback: "Built-in rules engine" };

// Minimal, safe markdown: escape first, then **bold** and line breaks.
const md = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");

export default async function screenerView(view) {
  const el = document.createElement("div");
  view.replaceChildren(el);
  const status = await api("/screener/status");
  const history = [];
  let lastAnswers = null;

  el.innerHTML = `
    <div class="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div><h1>Eligibility & health screener</h1><p class="text-sm text-slate-500">Check whether you can donate today. The verdict always comes from fixed medical rules; the assistant explains it.</p></div>
      <span class="badge bg-slate-100 text-slate-700">Assistant: ${esc(PROVIDER_LABEL[status.provider] || status.provider)}</span>
    </div>
    <div class="grid gap-4 lg:grid-cols-2">
      <form class="card flex flex-col gap-4" id="screen-form" novalidate>
        <h2>Quick screening form</h2>
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div><label class="label" for="age">Age</label><input class="input" id="age" name="age" type="number" min="10" max="100" required></div>
          <div><label class="label" for="weight_kg">Weight (kg)</label><input class="input" id="weight_kg" name="weight_kg" type="number" min="20" max="250" step="0.5" required></div>
          <div><label class="label" for="sex">Sex</label><select class="input" id="sex" name="sex"><option value="">—</option><option value="male">Male</option><option value="female">Female</option><option value="other">Other</option></select></div>
          <div><label class="label" for="hemoglobin">Hb (g/dL)</label><input class="input" id="hemoglobin" name="hemoglobin" type="number" min="3" max="25" step="0.1" placeholder="optional"></div>
        </div>
        <div><label class="label" for="last_donation_date">Last donation (leave empty to use your record)</label><input class="input" id="last_donation_date" name="last_donation_date" type="date"></div>
        <fieldset><legend class="label">In the recent past…</legend>
          <div class="grid gap-1.5 sm:grid-cols-2">${QUESTIONS.map(([k, l]) => `<label class="flex items-start gap-2 text-sm"><input type="checkbox" name="${k}" class="mt-0.5 accent-brand-600">${esc(l)}</label>`).join("")}</div>
        </fieldset>
        <fieldset><legend class="label">Have you ever had…</legend>
          <div class="grid gap-1.5 sm:grid-cols-2">${CONDITIONS.map(([k, l]) => `<label class="flex items-start gap-2 text-sm"><input type="checkbox" name="chronic_conditions[]" value="${k}" class="mt-0.5 accent-brand-600">${esc(l)}</label>`).join("")}</div>
        </fieldset>
        <button class="btn-primary" type="submit">Check my eligibility</button>
        <div id="result"></div>
      </form>

      <section class="card flex h-[640px] flex-col p-0">
        <div class="border-b border-slate-100 px-5 py-3"><h2>Ask the screener</h2><p class="text-xs text-slate-500">e.g. "I had dengue in March, can I donate?" · Bangla is fine too.</p></div>
        <div id="chat-log" class="flex flex-1 flex-col gap-3 overflow-y-auto px-5 py-4" aria-live="polite">
          <div class="max-w-[85%] rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-2.5 text-sm">Hi! I can help you check whether you're able to donate blood. Ask me anything, or fill in the form and I'll explain your result.</div>
        </div>
        <form id="chat-form" class="flex gap-2 border-t border-slate-100 p-3">
          <label for="chat-input" class="sr-only">Message</label>
          <input id="chat-input" class="input" maxlength="2000" placeholder="Type your question…" autocomplete="off">
          <button class="btn-primary" type="submit">Send</button>
        </form>
        <p class="px-5 pb-3 text-[11px] text-slate-400">${esc(status.disclaimer)}</p>
      </section>
    </div>`;

  const form = $("#screen-form", el);
  const log = $("#chat-log", el);

  function bubble(text, who, source) {
    const div = document.createElement("div");
    div.className = who === "user"
      ? "ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-brand-600 px-4 py-2.5 text-sm text-white"
      : "max-w-[85%] rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-2.5 text-sm";
    div.innerHTML = md(text) + (source ? `<div class="mt-1 text-[10px] uppercase tracking-wide text-slate-400">${esc(PROVIDER_LABEL[source] || source)}</div>` : "");
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    return div;
  }

  async function ask(text) {
    history.push({ role: "user", content: text });
    bubble(text, "user");
    const typing = bubble("…", "assistant");
    try {
      const res = await api("/screener/chat", { method: "POST", body: { messages: history.slice(-20), answers: lastAnswers } });
      typing.remove();
      history.push({ role: "assistant", content: res.reply });
      bubble(res.reply, "assistant", res.source);
    } catch (err) {
      typing.remove();
      history.pop();
      toast(err.message, "error");
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const d = formData(form);
    if (d.age === null || d.weight_kg === null) return toast("Please enter your age and weight.", "error");
    const body = { ...d, sex: d.sex || null, last_donation_date: d.last_donation_date || null };
    const btn = form.querySelector("button[type=submit]");
    setBusy(btn, true, "Checking…");
    try {
      const r = await api("/screener/assess", { method: "POST", body });
      lastAnswers = body;
      const tone = { eligible: "border-emerald-200 bg-emerald-50", temporarily_deferred: "border-amber-200 bg-amber-50", not_eligible: "border-red-200 bg-red-50" }[r.verdict];
      $("#result", el).innerHTML = `
        <div class="rounded-xl border p-4 ${tone}">
          <div class="flex flex-wrap items-center gap-2">${badge(r.verdict)}${r.next_eligible_date ? `<span class="text-sm">Eligible from <strong>${fmtDate(r.next_eligible_date)}</strong></span>` : ""}</div>
          <p class="mt-2 text-sm">${esc(r.summary)}</p>
          <ul class="mt-3 flex flex-col gap-1.5">${r.checks.map((c) => `<li class="flex items-start gap-2 text-sm">${badge(c.status)}<span>${esc(c.message)}</span></li>`).join("")}</ul>
          <ul class="mt-3 list-inside list-disc text-xs text-slate-600">${r.advice.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>
          <button type="button" class="btn-secondary btn-sm mt-3" id="explain">Ask the assistant to explain</button>
        </div>`;
      $("#explain", el).addEventListener("click", () => ask("Please explain my screening result and what I should do next."));
    } catch (err) { toast(err.message, "error"); }
    setBusy(btn, false);
  });

  $("#chat-form", el).addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#chat-input", el);
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    ask(text);
  });
}
