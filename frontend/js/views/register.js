import { api, auth } from "../api.js";
import { $, areaOptions, formData, getLocation, groupOptions, setBusy, toast } from "../ui.js";

export default async function registerView(el, { navigate }) {
  el.innerHTML = `
    <div class="mb-6 text-center">
      <h1>Create your LifeLink account</h1>
      <p class="mt-1 text-sm text-slate-500">Donors save lives. Recipients find help fast.</p>
    </div>
    <form class="card flex flex-col gap-4" id="reg-form" novalidate>
      <fieldset>
        <legend class="label">I want to…</legend>
        <div class="grid grid-cols-2 gap-2">
          <label class="cursor-pointer rounded-xl border-2 border-slate-200 p-3 has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
            <input type="radio" name="role" value="donor" class="sr-only" checked>
            <div class="font-semibold">Donate blood</div><div class="text-xs text-slate-500">Register as a donor</div>
          </label>
          <label class="cursor-pointer rounded-xl border-2 border-slate-200 p-3 has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
            <input type="radio" name="role" value="recipient" class="sr-only">
            <div class="font-semibold">Request blood</div><div class="text-xs text-slate-500">Patient / family / hospital</div>
          </label>
        </div>
      </fieldset>
      <div class="grid gap-4 sm:grid-cols-2">
        <div class="sm:col-span-2"><label class="label" for="name">Full name</label><input class="input" id="name" name="name" autocomplete="name" required minlength="2"></div>
        <div><label class="label" for="email">Email</label><input class="input" id="email" name="email" type="email" autocomplete="email" required></div>
        <div><label class="label" for="phone">Mobile number</label><input class="input" id="phone" name="phone" type="tel" placeholder="01XXXXXXXXX" autocomplete="tel"></div>
        <div><label class="label" for="password">Password</label><input class="input" id="password" name="password" type="password" minlength="8" autocomplete="new-password" required><p class="mt-1 text-xs text-slate-500">At least 8 characters</p>
          <label class="mt-1 inline-flex cursor-pointer items-center gap-2 text-sm text-slate-600"><input type="checkbox" id="show-password" class="h-4 w-4 accent-brand-600"> Show password</label></div>
        <div><label class="label" for="blood_group">Blood group <span id="bg-req" class="text-brand-600">*</span></label><select class="input" id="blood_group" name="blood_group"><option value="">Select…</option>${groupOptions()}</select></div>
        <div class="sm:col-span-2">
          <label class="label" for="area">Location</label>
          <div class="flex gap-2">
            <select class="input" id="area">${areaOptions()}</select>
            <button type="button" class="btn-secondary shrink-0" id="gps-btn" title="Use my current location">📍 GPS</button>
          </div>
          <p class="mt-1 text-xs text-slate-500" id="loc-hint">Used to alert you about nearby emergencies.</p>
        </div>
      </div>
      <p class="hidden rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" id="reg-error" role="alert"></p>
      <button class="btn-primary w-full" type="submit">Create account</button>
      <p class="text-center text-sm text-slate-500">Already registered? <a class="font-semibold text-brand-700 hover:underline" href="#/login">Log in</a></p>
    </form>`;

  const form = $("#reg-form", el);
  let coords = null;
  let locationName = "";
  const hint = $("#loc-hint", el);
  $("#show-password", el).addEventListener("change", (e) => {
    form.password.type = e.target.checked ? "text" : "password";
  });

  form.querySelectorAll("input[name=role]").forEach((r) => r.addEventListener("change", () => {
    $("#bg-req", el).classList.toggle("hidden", formData(form).role !== "donor");
  }));
  $("#area", el).addEventListener("change", (e) => {
    const opt = e.target.selectedOptions[0];
    coords = e.target.value ? e.target.value.split(",").map(Number) : null;
    locationName = opt?.dataset.name ? `${opt.dataset.name}, Dhaka` : "";
  });
  $("#gps-btn", el).addEventListener("click", async (e) => {
    setBusy(e.currentTarget, true, "Locating…");
    const pos = await getLocation();
    setBusy(e.currentTarget, false);
    if (!pos) { toast("Couldn't get your location - please choose your area instead.", "error"); return; }
    coords = pos;
    locationName = locationName || "Current location";
    hint.textContent = `GPS location set (${pos[0].toFixed(4)}, ${pos[1].toFixed(4)}).`;
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const d = formData(form);
    const errEl = $("#reg-error", el);
    const body = {
      name: d.name, email: d.email, password: d.password, role: d.role,
      phone: d.phone || null, blood_group: d.blood_group || null,
      location: locationName || null,
      latitude: coords ? coords[0] : null, longitude: coords ? coords[1] : null,
    };
    if (d.role === "donor" && !body.blood_group) { errEl.textContent = "Donors must choose a blood group."; errEl.classList.remove("hidden"); return; }
    const btn = form.querySelector("button[type=submit]");
    setBusy(btn, true, "Creating account…");
    try {
      const res = await api("/auth/register", { method: "POST", body });
      auth.set(res.access_token, res.user);
      toast(d.role === "donor" ? "Account created! An admin will approve your donor profile shortly." : "Account created!", "success");
      navigate("/dashboard");
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
      setBusy(btn, false);
    }
  });
}
