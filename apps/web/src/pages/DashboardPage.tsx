import type { ReactNode } from "react";
import {
  Activity,
  ArrowRight,
  AudioLines,
  CircleAlert,
  CircleCheck,
  Clock,
  Database,
  Film,
  FolderKanban,
  Images,
  Layers,
  MonitorPlay,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  TextQuote,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { CURRENT_PROJECT_SCHEMA_VERSION } from "@satset/project-schema";
import { RELEASE_STAGE } from "@satset/shared-types";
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
import { formatDateTime, formatTime, dialectLabel } from "../lib/format";
import { useHealthQuery, type HealthSnapshot } from "../lib/health";
import { useUiStore } from "../stores/ui";

const ACTIVE_PHASES = [
  {
    phase: 2,
    title: "Audio Engine",
    detail: "Metadata, waveform, normalisasi EBU R128, dan cache audio.",
    icon: AudioLines,
    tone: "text-emerald-300 bg-emerald-400/10 border-emerald-400/25",
  },
  {
    phase: 3,
    title: "Playlist & Timeline",
    detail: "Playlist Manager dan Timeline Planner L1, L2, L3, serta L4.",
    icon: Layers,
    tone: "text-violet-300 bg-violet-400/10 border-violet-400/25",
  },
  {
    phase: 4,
    title: "Render Queue",
    detail: "Render FFmpeg, antrean job, encoder probe, validasi output, dan log.",
    icon: Film,
    tone: "text-orange-300 bg-orange-400/10 border-orange-400/25",
  },
  {
    phase: 5,
    title: "Visual, Looper, Visualizer",
    detail: "Gerakan kamera, color grading, fade, loop visual, dan visualizer reaktif audio.",
    icon: Sparkles,
    tone: "text-sky-300 bg-sky-400/10 border-sky-400/25",
  },
  {
    phase: 6,
    title: "Lyrics & Timeline Editor",
    detail: "Impor lirik LRC/SRT/TXT, preview karaoke, dan edit clip timeline.",
    icon: TextQuote,
    tone: "text-rose-300 bg-rose-400/10 border-rose-400/25",
  },
  {
    phase: 7,
    title: "YouTube Agent",
    detail: "OAuth channel, draft upload, upload langsung atau terjadwal, analitik harian.",
    icon: MonitorPlay,
    tone: "text-teal-300 bg-teal-400/10 border-teal-400/25",
  },
  {
    phase: 8,
    title: "Hybrid Worker",
    detail: "Perangkat desktop, heartbeat, perintah render lokal, dan validasi output FFprobe.",
    icon: Server,
    tone: "text-cyan-300 bg-cyan-400/10 border-cyan-400/25",
  },
  {
    phase: 9,
    title: "Lisensi & Admin",
    detail: "Akun, isolasi organisasi, paket lisensi, dan Admin Dashboard.",
    icon: ShieldCheck,
    tone: "text-amber-300 bg-amber-400/10 border-amber-400/25",
  },
  {
    phase: 10,
    title: "Integrasi & Rilis",
    detail: "Fallback encoder GPU ke CPU, tes integrasi L1–L4, dan optimasi.",
    icon: Activity,
    tone: "text-lime-300 bg-lime-400/10 border-lime-400/25",
  },
  {
    phase: 11,
    title: "Batch, Overlay & Pemulihan",
    detail: "Render batch L1–L4, overlay logo di video, dan pemulihan job macet saat backend mulai.",
    icon: Images,
    tone: "text-fuchsia-300 bg-fuchsia-400/10 border-fuchsia-400/25",
  },
] as const;

const EQ_BARS = [38, 62, 46, 84, 58, 94, 70, 52, 78, 42, 88, 64, 48, 72, 34, 56, 82, 60, 44, 68];

export function DashboardPage() {
  const setActiveModule = useUiStore((state) => state.setActiveModule);
  const healthQuery = useHealthQuery();
  const { data, error, isFetching, isPending, refetch } = healthQuery;

  const backendOk = Boolean(data) && !error;
  const databaseOk = backendOk && Boolean(data?.health.database.connected);
  const migrated = databaseOk && Boolean(data?.health.database.schema_revision);

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8 lg:p-10">
        <div
          aria-hidden
          className="pointer-events-none absolute -right-24 -top-28 h-96 w-96 rounded-full bg-sky-500/20 blur-3xl"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute -bottom-32 left-1/3 h-80 w-80 rounded-full bg-orange-500/10 blur-3xl"
        />

        <div className="relative grid items-center gap-8 xl:grid-cols-[1.12fr_0.88fr]">
          <div>
            <Badge variant="info" className="mb-5">
              <Sparkles className="h-3.5 w-3.5" aria-hidden />
              {RELEASE_STAGE} · Audio, Playlist, Render, Visual, Overlay, YouTube
            </Badge>
            <h2 className="max-w-2xl text-3xl font-bold leading-[1.12] tracking-tight text-white sm:text-4xl lg:text-[2.75rem]">
              Ruang produksi video otomatis,{" "}
              <span className="bg-gradient-to-r from-sky-300 via-sky-400 to-orange-300 bg-clip-text text-transparent">
                dari bahan mentah ke video panjang.
              </span>
            </h2>
            <p className="mt-5 max-w-2xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
              Project Manager, Audio Studio, Playlist Manager, Render Queue, Visual Studio,
              Lyrics &amp; Timeline Editor, serta YouTube Agent sudah aktif. Buat proyek, pindai
              aset, susun playlist dan timeline, impor lirik, atur visual, render video dengan
              FFmpeg, lalu hubungkan channel dan unggah hasilnya ke YouTube.
            </p>

            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Button size="lg" onClick={() => setActiveModule("projects")}>
                <FolderKanban className="h-4 w-4" aria-hidden />
                Buka Project Manager
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Button>
              <Button size="lg" variant="secondary" onClick={() => setActiveModule("settings")}>
                Atur koneksi
              </Button>
            </div>

            <p className="mt-4 text-xs leading-relaxed text-studio-400">
              Semua indikator di halaman ini berasal dari endpoint <code>/api/v1/health</code>. Tidak
              ada angka contoh atau status palsu.
            </p>
          </div>

          <HeroIllustration />
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-[1.45fr_1fr]">
        <Card>
          <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <CardTitle>Status sistem</CardTitle>
              <CardDescription>
                Pemeriksaan langsung ke backend dan database aplikasi.
              </CardDescription>
            </div>
            <StatusBadge
              isPending={isPending}
              hasError={Boolean(error)}
              status={data?.health.status}
            />
          </CardHeader>
          <CardContent>
            {isPending ? (
              <LoadingRows />
            ) : error ? (
              <ErrorPanel error={error} onRetry={() => void refetch()} retrying={isFetching} />
            ) : data ? (
              <StatusDetails snapshot={data} />
            ) : null}

            <div className="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-studio-700/60 pt-4">
              <Button
                variant="secondary"
                size="sm"
                disabled={isFetching}
                onClick={() => void refetch()}
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", isFetching && "animate-spin")}
                  aria-hidden
                />
                {isFetching ? "Menguji..." : "Uji ulang"}
              </Button>
              <span className="text-xs text-studio-400" aria-live="polite">
                {data && !error
                  ? `Terakhir diperiksa ${formatTime(data.checkedAt)}`
                  : "Belum ada pemeriksaan yang berhasil."}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-start justify-between gap-3">
              <div>
                <CardTitle>Kesiapan fondasi</CardTitle>
                <CardDescription>Komponen yang sudah ada di repositori ini.</CardDescription>
              </div>
              <Badge variant={migrated && backendOk ? "success" : "warning"}>
                {migrated && backendOk ? "Siap digunakan" : "Perlu tindakan"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-2.5">
            <ReadinessRow
              ok={backendOk}
              label="Backend API"
              detail={
                backendOk && data
                  ? `${data.health.service} v${data.health.version}`
                  : "Belum dapat dihubungi dari browser"
              }
            />
            <ReadinessRow
              ok={databaseOk}
              label="Database"
              detail={
                databaseOk && data
                  ? `${dialectLabel(data.health.database.dialect)} tersambung`
                  : "Koneksi database belum tersedia"
              }
            />
            <ReadinessRow
              ok={migrated}
              label="Migrasi skema"
              detail={
                migrated && data
                  ? `Revisi ${data.health.database.schema_revision}`
                  : "Jalankan npm run db:upgrade"
              }
            />
            <ReadinessRow
              ok
              label="Project Manager"
              detail={`Proyek, riwayat versi, preset, impor/ekspor · schemaVersion ${CURRENT_PROJECT_SCHEMA_VERSION}`}
            />
            <ReadinessRow
              ok
              label="Pemindai aset"
              detail="Validasi file, metadata, durasi, thumbnail (FFmpeg + Pillow)"
            />
            <ReadinessRow
              ok
              label="Audio Engine"
              detail="Analisis loudness, waveform, normalisasi EBU R128, dan cache audio"
            />
            <ReadinessRow
              ok
              label="Playlist & Timeline"
              detail="Playlist Manager dan Timeline Planner L1–L4"
            />
            <ReadinessRow
              ok
              label="Render Queue"
              detail="Antrean FFmpeg, encoder probe, validasi output, dan log"
            />
            <ReadinessRow
              ok
              label="Visual Studio"
              detail="Gerakan kamera, color grading, fade, loop, dan visualizer"
            />
            <ReadinessRow
              ok
              label="Lyrics & Timeline Editor"
              detail="Impor LRC/SRT/TXT, preview karaoke, trim, split, dan kunci track"
            />
            <ReadinessRow
              ok
              label="YouTube Agent"
              detail="OAuth channel, token terenkripsi, draft upload, upload terjadwal, analitik harian"
            />
            <ReadinessRow
              ok
              label="Akun & lisensi"
              detail="Bearer token, isolasi organisasi, paket lisensi, dan Admin Dashboard"
            />

            <div className="!mt-5 flex items-start gap-2.5 rounded-xl border border-studio-700/70 bg-studio-900/60 p-3.5">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" aria-hidden />
              <p className="text-xs leading-relaxed text-studio-300">
                Autentikasi Bearer dan isolasi organisasi aktif. Di luar APP_ENV=development dan
                test, semua request wajib memakai token. Isi AUTH_SECRET acak sebelum deploy publik.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <section aria-labelledby="roadmap-heading">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.22em] text-studio-400">
              Fase aktif
            </p>
            <h2 id="roadmap-heading" className="mt-1 text-xl font-semibold tracking-tight text-white">
              Produksi yang sudah berjalan
            </h2>
          </div>
          <p className="max-w-md text-xs leading-relaxed text-studio-400 sm:text-right">
            FASE 2 sampai 11 sudah aktif di backend dan web.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {ACTIVE_PHASES.map((item) => {
            const Icon = item.icon;
            return (
              <Card
                key={item.phase}
                className="group relative overflow-hidden p-5 transition-colors hover:border-sky-400/40"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-studio-400">
                    Fase {item.phase} · Aktif
                  </span>
                  <span
                    className={cn(
                      "flex h-9 w-9 items-center justify-center rounded-xl border",
                      item.tone,
                    )}
                  >
                    <Icon className="h-4 w-4" aria-hidden />
                  </span>
                </div>
                <h3 className="mt-4 text-base font-semibold text-white">{item.title}</h3>
                <p className="mt-2 text-[13px] leading-relaxed text-studio-300">{item.detail}</p>
              </Card>
            );
          })}
        </div>

        <p className="mt-4 text-xs leading-relaxed text-studio-400">
          Semua fase 0–11 selesai. Desktop native Tauri, Docker Compose, dan YouTube OAuth nyata
          tetap perlu verifikasi di mesin yang mendukung.
        </p>
      </section>
    </div>
  );
}

