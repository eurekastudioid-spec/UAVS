import { type ChangeEvent, useEffect, useState } from "react";

import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  type BadgeProps,
} from "@satset/ui";

import { formatDateTime } from "../lib/format";
import { useSettingsStore } from "../stores/settings";

interface ProjectSummary {
  id: string;
  name: string;
}

interface ProjectListResponse {
  items: ProjectSummary[];
  total: number;
}

interface ProjectDetailResponse {
  config: {
    render: { resolution: string };
    playlist: { mode: string };
  };
}

interface RenderJob {
  id: string;
  batchId: string | null;
  mode: string;
  status: string;
  progress: number;
  attempts: number;
  maxAttempts: number;
  settings: Record<string, unknown>;
  outputPath: string | null;
  error: string | null;
  createdAt: string;
  completedAt: string | null;
}

interface RenderJobListResponse {
  items: RenderJob[];
}

interface RenderLog {
  id: string;
  level: string;
  message: string;
  createdAt: string;
}

interface RenderLogListResponse {
  items: RenderLog[];
}

const RESOLUTIONS = [
  { label: "720p", width: 1280, height: 720 },
  { label: "1080p", width: 1920, height: 1080 },
  { label: "1440p", width: 2560, height: 1440 },
  { label: "2160p", width: 3840, height: 2160 },
] as const;

const ACTIVE_STATUSES = new Set(["queued", "running"]);

function statusVariant(status: string): NonNullable<BadgeProps["variant"]> {
  if (status === "completed") return "success";
  if (status === "failed") return "danger";
  if (status === "running") return "info";
  if (status === "queued") return "warning";
  return "neutral";
}

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
  }
  return (await response.json()) as T;
}

