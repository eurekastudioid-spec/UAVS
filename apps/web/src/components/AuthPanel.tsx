import { useEffect, useState, type FormEvent } from "react";
import { CircleAlert, CircleCheck, KeyRound, LogIn, LogOut, UserPlus } from "lucide-react";
import type { AuthMeResponse, LicenseSummary } from "@satset/api-client";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  cn,
} from "@satset/ui";

import { describeApiError } from "../lib/errors";
import { useStudioApi } from "../lib/projects";
import { useSettingsStore } from "../stores/settings";

const inputClass =
  "mt-1.5 h-10 w-full rounded-xl border border-studio-600 bg-studio-950/70 px-3.5 text-sm text-studio-100 outline-none transition-colors placeholder:text-studio-500 focus:border-sky-400/70 focus:ring-2 focus:ring-sky-400/20";

function statusVariant(status: string): "success" | "warning" | "danger" | "neutral" {
  if (status === "active" || status === "trialing") {
    return status === "trialing" ? "warning" : "success";
  }
  if (status === "revoked" || status === "expired" || status === "suspended") {
    return "danger";
  }
  return "neutral";
}

function formatDate(value: string | null): string {
  if (!value) {
    return "tidak ada";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("id-ID");
}

function limitLabel(value: number | null): string {
  return value === null ? "tanpa batas" : String(value);
}

export function AuthPanel() {
  const api = useStudioApi();
  const token = useSettingsStore((state) => state.authToken);
  const setAuthToken = useSettingsStore((state) => state.setAuthToken);

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [me, setMe] = useState<AuthMeResponse | null>(null);
  const [licenseKey, setLicenseKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setMe(null);
      return;
    }
    let cancelled = false;
    setBusy(true);
    api
      .getMe()
      .then((result) => {
        if (!cancelled) {
          setMe(result);
          setError(null);
        }
      })
      .catch((cause: unknown) => {
        if (cancelled) {
          return;
        }
        setError(describeApiError(cause).message);
        if (typeof cause === "object" && cause !== null && "status" in cause && cause.status === 401) {
          setAuthToken(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setBusy(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [api, token, setAuthToken]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const result =
        mode === "login"
          ? await api.login({ email: email.trim(), password })
          : await api.register({
              email: email.trim(),
              password,
              displayName: displayName.trim(),
              organizationName: organizationName.trim(),
            });
      setAuthToken(result.token);
      setMe({
        user: result.user,
        organization: result.organization,
        organizations: result.organizations,
        license: result.license,
      });
      setPassword("");
      setNotice(mode === "login" ? "Berhasil masuk." : "Akun dan organisasi dibuat.");
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleActivate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!licenseKey.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const summary: LicenseSummary = await api.activateLicense(licenseKey.trim());
      setMe((previous) => (previous ? { ...previous, license: summary } : previous));
      setLicenseKey("");
      setNotice("Lisensi diaktifkan.");
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setBusy(true);
    try {
      await api.logout();
    } catch {
      // The local token is still cleared when the server cannot be reached.
    } finally {
      setAuthToken(null);
      setMe(null);
      setError(null);
      setNotice("Keluar dari akun.");
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle>Akun dan lisensi</CardTitle>
            <CardDescription>
              Masuk untuk memakai organisasi berlisensi. Token disimpan di browser ini.
            </CardDescription>
          </div>
          {me ? <Badge variant="success">Masuk</Badge> : <Badge variant="neutral">Belum masuk</Badge>}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-rose-400/25 bg-rose-500/[0.07] p-3.5 text-xs leading-relaxed text-rose-100"
          >
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            {error}
          </p>
        ) : null}
        {notice ? (
          <p
            role="status"
            className="flex items-start gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/[0.07] p-3.5 text-xs leading-relaxed text-emerald-100"
          >
            <CircleCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            {notice}
          </p>
        ) : null}

        {!token || !me ? (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="inline-flex rounded-xl border border-studio-600 bg-studio-900/60 p-1">
              {(["login", "register"] as const).map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => {
                    setMode(item);
                    setError(null);
                  }}
                  className={cn(
                    "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors",
                    mode === item
                      ? "bg-sky-500/20 text-sky-200"
                      : "text-studio-300 hover:text-studio-100",
                  )}
                >
                  {item === "login" ? "Masuk" : "Daftar"}
                </button>
              ))}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block text-sm text-studio-200">
                Email
                <input
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className={inputClass}
                />
              </label>
              <label className="block text-sm text-studio-200">
                Kata sandi
                <input
                  type="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  required
                  minLength={mode === "register" ? 8 : 1}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className={inputClass}
                />
              </label>
              {mode === "register" ? (
                <>
                  <label className="block text-sm text-studio-200">
                    Nama Anda
                    <input
                      type="text"
                      autoComplete="name"
                      required
                      value={displayName}
                      onChange={(event) => setDisplayName(event.target.value)}
                      className={inputClass}
                    />
                  </label>
                  <label className="block text-sm text-studio-200">
                    Nama organisasi
                    <input
                      type="text"
                      required
                      value={organizationName}
                      onChange={(event) => setOrganizationName(event.target.value)}
                      className={inputClass}
                    />
                  </label>
                </>
              ) : null}
            </div>
            <Button type="submit" disabled={busy}>
              {mode === "login" ? (
                <LogIn className="h-4 w-4" aria-hidden />
              ) : (
                <UserPlus className="h-4 w-4" aria-hidden />
              )}
              {busy ? "Memproses..." : mode === "login" ? "Masuk" : "Daftar dan mulai trial"}
            </Button>
          </form>
        ) : (
          <div className="space-y-4">
            <div className="rounded-xl border border-studio-700/70 bg-studio-900/50 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-medium text-studio-100">{me.user.displayName}</p>
                  <p className="text-xs text-studio-400">
                    {me.user.email} · {me.organization.name} ({me.organization.role})
                  </p>
                </div>
                <Badge variant={statusVariant(me.license.status)}>
                  {me.license.planLabel} · {me.license.status}
                </Badge>
              </div>
              <dl className="mt-3 grid gap-2 text-xs text-studio-300 sm:grid-cols-2">
                <div>
                  Proyek: {me.license.usage.projects} / {limitLabel(me.license.maxProjects)}
                </div>
                <div>
                  Perangkat: {me.license.usage.devices} / {limitLabel(me.license.maxDevices)}
                </div>
                <div>
                  Render bulan ini: {me.license.usage.rendersThisMonth} /{" "}
                  {limitLabel(me.license.maxRendersPerMonth)}
                </div>
                <div>
                  {me.license.status === "trialing"
                    ? `Trial berakhir: ${formatDate(me.license.trialEndsAt)}`
                    : `Kedaluwarsa: ${formatDate(me.license.expiresAt)}`}
                </div>
              </dl>
              {!me.license.valid ? (
                <p className="mt-3 text-xs text-rose-200">
                  Lisensi tidak aktif. Fitur yang dibatasi paket tidak dapat dipakai sampai lisensi
                  diaktifkan.
                </p>
              ) : null}
            </div>

            <form onSubmit={handleActivate} className="flex flex-wrap items-end gap-2.5">
              <label className="min-w-[220px] flex-1 text-sm text-studio-200">
                Kunci lisensi
                <input
                  type="text"
                  value={licenseKey}
                  onChange={(event) => setLicenseKey(event.target.value)}
                  placeholder="SATSET-XXXX-XXXX-XXXX-XXXX"
                  spellCheck={false}
                  className={cn(inputClass, "font-mono text-xs uppercase")}
                />
              </label>
              <Button type="submit" disabled={busy || !licenseKey.trim()}>
                <KeyRound className="h-4 w-4" aria-hidden />
                Aktifkan
              </Button>
              <Button
                type="button"
                variant="secondary"
                onClick={() => void handleLogout()}
                disabled={busy}
              >
                <LogOut className="h-4 w-4" aria-hidden />
                Keluar
              </Button>
            </form>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
