import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, LockKeyhole } from "lucide-react";

import { ApiError } from "../../api/client";
import { submitRegistration } from "./api";
import type { RegistrationResponse } from "./types";

interface RegistrationFormProps {
  onSubmitted: (result: RegistrationResponse) => void;
  onBack: () => void;
}

export function RegistrationForm({ onSubmitted, onBack }: RegistrationFormProps) {
  const [form, setForm] = useState({
    student_id: "", full_name: "", gender: "", department: "", batch: "", password: "", confirm_password: "",
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  function change(field: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (form.password !== form.confirm_password) {
      setError("The passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const result = await submitRegistration(form);
      onSubmitted(result);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Registration could not be submitted.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit}>
      <div className="form-intro">
        <p className="eyebrow">STUDENT ONBOARDING</p>
        <h2>Create your account.</h2>
        <p>Enter your information exactly as it appears in the official university student roster.</p>
      </div>
      <div className="field-grid">
        <div className="field-full"><label className="field-label" htmlFor="reg-id">Official student ID</label><input className="text-input" id="reg-id" value={form.student_id} onChange={(event) => change("student_id", event.target.value)} required maxLength={50} /></div>
        <div className="field-full"><label className="field-label" htmlFor="reg-name">Full name</label><input className="text-input" id="reg-name" value={form.full_name} onChange={(event) => change("full_name", event.target.value)} required maxLength={200} autoComplete="name" /></div>
        <div><label className="field-label" htmlFor="reg-gender">Gender value in official roster</label><input className="text-input" id="reg-gender" value={form.gender} onChange={(event) => change("gender", event.target.value)} required maxLength={80} /></div>
        <div><label className="field-label" htmlFor="reg-batch">Batch</label><input className="text-input" id="reg-batch" value={form.batch} onChange={(event) => change("batch", event.target.value)} required maxLength={80} /></div>
        <div className="field-full"><label className="field-label" htmlFor="reg-department">Department</label><input className="text-input" id="reg-department" value={form.department} onChange={(event) => change("department", event.target.value)} required maxLength={150} /></div>
        <div><label className="field-label" htmlFor="reg-password">Choose a password</label><input className="text-input" id="reg-password" type="password" autoComplete="new-password" value={form.password} onChange={(event) => change("password", event.target.value)} required minLength={8} /></div>
        <div><label className="field-label" htmlFor="reg-confirm">Confirm password</label><input className="text-input" id="reg-confirm" type="password" autoComplete="new-password" value={form.confirm_password} onChange={(event) => change("confirm_password", event.target.value)} required minLength={8} /></div>
      </div>
      <div className="form-note"><LockKeyhole size={15} /> Your password is securely hashed. It is never stored in the registration request.</div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      <div className="form-actions">
        <button className="secondary-button" type="button" onClick={onBack}><ArrowLeft size={15} /> Back to sign in</button>
        <button className="primary-button" type="submit" disabled={submitting}>{submitting ? "Submitting…" : "Submit registration"}<ArrowRight size={16} /></button>
      </div>
      <p className="fine-print">A matching roster record does not automatically activate an account. Authorized student-services review is required.</p>
    </form>
  );
}
