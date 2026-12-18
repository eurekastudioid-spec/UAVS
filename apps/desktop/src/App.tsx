import { useEffect, useState, type ReactNode } from "react";
import { DeviceAgent, createFingerprint, type DeviceAgentState } from "./deviceAgent";
import {
  CircleAlert,
  CircleCheck,
  Clapperboard,
  Database,
  FolderOpen,
  FolderSearch,
  RefreshCw,
  Server,
  ShieldCheck,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";
import { ApiError, StudioApiClient } from "@satset/api-client";
import type { HealthResponse } from "@satset/shared-types";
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

const API_BASE_URL =
  (import.meta.env.VITE_DESKTOP_API_BASE_URL ?? "").trim() || "http://127.0.0.1:8000/api/v1";

const IS_TAURI_RUNTIME = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

function dialectLabel(dialect: string | null): string {
  if (dialect === "postgresql") {
    return "PostgreSQL";
  }
  if (dialect === "sqlite") {
    return "SQLite";
  }
  return dialect ?? "Tidak diketahui";
}

function describeError(error: unknown): { title: string; detail: string } {
  if (error instanceof ApiError) {
    if (error.code === "network_error" || error.code === "timeout") {
      return {
        title: "Backend tidak dapat dihubungi",
        detail: `${error.message} Jalankan backend di ${API_BASE_URL}.`,
      };
    }
    return { title: "Backend membalas dengan error", detail: error.message };
  }
  return {
    title: "Pemeriksaan gagal",
    detail: error instanceof Error ? error.message : "Terjadi kesalahan yang tidak diketahui.",
  };
}

export default function App() {
  const healthQuery = useQuery<HealthResponse>({
    queryKey: ["desktop-health", API_BASE_URL],
    queryFn: ({ signal }) => new StudioApiClient({ baseUrl: API_BASE_URL }).getHealth(signal),
    retry: false,
    refetchInterval: 15_000,
  });

  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [isPicking, setIsPicking] = useState(false);
  const [agentState, setAgentState] = useState<DeviceAgentState>({
    deviceId: null,
    status: "idle",
    lastError: null,
    lastHeartbeatAt: null,
    license: null,
    licenseError: null,
  });

  const { data: health, error, isFetching, isPending, refetch } = healthQuery;
  const isHealthy = Boolean(health) && !error && health?.status === "ok";
  const errorInfo = error ? describeError(error) : null;

  useEffect(() => {
    const agent = new DeviceAgent({
      baseUrl: API_BASE_URL,
      deviceName: "Desktop Agent",
      fingerprint: createFingerprint(),
      platform: "windows",
    });
    const unsubscribe = agent.subscribe(setAgentState);
    void agent.start();
    return () => {
      unsubscribe();
      agent.stop();
    };
  }, []);

  async function handlePickFolder() {
    setIsPicking(true);
    setDialogError(null);
    try {
      const folder = await invoke<string | null>("pick_folder");
      if (folder) {
        setSelectedFolder(folder);
      }
    } catch (cause) {
      setDialogError(
        typeof cause === "string"
          ? cause
          : "Dialog folder hanya tersedia saat aplikasi dijalankan melalui Tauri (npm run dev:desktop).",
      );
    } finally {
      setIsPicking(false);
    }
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-studio-700/60 bg-studio-950/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-5 sm:px-8">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 via-blue-500 to-blue-700 text-white shadow-[0_12px_30px_-12px_rgba(14,165,233,0.95)]">
            <Clapperboard className="h-5 w-5" aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-bold tracking-[0.12em] text-white">
              ULTIMATE AUTO VIDEO STUDIO
            </p>
            <p className="truncate text-[11px] text-studio-400">Desktop Rendering Agent · Shell</p>
          </div>
          <Badge variant={IS_TAURI_RUNTIME ? "info" : "warning"}>
            {IS_TAURI_RUNTIME ? "Tauri Runtime" : "Mode Browser"}
          </Badge>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-5 py-7 sm:px-8 sm:py-9">
        <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
          <div
            aria-hidden
            className="pointer-events-none absolute -right-24 -top-28 h-80 w-80 rounded-full bg-sky-500/20 blur-3xl"
          />
          <div className="relative">
            <Badge variant="info" className="mb-4">
              PHASE 1 · Desktop shell
            </Badge>
            <h1 className="max-w-3xl text-3xl font-bold leading-tight tracking-tight text-white sm:text-4xl">
              Render lokal di komputer Anda,{" "}
              <span className="bg-gradient-to-r from-sky-300 to-orange-300 bg-clip-text text-transparent">
                kendali dari satu studio.
              </span>
            </h1>
            <p className="mt-4 max-w-2xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
              Shell desktop ini adalah fondasi untuk agen render lokal. Di PHASE 1, aplikasi sudah
              dapat memanggil backend dan membuka dialog folder bawaan sistem. Pemindaian aset
              dijalankan oleh backend; pemrosesan audio, perencanaan timeline, dan antrean render
              dibangun pada fase berikutnya.
            </p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Button variant="accent" onClick={() => void handlePickFolder()} disabled={isPicking}>
                <FolderOpen className="h-4 w-4" aria-hidden />
                {isPicking ? "Membuka dialog..." : "Pilih folder bahan"}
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
                {isFetching ? "Menguji koneksi..." : "Uji koneksi backend"}
              </Button>
            </div>
          </div>
        </section>

        <div className="grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
          <Card>
            <CardHeader className="flex-row items-start justify-between gap-3">
              <div>
                <CardTitle>Koneksi backend</CardTitle>
                <CardDescription>Data langsung dari endpoint health.</CardDescription>
              </div>
              <Badge
                variant={
                  isPending
                    ? "neutral"
                    : error
                      ? "danger"
                      : isHealthy
                        ? "success"
                        : "warning"
                }
                aria-live="polite"
              >
                {isPending
                  ? "Memeriksa..."
                  : error
                    ? "Tidak terhubung"
                    : isHealthy
                      ? "Sehat"
                      : "Perlu perhatian"}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-xl border border-studio-700/70 bg-studio-950/50 px-3.5 py-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-studio-400">
                  Base URL API
                </p>
                <code className="mt-0.5 block break-all font-mono text-xs text-sky-300">
                  {API_BASE_URL}
                </code>
              </div>

              <p className="text-xs text-studio-400">
                Agen perangkat: {agentState.status}
                {agentState.lastError ? ` · ${agentState.lastError}` : ""}
              </p>

              {errorInfo ? (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-rose-400/25 bg-rose-500/[0.07] p-3.5"
                >
                  <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden />
                  <div>
                    <p className="text-sm font-medium text-rose-100">{errorInfo.title}</p>
                    <p className="mt-1 text-xs leading-relaxed text-studio-300">
                      {errorInfo.detail}
                    </p>
                  </div>
                </div>
              ) : health ? (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  <DesktopInfoRow icon={Server} label="Layanan">
                    {health.service} v{health.version}
                  </DesktopInfoRow>
                  <DesktopInfoRow icon={Database} label="Database">
                    {health.database.connected
                      ? `${dialectLabel(health.database.dialect)} · revisi ${
                          health.database.schema_revision ?? "belum ada"
                        }`
                      : "Tidak tersambung"}
                  </DesktopInfoRow>
                </div>
              ) : (
                <div className="animate-pulse space-y-2.5" role="status" aria-label="Memuat status">
                  <div className="h-14 rounded-xl bg-studio-800/70" />
                  <div className="h-14 rounded-xl bg-studio-800/70" />
                </div>
              )}

              {health?.database.message ? (
                <p className="rounded-xl border border-amber-400/25 bg-amber-400/[0.06] px-3.5 py-3 text-xs leading-relaxed text-amber-100">
                  {health.database.message}
                </p>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Folder bahan lokal</CardTitle>
              <CardDescription>
                Dialog folder bawaan Windows melalui perintah Rust Tauri.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex items-start gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3">
                <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-studio-800 text-sky-300">
                  <FolderSearch className="h-4 w-4" aria-hidden />
                </span>
                <div className="min-w-0">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-studio-400">
                    Folder terpilih
                  </p>
                  <p
                    className={cn(
                      "mt-0.5 break-all text-sm font-medium",
                      selectedFolder ? "font-mono text-[12px] text-sky-200" : "text-studio-300",
                    )}
                  >
                    {selectedFolder ?? "Belum ada folder dipilih."}
                  </p>
                </div>
              </div>

              {dialogError ? (
                <p
                  role="alert"
                  className="flex items-start gap-2 rounded-xl border border-amber-400/25 bg-amber-400/[0.06] px-3.5 py-3 text-xs leading-relaxed text-amber-100"
                >
                  <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
                  {dialogError}
                </p>
              ) : null}

              <p className="text-xs leading-relaxed text-studio-400">
                Memilih folder hanya membaca path dari dialog sistem. Belum ada file yang dipindai,
                diubah, atau diunggah dari jendela desktop ini. Pemindaian aset dan validasi file
                tersedia lewat Project Manager di web (dijalankan backend).
              </p>
              <div className="flex items-start gap-2 rounded-xl border border-studio-700/70 bg-studio-950/40 p-3.5">
                <CircleCheck
                  className={cn(
                    "mt-0.5 h-4 w-4 shrink-0",
                    IS_TAURI_RUNTIME ? "text-emerald-400" : "text-studio-500",
                  )}
                  aria-hidden
                />
                <p className="text-xs leading-relaxed text-studio-300">
                  {IS_TAURI_RUNTIME
                    ? "Aplikasi berjalan di dalam Tauri. Perintah native pick_folder tersedia."
                    : "Mode browser: tombol folder akan menampilkan pesan. Jalankan npm run dev:desktop untuk memakai dialog native."}
                </p>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-start gap-3">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-sky-400/25 bg-sky-400/10 text-sky-300">
                <ShieldCheck className="h-4 w-4" aria-hidden />
              </span>
              <div>
                <CardTitle>Batas PHASE 1</CardTitle>
                <CardDescription>
                  Yang sudah bekerja dan yang belum dibangun di sisi desktop.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid gap-2.5 md:grid-cols-2">
              <DesktopCheck ok label="Shell Tauri 2 dengan frontend React" />
              <DesktopCheck ok label="Perintah Rust pick_folder untuk dialog native" />
              <DesktopCheck ok label="Pemeriksaan health backend dari desktop" />
              <DesktopCheck
                ok={false}
                label="Pemindaian folder langsung dari desktop (integrasi hybrid FASE 8)"
              />
              <DesktopCheck ok={false} label="Antrean render dan pipeline FFmpeg (FASE 4)" />
              <DesktopCheck
                ok={false}
                label="Koneksi hybrid aman ke web (FASE 8, belum membuka port apa pun)"
              />
              <DesktopCheck
                ok={Boolean(agentState.license?.valid)}
                label={
                  agentState.license?.valid
                    ? `Lisensi aktif: paket ${agentState.license.plan} (${agentState.license.status}${
                        agentState.license.source === "cache" ? ", cache offline" : ""
                      })`
                    : `Aktivasi perangkat dan lisensi: ${
                        agentState.licenseError ?? "belum tervalidasi"
                      }`
                }
              />
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}

function DesktopInfoRow({
  icon: Icon,
  label,
  children,
}: {
  icon: typeof Server;
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3">
      <p className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-studio-400">
        <Icon className="h-3.5 w-3.5 text-sky-300" aria-hidden />
        {label}
      </p>
      <p className="mt-1 break-words text-sm font-medium text-studio-100">{children}</p>
    </div>
  );
}

function DesktopCheck({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-[13px] leading-relaxed text-studio-200">
      {ok ? (
        <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden />
      ) : (
        <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-studio-500" aria-hidden />
      )}
      <span>{label}</span>
    </div>
  );
}
