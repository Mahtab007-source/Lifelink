// Admin: user management (roles, activation).
import { api, auth } from "../api.js";
import { $, badge, confirmDialog, esc, fmtDate, loading, toast } from "../ui.js";

export default async function adminUsersView(view) {
  const el = document.createElement("div");
  el.innerHTML = loading();
  view.replaceChildren(el);
  let role = "";

  async function render() {
    const users = await api("/admin/users/", { params: { role, limit: 100 } });
    el.innerHTML = `
      <div class="mb-4 flex flex-wrap items-end justify-between gap-3"><h1>Users</h1>
        <div class="flex gap-2">${["", "admin", "donor", "recipient"].map((r) => `<button class="chip ${r === role ? "on" : ""}" data-role="${r}">${r || "all"}</button>`).join("")}</div></div>
      <div class="table-wrap"><table class="table"><thead><tr><th>Name</th><th>Role</th><th>Group</th><th>Phone</th><th>Joined</th><th>Status</th><th class="text-right">Actions</th></tr></thead><tbody>
      ${users.map((u) => `<tr>
        <td><div class="font-semibold">${esc(u.name)}</div><div class="text-xs text-slate-500">${esc(u.email)}</div></td>
        <td class="capitalize">${esc(u.role)}</td><td>${esc(u.blood_group || "—")}</td><td>${esc(u.phone || "—")}</td><td class="text-xs">${fmtDate(u.created_at)}</td>
        <td>${u.is_active ? badge("available", "active") : badge("unavailable", "deactivated")}</td>
        <td><div class="flex justify-end gap-1.5">${u.id === auth.user.id ? '<span class="text-xs text-slate-400">you</span>' : `
          ${u.is_active ? `<button class="btn-secondary btn-sm" data-act="deactivate" data-id="${u.id}" data-name="${esc(u.name)}">Deactivate</button>`
                        : `<button class="btn-success btn-sm" data-act="activate" data-id="${u.id}">Activate</button>`}
          ${u.role !== "admin" ? `<button class="btn-ghost btn-sm" data-act="assign-admin" data-id="${u.id}" data-name="${esc(u.name)}">Make admin</button>` : ""}`}
        </div></td></tr>`).join("")}
      </tbody></table></div>`;
  }

  el.addEventListener("click", async (e) => {
    const chip = e.target.closest("[data-role]");
    if (chip) { role = chip.dataset.role; return render(); }
    const b = e.target.closest("[data-act]");
    if (!b) return;
    const { act, id, name } = b.dataset;
    if (act !== "activate" && !(await confirmDialog(act === "deactivate" ? `Deactivate ${name}?` : `Make ${name} an admin?`,
      act === "deactivate" ? "They will no longer be able to log in." : "Admins can manage all users, requests and stock.", { label: "Confirm", danger: act === "deactivate" }))) return;
    try { await api(`/admin/users/${id}/${act}`, { method: "POST" }); toast("User updated.", "success"); render(); }
    catch (err) { toast(err.message, "error"); }
  });
  await render();
}
