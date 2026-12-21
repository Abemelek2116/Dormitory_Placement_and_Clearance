import { useEffect, useState, type FormEvent } from "react";
import { Pencil, UserPlus, Users, X } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";
import type { AuthUser, UserRole } from "../auth/types";

interface StaffForm {
  username: string; first_name: string; last_name: string; email: string; role: Exclude<UserRole, "STUDENT">; password: string; is_active: boolean;
}

const emptyForm: StaffForm = { username: "", first_name: "", last_name: "", email: "", role: "PROCTOR", password: "", is_active: true };

export function StaffAccounts() {
  const [staff, setStaff] = useState<AuthUser[]>([]);
  const [form, setForm] = useState<StaffForm>(emptyForm);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<AuthUser | null>(null);

  async function load() {
    try {
      setStaff(await apiRequest<AuthUser[]>(apiEndpoints.staff));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not load staff accounts.");
    }
  }

  useEffect(() => { void load(); }, []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      if (editing) {
        const updates = {
          first_name: form.first_name,
          last_name: form.last_name,
          email: form.email,
          role: form.role,
          is_active: form.is_active,
        };
        await apiRequest(`${apiEndpoints.staff}${editing.id}/`, { method: "PATCH", json: updates });
        setMessage(`Staff account ${editing.username} updated.`);
        setEditing(null);
      } else {
        await apiRequest(apiEndpoints.staff, { method: "POST", json: form });
        setMessage("Staff account created.");
      }
      setForm(emptyForm); await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : editing ? "Could not update the staff account." : "Could not create the staff account.");
    } finally { setBusy(false); }
  }

  function beginEdit(user: AuthUser) {
    setEditing(user);
    setForm({
      username: user.username,
      first_name: user.first_name,
      last_name: user.last_name,
      email: user.email,
      role: user.role as Exclude<UserRole, "STUDENT">,
      password: "",
      is_active: user.is_active !== false,
    });
    setMessage(""); setError("");
  }

  async function togglePaymentVerifier(user: AuthUser) {
    const enabled = !user.can_verify_payment;
    const action = enabled ? "grant" : "revoke";
    if (!window.confirm(`${action === "grant" ? "Grant" : "Revoke"} separate receipt-verification permission for ${user.username}?`)) return;
    setError(""); setMessage("");
    try {
      await apiRequest(`${apiEndpoints.staff}${user.id}/`, {
        method: "POST",
        json: { action: "set_payment_verification", enabled },
      });
      setMessage(`Receipt-verification permission ${enabled ? "granted to" : "revoked from"} ${user.username}.`);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not update receipt-verification permission.");
    }
  }

  async function deactivate(user: AuthUser) {
    if (!window.confirm(`Deactivate ${user.username}? They will no longer be able to sign in.`)) return;
    setError("");
    try {
      await apiRequest(`${apiEndpoints.staff}${user.id}/`, { method: "POST", json: { action: "deactivate" } });
      await load();
    } catch (caught) { setError(caught instanceof ApiError ? caught.message : "Could not deactivate account."); }
  }

  return (
    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">AUTHORIZED PERSONNEL</p><h2>Staff accounts</h2></div><span className="panel-icon"><Users size={19} /></span></div>
      <form className="staff-form" onSubmit={save}>
        <div className="field-grid">
          <div><label className="field-label" htmlFor="staff-username">Username</label><input className="text-input" id="staff-username" required readOnly={Boolean(editing)} value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></div>
          <div><label className="field-label" htmlFor="staff-role">Role</label><select className="text-input" id="staff-role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as StaffForm["role"] })}><option value="PROCTOR">Block Proctor</option><option value="COORDINATOR">Coordinator</option><option value="SYSTEM_ADMIN">System Administrator</option></select></div>
          <div><label className="field-label" htmlFor="staff-first">First name</label><input className="text-input" id="staff-first" value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} /></div>
          <div><label className="field-label" htmlFor="staff-last">Last name</label><input className="text-input" id="staff-last" value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></div>
          <div><label className="field-label" htmlFor="staff-email">Email</label><input className="text-input" id="staff-email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
          {!editing && <div><label className="field-label" htmlFor="staff-password">Temporary password</label><input className="text-input" id="staff-password" type="password" autoComplete="new-password" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>}
          <div className="staff-active-control"><label className="field-label" htmlFor="staff-active">Account status</label><select className="text-input" id="staff-active" value={form.is_active ? "active" : "inactive"} onChange={(e) => setForm({ ...form, is_active: e.target.value === "active" })}><option value="active">Active</option><option value="inactive">Inactive</option></select></div>
        </div>
        <div className="request-actions"><button className="primary-button" type="submit" disabled={busy}>{busy ? "Saving…" : editing ? "Save changes" : "Create staff account"}{editing ? <Pencil size={15} /> : <UserPlus size={16} />}</button>{editing && <button className="secondary-button" type="button" onClick={() => { setEditing(null); setForm(emptyForm); }}><X size={14} /> Cancel edit</button>}</div>
      </form>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {message && <div className="form-alert form-alert-success" role="status">{message}</div>}
      <div className="history-block"><h3>Current staff accounts</h3>
        {staff.length === 0 ? <p className="muted-copy">No staff accounts have been created.</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Account</th><th>Role</th><th>Status</th><th>Receipt verification</th><th>Actions</th></tr></thead><tbody>
          {staff.map((user) => <tr key={user.id}><td><strong>{user.display_name}</strong><small>{user.username}</small></td><td>{user.role.replaceAll("_", " ")}</td><td><span className={`status-chip ${user.is_active === false ? "status-needs_review" : "status-approved"}`}>{user.is_active === false ? "INACTIVE" : "ACTIVE"}</span></td><td><span className={`status-chip ${user.can_verify_payment ? "status-approved" : "status-needs_review"}`}>{user.can_verify_payment ? "AUTHORIZED" : "NOT AUTHORIZED"}</span></td><td><div className="table-actions"><button className="text-button" type="button" onClick={() => beginEdit(user)}><Pencil size={12} /> Edit</button>{user.is_active !== false && !user.is_superuser && <button className="text-button" type="button" onClick={() => void togglePaymentVerifier(user)}>{user.can_verify_payment ? "Revoke verifier" : "Grant verifier"}</button>}{user.is_active !== false && <button className="text-button danger-text" type="button" onClick={() => void deactivate(user)}>Deactivate</button>}</div></td></tr>)}
        </tbody></table></div>}
      </div>
    </section>
  );
}