export function RenderQueuePage() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const [jobs, setJobs] = useState<RenderJob[]>([]);
  const [selectedJobId, setSelectedJobId] = useState("");
  const [logs, setLogs] = useState<RenderLog[]>([]);

  const [jobName, setJobName] = useState("");
  const [jobMode, setJobMode] = useState("L4");
  const [resolution, setResolution] = useState("1080p");
  const [error, setError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [isCreatingBatch, setIsCreatingBatch] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);

  const hasActiveJobs = jobs.some((job) => ACTIVE_STATUSES.has(job.status));

  async function loadProjects() {
    try {
      const result = await fetchJson<ProjectListResponse>(apiBaseUrl, "/projects");
      setProjects(result.items);
      const first = result.items[0];
      if (first && !projectId) {
        setProjectId(first.id);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat proyek.");
    }
  }

  async function loadJobs(nextProjectId: string) {
    if (!nextProjectId) {
      setJobs([]);
      return;
    }
    try {
      const result = await fetchJson<RenderJobListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/render-jobs`,
      );
      setJobs(result.items);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat render job.");
    }
  }

  async function loadLogs(nextProjectId: string, jobId: string) {
    if (!nextProjectId || !jobId) {
      setLogs([]);
      return;
    }
    try {
      const result = await fetchJson<RenderLogListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/render-jobs/${jobId}/logs`,
      );
      setLogs(result.items);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat log render.");
    }
  }

  useEffect(() => {
    void loadProjects();
  }, []);

  useEffect(() => {
    setSelectedJobId("");
    setLogs([]);
    void loadJobs(projectId);
    if (!projectId) return;
    let cancelled = false;
    fetchJson<ProjectDetailResponse>(apiBaseUrl, `/projects/${projectId}`)
      .then((detail) => {
        if (cancelled) return;
        const configured = RESOLUTIONS.find(
          (item) => item.label === detail.config.render.resolution,
        );
        if (configured) {
          setResolution(configured.label);
        }
        setJobMode(detail.config.playlist.mode);
      })
      .catch(() => {
        // Keep the current form values when project config cannot be loaded.
      });
    return () => {
      cancelled = true;
    };
  }, [apiBaseUrl, projectId]);

  useEffect(() => {
    if (!projectId || !hasActiveJobs) return;
    const timer = setInterval(() => {
      void loadJobs(projectId);
    }, 1500);
    return () => clearInterval(timer);
  }, [projectId, hasActiveJobs]);

  useEffect(() => {
    if (selectedJobId) {
      void loadLogs(projectId, selectedJobId);
    }
  }, [projectId, selectedJobId]);

  async function handleCreateJob() {
    if (!projectId) return;
    setError(null);
    setIsCreating(true);
    try {
      const size = RESOLUTIONS.find((item) => item.label === resolution) ?? RESOLUTIONS[1];
      const job = await fetchJson<RenderJob>(apiBaseUrl, `/projects/${projectId}/render-jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: jobName.trim() || undefined,
          mode: jobMode,
          settings: { width: size.width, height: size.height },
        }),
      });
      setJobName("");
      setSelectedJobId(job.id);
      await loadJobs(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membuat render job.");
    } finally {
      setIsCreating(false);
    }
  }

  async function handleCreateBatch() {
    if (!projectId) return;
    setError(null);
    setIsCreatingBatch(true);
    try {
      const size = RESOLUTIONS.find((item) => item.label === resolution) ?? RESOLUTIONS[1];
      const batch = await fetchJson<{ id: string; jobs: RenderJob[] }>(
        apiBaseUrl,
        `/projects/${projectId}/render-batches`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            modes: ["L1", "L2", "L3", "L4"],
            settings: { width: size.width, height: size.height },
          }),
        },
      );
      setSelectedJobId(batch.jobs[0]?.id ?? "");
      await loadJobs(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membuat batch render.");
    } finally {
      setIsCreatingBatch(false);
    }
  }

  async function handleCancelJob(jobId: string) {
    if (!projectId) return;
    setError(null);
    setIsCancelling(true);
    try {
      await fetchJson<RenderJob>(apiBaseUrl, `/projects/${projectId}/render-jobs/${jobId}/cancel`, {
        method: "POST",
      });
      await loadJobs(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membatalkan render job.");
    } finally {
      setIsCancelling(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">PHASE 11 · Render Queue dan batch aktif</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Render Queue
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            Buat render job dari timeline proyek, jalankan batch L1–L4 sekaligus, pantau progres
            FFmpeg, lihat log, dan batalkan job yang sedang berjalan.
          </p>
        </div>
      </section>

      {error ? (
        <div className="rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Pilih proyek</CardTitle>
          <CardDescription>Render job selalu terikat ke satu proyek dan timeline-nya.</CardDescription>
        </CardHeader>
        <CardContent>
          <select
            className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
            value={projectId}
            onChange={(event: ChangeEvent<HTMLSelectElement>) => setProjectId(event.target.value)}
          >
            <option value="">Pilih proyek</option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Buat render job</CardTitle>
            <CardDescription>Timeline proyek harus sudah berisi minimal satu segmen.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <input
              className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
              placeholder="Nama render (opsional)"
              value={jobName}
              onChange={(event) => setJobName(event.target.value)}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <select
                className="h-10 rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
                value={jobMode}
                onChange={(event) => setJobMode(event.target.value)}
              >
                {["L1", "L2", "L3", "L4"].map((mode) => (
                  <option key={mode} value={mode}>
                    {mode}
                  </option>
                ))}
              </select>
              <select
                className="h-10 rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
                value={resolution}
                onChange={(event) => setResolution(event.target.value)}
              >
                {RESOLUTIONS.map((item) => (
                  <option key={item.label} value={item.label}>
                    {item.label} ({item.width}x{item.height})
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap gap-3">
              <Button
                onClick={() => void handleCreateJob()}
                disabled={!projectId || isCreating || isCreatingBatch}
              >
                {isCreating ? "Membuat job..." : "Mulai render"}
              </Button>
              <Button
                variant="secondary"
                onClick={() => void handleCreateBatch()}
                disabled={!projectId || isCreatingBatch || isCreating}
              >
                {isCreatingBatch ? "Membuat batch..." : "Mulai batch L1–L4"}
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Ringkasan antrean</CardTitle>
            <CardDescription>Status job terbaru untuk proyek terpilih.</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-xl border border-studio-700/60 bg-studio-900/45 p-3">
              <div className="text-studio-400">Total job</div>
              <div className="mt-1 text-xl font-semibold text-white">{jobs.length}</div>
            </div>
            <div className="rounded-xl border border-studio-700/60 bg-studio-900/45 p-3">
              <div className="text-studio-400">Aktif</div>
              <div className="mt-1 text-xl font-semibold text-white">
                {jobs.filter((job) => ACTIVE_STATUSES.has(job.status)).length}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Daftar render job</CardTitle>
          <CardDescription>Progres diperbarui otomatis selama ada job aktif.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {jobs.length ? (
            jobs.map((job) => {
              const name = typeof job.settings.name === "string" ? job.settings.name : job.id;
              const canCancel = ACTIVE_STATUSES.has(job.status);
              const isSelected = job.id === selectedJobId;
              return (
                <div
                  key={job.id}
                  className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          className="truncate text-left text-sm font-semibold text-white hover:text-sky-300"
                          onClick={() => setSelectedJobId(isSelected ? "" : job.id)}
                        >
                          {name}
                        </button>
                        <Badge variant={statusVariant(job.status)}>{job.status}</Badge>
                        <span className="text-xs text-studio-400">{job.mode}</span>
                        {job.batchId ? (
                          <span className="text-xs text-studio-400">
                            Batch {job.batchId.slice(0, 8)}
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-1 text-xs text-studio-400">
                        Dibuat {formatDateTime(job.createdAt)} · Percobaan {job.attempts}/
                        {job.maxAttempts}
                      </div>
                    </div>
                    {canCancel ? (
                      <Button
                        variant="danger"
                        size="sm"
                        disabled={isCancelling}
                        onClick={() => void handleCancelJob(job.id)}
                      >
                        Batalkan
                      </Button>
                    ) : null}
                  </div>

                  <div className="mt-3 h-2 overflow-hidden rounded-full bg-studio-800">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-sky-500 to-emerald-400"
                      style={{ width: `${Math.max(0, Math.min(100, job.progress))}%` }}
                    />
                  </div>
                  <div className="mt-1 flex items-center justify-between text-xs text-studio-400">
                    <span>{job.progress.toFixed(0)}%</span>
                    <button
                      type="button"
                      className="text-sky-300 hover:text-sky-200"
                      onClick={() => setSelectedJobId(isSelected ? "" : job.id)}
                    >
                      {isSelected ? "Sembunyikan detail" : "Lihat detail dan log"}
                    </button>
                  </div>

                  {job.error ? (
                    <div className="mt-3 rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-100">
                      {job.error}
                    </div>
                  ) : null}

                  {isSelected ? (
                    <div className="mt-4 space-y-3 border-t border-studio-700/60 pt-4">
                      <div className="grid gap-2 text-xs text-studio-300 sm:grid-cols-2">
                        <div>
                          <span className="text-studio-400">Output: </span>
                          <span className="break-all">{job.outputPath ?? "Belum tersedia"}</span>
                        </div>
                        <div>
                          <span className="text-studio-400">Selesai: </span>
                          <span>
                            {job.completedAt ? formatDateTime(job.completedAt) : "Belum selesai"}
                          </span>
                        </div>
                      </div>
                      <div>
                        <div className="mb-2 flex items-center justify-between gap-3">
                          <span className="text-xs font-semibold uppercase tracking-wide text-studio-400">
                            Log
                          </span>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => void loadLogs(projectId, job.id)}
                          >
                            Muat ulang log
                          </Button>
                        </div>
                        {logs.length ? (
                          <div className="space-y-1.5 rounded-xl border border-studio-700/60 bg-studio-950/50 p-3 font-mono text-xs">
                            {logs.map((log) => (
                              <div key={log.id} className="flex gap-2 text-studio-300">
                                <span className="shrink-0 text-studio-500">
                                  {formatDateTime(log.createdAt)}
                                </span>
                                <span
                                  className={
                                    log.level === "error"
                                      ? "text-rose-300"
                                      : log.level === "warning"
                                        ? "text-amber-300"
                                        : "text-studio-200"
                                  }
                                >
                                  [{log.level}] {log.message}
                                </span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="text-xs text-studio-400">Belum ada log.</div>
                        )}
                      </div>
                    </div>
                  ) : null}
                </div>
              );
            })
          ) : (
            <div className="text-sm text-studio-400">Belum ada render job untuk proyek ini.</div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
