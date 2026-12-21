import { useState, type FormEvent } from "react";
import { ArrowLeft, Search } from "lucide-react";

import { ApiError } from "../../api/client";
import { getRegistrationStatus } from "./api";
import type { RegistrationStatusResponse } from "./types";

interface RegistrationStatusProps { onBack: () => void; initialReference?: string; }

export function RegistrationStatus({ onBack, initialReference = "" }: RegistrationStatusProps) {
  const [reference, setReference] = useState(initialReference);
  const [result, setResult] = useState<RegistrationStatusResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setResult(null);
    setLoading(true);
    try {
      setResult(await getRegistrationStatus(reference.trim()));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not retrieve registration status.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-form">
      <div className="form-intro"><p className="eyebrow">REGISTRATION TRACKING</p><h2>Check your status.</h2><p>Enter the reference number returned after you submitted registration.</p></div>
      <form onSubmit={handleSubmit}>
        <label className="field-label" htmlFor="registration-reference">Registration reference</label>
        <input className="text-input" id="registration-reference" value={reference} onChange={(event) => setReference(event.target.value)} required placeholder="Paste your reference UUID" />
        <button className="primary-button button-spaced" type="submit" disabled={loading}>{loading ? "Checking…" : "Check status"}<Search size={16} /></button>
      </form>
      {result && <div className="status-result"><span className={`status-chip status-${result.status.toLowerCase()}`}>{result.status.replaceAll("_", " ")}</span><p>{result.message}</p><small>Submitted: {new Date(result.submitted_at).toLocaleString()}</small></div>}
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      <button className="text-button back-link" type="button" onClick={onBack}><ArrowLeft size={14} /> Back to sign in</button>
    </div>
  );
}
