import { useState, type FormEvent } from "react";

import { adminFetch, AdminApiError } from "../api";
import type { LoginResult } from "../types";

interface LoginViewProps {
  onLogin: (result: LoginResult) => void;
}

export function LoginView({ onLogin }: LoginViewProps) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await adminFetch<LoginResult>("/auth/login", null, {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), password }),
      });
      if (!result.user.isSuperadmin) {
        setError("Akun ini bukan superadmin.");
        return;
      }
      onLogin(result);
    } catch (cause) {
      setError(cause instanceof AdminApiError ? cause.message : "Login gagal.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <div className="panel login-card">
        <h2>Admin Dashboard</h2>
        <p className="muted" style={{ marginTop: 0 }}>
          Masuk dengan akun superadmin. Buat akun dengan perintah
          <code> python -m app.cli create-admin</code> di folder backend.
        </p>
        {error ? <div className="error">{error}</div> : null}
        <form onSubmit={handleSubmit} style={{ display: "grid", gap: 12, marginTop: 12 }}>
          <label className="field">
            Email
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="field">
            Kata sandi
            <input
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <button className="button" type="submit" disabled={busy}>
            {busy ? "Memproses..." : "Masuk"}
          </button>
        </form>
      </div>
    </div>
  );
}