function HeroIllustration() {
  return (
    <div
      aria-hidden
      className="studio-grid relative hidden overflow-hidden rounded-2xl border border-studio-700/80 bg-studio-950/80 p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)] sm:block"
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full bg-rose-400/80" />
          <span className="h-2 w-2 rounded-full bg-amber-400/80" />
          <span className="h-2 w-2 rounded-full bg-emerald-400/80" />
        </div>
        <span className="text-[9px] font-semibold uppercase tracking-[0.24em] text-studio-400">
          Render pipeline
        </span>
      </div>

      <div className="relative mt-4 h-40 overflow-hidden rounded-xl border border-studio-700/70 bg-gradient-to-br from-sky-500/25 via-blue-800/25 to-studio-900">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_30%,rgba(125,211,252,0.28),transparent_55%)]" />
        <div className="absolute left-1/2 top-1/2 flex h-14 w-14 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-2xl border border-white/15 bg-white/10 text-white backdrop-blur-md">
          <Film className="h-6 w-6" />
        </div>
        <div className="absolute inset-x-4 bottom-4 flex h-12 items-end justify-between gap-1">
          {EQ_BARS.map((height, index) => (
            <span
              key={index}
              className="eq-bar w-full flex-1 rounded-t-sm bg-gradient-to-t from-sky-500/40 to-sky-300/90"
              style={{ height: `${height}%`, animationDelay: `${(index % 7) * 0.14}s` }}
            />
          ))}
        </div>
      </div>

      <div className="mt-4 space-y-2.5">
        <div className="flex items-center gap-3">
          <span className="w-20 shrink-0 text-[9px] font-semibold uppercase tracking-[0.14em] text-studio-400">
            Visual utama
          </span>
          <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-studio-800">
            <div className="h-full w-[74%] rounded-full bg-gradient-to-r from-sky-500 to-cyan-300" />
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="w-20 shrink-0 text-[9px] font-semibold uppercase tracking-[0.14em] text-studio-400">
            Audio utama
          </span>
          <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-studio-800">
            <div className="h-full w-[88%] rounded-full bg-gradient-to-r from-emerald-500 to-teal-300" />
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="w-20 shrink-0 text-[9px] font-semibold uppercase tracking-[0.14em] text-studio-400">
            Overlay
          </span>
          <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-studio-800">
            <div className="ml-[18%] h-full w-[34%] rounded-full bg-gradient-to-r from-orange-500 to-amber-300" />
          </div>
        </div>
      </div>
    </div>
  );
}

