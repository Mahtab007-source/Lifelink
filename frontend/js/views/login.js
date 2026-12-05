import { api, auth } from "../api.js";
import { $, esc, formData, setBusy, toast } from "../ui.js";

const DEMO = [
  ["Admin", "admin@blooddonation.com", "Admin@12345"],
  ["Donor", "donor@example.com", "Password@123"],
  ["Recipient", "recipient@example.com", "Password@123"],
];

export default async function loginView(el, { navigate }) {
  el.innerHTML = `
    <div class="mb-6 text-center">
      <svg class="mx-auto h-12 w-12 text-brand-600" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2s7 7.6 7 12.5A7 7 0 0 1 5 14.5C5 9.6 12 2 12 2z"/></svg>
      <h1 class="mt-3">Welcome to Life<span class="text-brand-600">Link</span></h1>
      <p class="mt-1 text-sm text-slate-500">Dhaka's blood donation network</p>
    </div>
    <form class="card flex flex-col gap-4" id="login-form" novalidate>
      <div><label class="label" for="email">Email</label><input class="input" id="email" name="email" type="email" autocomplete="email" required></div>
      <div><label class="label" for="password">Password</label><input class="input" id="password" name="password" type="password" autocomplete="current-password" required>
        <label class="mt-2 inline-flex cursor-pointer items-center gap-2 text-sm text-slate-600"><input type="checkbox" id="show-password" class="h-4 w-4 accent-brand-600"> Show password</label></div>
      <p class="hidden rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" id="login-error" role="alert"></p>
      <button class="btn-primary w-full" type="submit">Log in</button>
      <p class="text-center text-sm text-slate-500">New here? <a class="font-semibold text-brand-700 hover:underline" href="#/register">Create an account</a></p>
    </form>
    <div class="mt-4 rounded-2xl border border-dashed border-slate-300 bg-white/70 p-4">
      <div class="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Demo accounts (seed data)</div>
      <div class="flex flex-wrap gap-2">
        ${DEMO.map(([r, e, p]) => `<button type="button" class="btn-secondary btn-sm" data-email="${esc(e)}" data-pw="${esc(p)}">${r}</button>`).join("")}
      </div>
    </div>`;

  const form = $("#login-form", el);
  $("#show-password", el).addEventListener("change", (e) => {
    form.password.type = e.target.checked ? "text" : "password";
  });
  el.querySelectorAll("[data-email]").forEach((b) => b.addEventListener("click", () => {
    form.email.value = b.dataset.email;
    form.password.value = b.dataset.pw;
    form.requestSubmit();
  }));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const { email, password } = formData(form);
    const errEl = $("#login-error", el);
    if (!email || !password) { errEl.textContent = "Enter your email and password."; errEl.classList.remove("hidden"); return; }
    const btn = form.querySelector("button[type=submit]");
    setBusy(btn, true, "Logging in…");
    try {
      const res = await api("/auth/login", { method: "POST", body: { email, password } });
      auth.set(res.access_token, res.user);
      toast(`Welcome back, ${res.user.name.split(" ")[0]}!`, "success");
      navigate("/dashboard");
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
      setBusy(btn, false);
    }
  });
}
