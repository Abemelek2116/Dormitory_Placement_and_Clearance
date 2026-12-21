import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, LockKeyhole, UserRound } from "lucide-react";

import { ApiError } from "../../api/client";
import { login } from "./api";
import type { AuthUser } from "./types";

interface LoginFormProps {
  onAuthenticated: (user: AuthUser) => void;
  onRegister: () => void;
  onCheckStatus: () => void;
}

export function LoginForm({ onAuthenticated, onRegister, onCheckStatus }: LoginFormProps) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const user = await login(username.trim(), password);
      onAuthenticated(user);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Sign-in could not be completed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit}>
      <div className="form-intro">
        <p className="eyebrow">SECURE CAMPUS ACCESS</p>
        <h2>Welcome back.</h2>
        <p>Sign in with the account provided or activated by the university.</p>
      </div>
      <label className="field-label" htmlFor="login-username">Username or student ID</label>
      <div className="input-wrap">
        <UserRound size={17} aria-hidden="true" />
        <input id="login-username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required placeholder="Enter your ID" />
      </div>
      <label className="field-label" htmlFor="login-password">Password</label>
      <div className="input-wrap">
        <LockKeyhole size={17} aria-hidden="true" />
        <input id="login-password" type={showPassword ? "text" : "password"} autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required placeholder="Enter your password" />
        <button className="icon-button" type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword((current) => !current)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
      </div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      <button className="primary-button" type="submit" disabled={submitting}>
        {submitting ? "Signing in…" : "Sign in"}<ArrowRight size={16} />
      </button>
      <div className="auth-links">
        <button type="button" className="text-button" onClick={onRegister}>Create a student account</button>
        <button type="button" className="text-button" onClick={onCheckStatus}>Check registration status</button>
      </div>
    </form>
  );
}
