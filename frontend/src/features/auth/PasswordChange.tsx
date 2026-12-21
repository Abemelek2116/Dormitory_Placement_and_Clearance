import { useState, type FormEvent } from "react";
import { KeyRound } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";

interface PasswordChangeProps { onComplete: () => void; onCancel: () => void; }

export function PasswordChange({ onComplete, onCancel }: PasswordChangeProps) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError("");
    if (next !== confirm) { setError("The new passwords do not match."); return; }
    setBusy(true);
    try {
      await apiRequest("/api/v1/auth/password/change/", {
        method: "POST",
        json: { current_password: current, new_password: next, confirm_password: confirm },
      });
      onComplete();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Password change could not be completed.");
    } finally { setBusy(false); }
  }

  return (
    <section className="panel password-panel">
      <div className="panel-heading"><div><p className="eyebrow">ACCOUNT SECURITY</p><h2>Change password</h2></div><span className="panel-icon"><KeyRound size={18} /></span></div>
      <form className="staff-form" onSubmit={submit}>
        <div><label className="field-label" htmlFor="password-current">Current password</label><input className="text-input" id="password-current" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required /></div>
        <div className="field-grid">
          <div><label className="field-label" htmlFor="password-next">New password</label><input className="text-input" id="password-next" type="password" autoComplete="new-password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} required /></div>
          <div><label className="field-label" htmlFor="password-confirm">Confirm new password</label><input className="text-input" id="password-confirm" type="password" autoComplete="new-password" minLength={8} value={confirm} onChange={(e) => setConfirm(e.target.value)} required /></div>
        </div>
        {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
        <div className="form-actions"><button className="secondary-button" type="button" onClick={onCancel}>Cancel</button><button className="primary-button" type="submit" disabled={busy}>{busy ? "Updating…" : "Update password"}<KeyRound size={15} /></button></div>
      </form>
    </section>
  );
}