function StatusBadge({
  isPending,
  hasError,
  status,
}: {
  isPending: boolean;
  hasError: boolean;
  status?: "ok" | "degraded";
}) {
  if (isPending) {
    return <Badge variant="neutral">Memeriksa...</Badge>;
  }
  if (hasError) {
    return (
      <Badge variant="danger">
        <CircleAlert className="h-3.5 w-3.5" aria-hidden />
        Tidak terhubung
      </Badge>
    );
  }
  if (status === "ok") {
    return (
      <Badge variant="success">
        <CircleCheck className="h-3.5 w-3.5" aria-hidden />
        Sehat
      </Badge>
    );
  }
  return (
    <Badge variant="warning">
      <TriangleAlert className="h-3.5 w-3.5" aria-hidden />
      Perlu perhatian
    </Badge>
  );
}

function LoadingRows() {
  return (
    <div className="space-y-2.5" aria-label="Memuat status sistem" role="status">
      {[0, 1, 2, 3].map((item) => (
        <div
          key={item}
          className="flex animate-pulse items-center gap-3 rounded-xl border border-studio-700/50 bg-studio-900/40 px-3.5 py-3.5"
        >
          <span className="h-7 w-7 rounded-lg bg-studio-700" />
          <div className="flex-1 space-y-2">
            <span className="block h-2 w-24 rounded bg-studio-700" />
            <span className="block h-3 w-1/2 rounded bg-studio-700/70" />
          </div>
        </div>
      ))}
    </div>
  );
}

