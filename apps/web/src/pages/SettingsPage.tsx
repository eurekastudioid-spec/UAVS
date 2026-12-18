import { useState, type FormEvent } from "react";
import {
  CircleAlert,
  CircleCheck,
  Database,
  Info,
  RefreshCw,
  RotateCcw,
  Save,
  Server,
  ShieldCheck,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { CURRENT_PROJECT_SCHEMA_VERSION } from "@satset/project-schema";
import { APP_NAME, RELEASE_STAGE } from "@satset/shared-types";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  cn,
} from "@satset/ui";

import { AuthPanel } from "../components/AuthPanel";
import { describeApiError } from "../lib/errors";
import { useHealthQuery, HEALTH_QUERY_KEY } from "../lib/health";
import { dialectLabel } from "../lib/format";
import {
  DEFAULT_WEB_API_BASE_URL,
  isValidApiBaseUrl,
  useSettingsStore,
} from "../stores/settings";

export function SettingsPage() {
  const savedBaseUrl = useSettingsStore((state) => state.apiBaseUrl);
  const setApiBaseUrl = useSettingsStore((state) => state.setApiBaseUrl);
  const resetApiBaseUrl = useSettingsStore((state) => state.resetApiBaseUrl);
  const queryClient = useQueryClient();
  const { data, error, isFetching, refetch } = useHealthQuery();

  const [draft, setDraft] = useState(savedBaseUrl);
  const [savedNotice, setSavedNotice] = useState(false);

  const trimmedDraft = draft.trim();
  const normalizedDraft = trimmedDraft.replace(/\/+$/, "");
  const isValid = isValidApiBaseUrl(draft);
  const isDirty = isValid && normalizedDraft !== savedBaseUrl;
  const isDefault = savedBaseUrl === DEFAULT_WEB_API_BASE_URL && draft === DEFAULT_WEB_API_BASE_URL;
  const showFormatError = !isValid && trimmedDraft.length > 0;

  function refreshHealth() {
    void queryClient.invalidateQueries({ queryKey: [HEALTH_QUERY_KEY] });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!isValid) {
      return;
    }
    setApiBaseUrl(normalizedDraft);
    setDraft(normalizedDraft);
    setSavedNotice(true);
    refreshHealth();
  }

  function handleReset() {
    resetApiBaseUrl();
    setDraft(DEFAULT_WEB_API_BASE_URL);
    setSavedNotice(true);
    refreshHealth();
  }

  const connection = isFetching
    ? { label: "Memeriksa koneksi...", variant: "neutral" as const }
    : error
      ? { label: "Tidak terhubung", variant: "danger" as const }
      : data?.health.status === "ok"
        ? { label: "Terhubung dan sehat", variant: "success" as const }
        : data
          ? { label: "Terhubung, perlu perhatian", variant: "warning" as const }
          : { label: "Belum diuji", variant: "neutral" as const };

  return (
    <div className="space-y-6">
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-[0.22em] text-studio-400">
          Konfigurasi web shell
        </p>
        <h2 className="mt-1 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
          Pengaturan koneksi
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-studio-300">
          Web shell membaca status backend melalui alamat API di bawah. Perubahan disimpan di
          browser ini dan langsung dipakai untuk semua permintaan berikutnya.
        </p>
      </div>

      <AuthPanel />

      <div className="grid gap-5 xl:grid-cols-[1.35fr_0.9fr]">
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <CardTitle>Alamat backend API</CardTitle>
                <CardDescription>
                  Gunakan path relatif untuk proxy web, atau URL lengkap untuk backend terpisah.
                </CardDescription>
              </div>
              <Badge variant={connection.variant} aria-live="polite">
                {connection.label}
              </Badge>
            </div>
          </CardHeader>

          <form onSubmit={handleSubmit} noValidate>
            <CardContent className="space-y-4">
              <div>
                <label htmlFor="api-base-url" className="text-sm font-medium text-studio-100">
                  Base URL API
                </label>
                <input
                  id="api-base-url"
                  name="apiBaseUrl"
                  type="text"
                  inputMode="url"
                  autoComplete="off"
                  spellCheck={false}
                  value={draft}
                  onChange={(event) => {
                    setDraft(event.target.value);
                    setSavedNotice(false);
                  }}
                  aria-invalid={showFormatError}
                  aria-describedby="api-base-url-help api-base-url-error"
                  placeholder="/api/v1"
                  className={cn(
                    "mt-2 h-11 w-full rounded-xl border bg-studio-950/70 px-4 font-mono text-sm text-studio-100 outline-none transition-colors placeholder:text-studio-500 focus:border-sky-400/70 focus:ring-2 focus:ring-sky-400/20",
                    showFormatError ? "border-rose-400/60" : "border-studio-600",
                  )}
                />
                <p id="api-base-url-help" className="mt-2 text-xs leading-relaxed text-studio-400">
                  Alamat aktif saat ini:{" "}
                  <code className="rounded bg-studio-800 px-1.5 py-0.5 text-[11px] text-sky-300">
                    {savedBaseUrl}
                  </code>
                </p>
                {showFormatError ? (
                  <p
                    id="api-base-url-error"
                    role="alert"
                    className="mt-2 flex items-center gap-1.5 text-xs text-rose-300"
                  >
                    <CircleAlert className="h-3.5 w-3.5 shrink-0" aria-hidden />
                    Gunakan path yang diawali “/” atau URL lengkap yang diawali http:// atau https://.
                  </p>
                ) : null}
              </div>

              <div className="rounded-xl border border-studio-700/70 bg-studio-900/50 p-4">
                <div className="flex items-start gap-2.5">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" aria-hidden />
                  <div className="min-w-0 space-y-2 text-xs leading-relaxed text-studio-300">
                    <p className="font-medium text-studio-200">Contoh alamat yang benar</p>
                    <p>
                      <code className="text-sky-300">/api/v1</code> — default web. Vite memproksikan
                      permintaan ke <code className="text-studio-200">http://127.0.0.1:8000</code>{" "}
                      saat pengembangan, dan nginx melakukannya di Docker.
                    </p>
                    <p>
                      <code className="text-sky-300">http://127.0.0.1:8000/api/v1</code> — backend
                      lokal yang diakses langsung.
                    </p>
                    <p>
                      <code className="text-sky-300">https://api.domain-anda.com/api/v1</code> —
                      backend di server dengan HTTPS.
                    </p>
                  </div>
                </div>
              </div>

              {error ? (
                <div
                  role="alert"
                  className="rounded-xl border border-rose-400/25 bg-rose-500/[0.07] p-3.5"
                >
                  <p className="text-sm font-medium text-rose-100">
                    {describeApiError(error).title}
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-studio-300">
                    {describeApiError(error).message}
                  </p>
                </div>
              ) : null}
            </CardContent>

            <CardFooter className="flex flex-wrap gap-2.5">
              <Button type="submit" disabled={!isDirty}>
                <Save className="h-4 w-4" aria-hidden />
                Simpan alamat
              </Button>
              <Button
                variant="secondary"
                disabled={isFetching}
                onClick={() => void refetch()}
              >
                <RefreshCw
                  className={cn("h-4 w-4", isFetching && "animate-spin")}
                  aria-hidden
                />
                {isFetching ? "Menguji..." : "Uji koneksi"}
              </Button>
              <Button variant="ghost" disabled={isDefault} onClick={handleReset}>
                <RotateCcw className="h-4 w-4" aria-hidden />
                Reset ke default
              </Button>
              <span
                role="status"
                aria-live="polite"
                className="flex w-full items-center gap-1.5 text-xs text-emerald-300 sm:w-auto sm:pl-2"
              >
                {savedNotice ? (
                  <>
                    <CircleCheck className="h-3.5 w-3.5" aria-hidden />
                    Alamat tersimpan dan dipakai sekarang.
                  </>
                ) : null}
              </span>
            </CardFooter>
          </form>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Status backend saat ini</CardTitle>
              <CardDescription>Ringkasan hasil pemeriksaan terakhir.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              <SummaryRow
                icon={Server}
                label="Layanan"
                value={data && !error ? `${data.health.service} v${data.health.version}` : "Tidak tersedia"}
              />
              <SummaryRow
                icon={Database}
                label="Database"
                value={
                  data && !error && data.health.database.connected
                    ? `${dialectLabel(data.health.database.dialect)} · revisi ${
                        data.health.database.schema_revision ?? "belum ada"
                      }`
                    : "Tidak tersambung"
                }
              />
              <SummaryRow
                icon={ShieldCheck}
                label="Kontrak proyek"
                value={`schemaVersion ${CURRENT_PROJECT_SCHEMA_VERSION}`}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Informasi aplikasi</CardTitle>
              <CardDescription>Kontrak yang dipakai web shell ini.</CardDescription>
            </CardHeader>
            <CardContent>
              <dl className="divide-y divide-studio-700/60 text-sm">
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-studio-400">Produk</dt>
                  <dd className="text-right font-medium text-studio-100">{APP_NAME}</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-studio-400">Tahap rilis</dt>
                  <dd>
                    <Badge variant="info">{RELEASE_STAGE}</Badge>
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-studio-400">Versi web shell</dt>
                  <dd className="font-mono text-xs text-studio-200">0.1.0</dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-studio-400">Skema proyek</dt>
                  <dd className="font-mono text-xs text-studio-200">
                    v{CURRENT_PROJECT_SCHEMA_VERSION}
                  </dd>
                </div>
              </dl>
              <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-400/20 bg-amber-400/[0.06] p-3.5">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden />
                <p className="text-xs leading-relaxed text-studio-300">
                  Autentikasi dan lisensi tersedia. Untuk deployment publik, isi AUTH_SECRET dan
                  AUTH_REQUIRED=true di backend. Tanpa AUTH_REQUIRED=true, workspace lokal tanpa
                  login tetap dipakai untuk pengembangan.
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}

function SummaryRow({
  icon: Icon,
  label,
  value,
}: {
  icon: typeof Server;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3">
      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-studio-800 text-sky-300">
        <Icon className="h-4 w-4" aria-hidden />
      </span>
      <div className="min-w-0">
        <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-studio-400">
          {label}
        </p>
        <p className="mt-0.5 break-words text-sm font-medium text-studio-100">{value}</p>
      </div>
    </div>
  );
}