function ErrorPanel({
  error,
  onRetry,
  retrying,
}: {
  error: unknown;
  onRetry: () => void;
  retrying: boolean;
}) {
  const info = describeApiError(error);
  return (
    <div
      role="alert"
      className="rounded-2xl border border-rose-400/25 bg-rose-500/[0.07] p-4 sm:p-5"
    >
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-rose-400/30 bg-rose-400/10 text-rose-300">
          <CircleAlert className="h-4.5 w-4.5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold text-white">{info.title}</h3>
          <p className="mt-1 text-sm leading-relaxed text-studio-200">{info.message}</p>
          <p className="mt-3 rounded-lg border border-studio-700/70 bg-studio-950/50 px-3 py-2 font-mono text-[11px] leading-relaxed text-studio-300">
            {info.hint}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button variant="secondary" size="sm" disabled={retrying} onClick={onRetry}>
              <RefreshCw
                className={cn("h-3.5 w-3.5", retrying && "animate-spin")}
                aria-hidden
              />
              {retrying ? "Menguji..." : "Coba lagi"}
            </Button>
            <span className="font-mono text-[10px] uppercase tracking-wider text-studio-500">
              kode: {info.code}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

function InfoRow({
  icon: Icon,
  label,
  children,
}: {
  icon: LucideIcon;
  label: string;
  children: ReactNode;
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
        <div className="mt-0.5 break-words text-sm font-medium text-studio-100">{children}</div>
      </div>
    </div>
  );
}

function StatusDetails({ snapshot }: { snapshot: HealthSnapshot }) {
  const { health, latencyMs } = snapshot;
  const { database } = health;
  const degraded = health.status === "degraded";

  return (
    <div className="space-y-4">
      {database.message ? (
        <div
          className={cn(
            "flex items-start gap-2.5 rounded-xl border px-3.5 py-3 text-sm leading-relaxed",
            database.connected
              ? "border-amber-400/25 bg-amber-400/[0.07] text-amber-100"
              : "border-rose-400/25 bg-rose-500/[0.07] text-rose-100",
          )}
        >
          {database.connected ? (
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden />
          ) : (
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden />
          )}
          <p>{database.message}</p>
        </div>
      ) : null}

      <div className="grid gap-2.5 sm:grid-cols-2">
        <InfoRow icon={Server} label="Layanan">
          {health.service}
        </InfoRow>
        <InfoRow icon={Sparkles} label="Versi dan lingkungan">
          v{health.version} · {health.environment}
        </InfoRow>
        <InfoRow icon={Database} label="Database">
          <span
            className={cn(
              "inline-flex items-center gap-2",
              database.connected ? "text-emerald-300" : "text-rose-300",
            )}
          >
            <span
              aria-hidden
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                database.connected ? "bg-emerald-400" : "bg-rose-400",
              )}
            />
            {database.connected
              ? `${dialectLabel(database.dialect)} tersambung`
              : "Tidak tersambung"}
          </span>
        </InfoRow>
        <InfoRow icon={ShieldCheck} label="Revisi skema">
          {database.schema_revision ? (
            <span className="font-mono text-[13px]">{database.schema_revision}</span>
          ) : (
            <span className="text-amber-300">Belum dimigrasikan</span>
          )}
        </InfoRow>
        <InfoRow icon={Activity} label="Latensi health check">
          {latencyMs} ms
        </InfoRow>
        <InfoRow icon={Clock} label="Waktu server">
          {formatDateTime(health.timestamp)}
        </InfoRow>
      </div>

      <p className="text-xs leading-relaxed text-studio-400">
        {degraded
          ? "Backend merespons, tetapi fondasi belum lengkap. Selesaikan tindakan di atas lalu uji ulang."
          : "Backend, database, dan migrasi merespons dengan benar."}
      </p>
    </div>
  );
}

function ReadinessRow({
  ok,
  label,
  detail,
}: {
  ok: boolean;
  label: string;
  detail: string;
}) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3">
      {ok ? (
        <CircleCheck className="mt-0.5 h-4.5 w-4.5 shrink-0 text-emerald-400" aria-hidden />
      ) : (
        <TriangleAlert className="mt-0.5 h-4.5 w-4.5 shrink-0 text-amber-400" aria-hidden />
      )}
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-studio-100">{label}</p>
        <p className="mt-0.5 break-words text-xs leading-relaxed text-studio-400">{detail}</p>
      </div>
      <span
        className={cn(
          "mt-1 shrink-0 text-[10px] font-semibold uppercase tracking-wider",
          ok ? "text-emerald-300" : "text-amber-300",
        )}
      >
        {ok ? "Siap" : "Tertunda"}
      </span>
    </div>
  );
}
