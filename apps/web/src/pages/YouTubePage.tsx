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
}

interface RenderJob {
  id: string;
  mode: string;
  status: string;
  progress: number;
  outputPath: string | null;
  createdAt: string;
  completedAt: string | null;
  settings: Record<string, unknown>;
}

interface RenderJobListResponse {
  items: RenderJob[];
}

interface YouTubeStatus {
  oauthConfigured: boolean;
  redirectUri: string;
  channelsCount: number;
}

interface YouTubeChannel {
  id: string;
  googleChannelId: string;
  title: string;
  handle: string | null;
  thumbnailUrl: string | null;
  connectedAt: string | null;
  lastSyncedAt: string | null;
  uploadCount: number;
}

interface YouTubeChannelListResponse {
  items: YouTubeChannel[];
  total: number;
}

interface AnalyticsRow {
  id: string;
  channelId: string;
  date: string;
  videoId: string | null;
  views: number | null;
  watchTimeMinutes: number | null;
  subscribersGained: number | null;
  subscribersLost: number | null;
  estimatedRevenueMicros: number | null;
  rpmMicros: number | null;
  impressions: number | null;
  ctrPercent: number | null;
  fetchedAt: string;
}

interface AnalyticsListResponse {
  items: AnalyticsRow[];
  total: number;
}

interface AnalyticsSyncResponse {
  synced: number;
  items: AnalyticsRow[];
  total: number;
}

interface YouTubeUpload {
  id: string;
  projectId: string | null;
  channelId: string;
  channelTitle: string;
  renderJobId: string | null;
  youtubeVideoId: string | null;
  title: string;
  description: string;
  tags: string[];
  categoryId: string | null;
  privacyStatus: string;
  scheduledAt: string | null;
  status: string;
  error: string | null;
  uploadedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

interface UploadListResponse {
  items: YouTubeUpload[];
  total: number;
}

const CATEGORIES = [
  { id: "22", label: "People & Blogs" },
  { id: "10", label: "Music" },
  { id: "24", label: "Entertainment" },
  { id: "20", label: "Gaming" },
  { id: "27", label: "Education" },
  { id: "25", label: "News & Politics" },
  { id: "28", label: "Science & Technology" },
] as const;

const ACTIVE_UPLOAD_STATUSES = new Set(["queued", "uploading", "scheduled"]);
const EDITABLE_UPLOAD_STATUSES = new Set(["draft", "failed"]);

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail) && detail[0]?.msg
          ? String(detail[0].msg)
          : `Permintaan gagal (${response.status}).`;
    throw new Error(message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function statusVariant(status: string): NonNullable<BadgeProps["variant"]> {
  if (status === "uploaded") return "success";
  if (status === "failed") return "danger";
  if (status === "uploading") return "info";
  if (status === "queued" || status === "scheduled") return "warning";
  return "neutral";
}

function toLocalInput(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function unavailable(value: number | null, suffix = ""): string {
  return value === null ? "Tidak tersedia" : `${value.toLocaleString("id-ID")}${suffix}`;
}

const inputClass =
  "h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100 disabled:opacity-50";

export function YouTubePage() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);

  const [status, setStatus] = useState<YouTubeStatus | null>(null);
  const [channels, setChannels] = useState<YouTubeChannel[]>([]);
  const [selectedChannelId, setSelectedChannelId] = useState("");
  const [analytics, setAnalytics] = useState<AnalyticsRow[]>([]);
  const [isAnalyticsLoading, setIsAnalyticsLoading] = useState(false);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const [renderJobs, setRenderJobs] = useState<RenderJob[]>([]);
  const [uploads, setUploads] = useState<YouTubeUpload[]>([]);

  const [channelId, setChannelId] = useState("");
  const [renderJobId, setRenderJobId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [categoryId, setCategoryId] = useState("22");
  const [privacyStatus, setPrivacyStatus] = useState("private");
  const [scheduledAt, setScheduledAt] = useState("");
  const [editingId, setEditingId] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [channelFeedback, setChannelFeedback] = useState<string | null>(null);
  const [analyticsFeedback, setAnalyticsFeedback] = useState<string | null>(null);
  const [uploadFeedback, setUploadFeedback] = useState<string | null>(null);
  const [isConnecting, setIsConnecting] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [busyAction, setBusyAction] = useState("");
  const [isLoadingUploads, setIsLoadingUploads] = useState(false);

  const selectedChannel = channels.find((item) => item.id === selectedChannelId) ?? null;
  const completedJobs = renderJobs.filter(
    (job) => job.status === "completed" && Boolean(job.outputPath),
  );
  const hasActiveUploads = uploads.some((item) => ACTIVE_UPLOAD_STATUSES.has(item.status));

  async function loadStatus() {
    try {
      const result = await fetchJson<YouTubeStatus>(apiBaseUrl, "/youtube/status");
      setStatus(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat status YouTube.");
    }
  }

  async function loadChannels() {
    try {
      const result = await fetchJson<YouTubeChannelListResponse>(apiBaseUrl, "/youtube/channels");
      setChannels(result.items);
      setSelectedChannelId((current) =>
        result.items.some((item) => item.id === current) ? current : (result.items[0]?.id ?? ""),
      );
      setChannelId((current) =>
        result.items.some((item) => item.id === current) ? current : (result.items[0]?.id ?? ""),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat channel YouTube.");
    }
  }

  async function loadProjects() {
    try {
      const result = await fetchJson<ProjectListResponse>(apiBaseUrl, "/projects");
      setProjects(result.items);
      if (result.items[0]) {
        setProjectId(result.items[0].id);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat proyek.");
    }
  }

  async function loadJobs(nextProjectId: string) {
    if (!nextProjectId) {
      setRenderJobs([]);
      setRenderJobId("");
      return;
    }
    try {
      const result = await fetchJson<RenderJobListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/render-jobs`,
      );
      setRenderJobs(result.items);
      const ready = result.items.filter(
        (job) => job.status === "completed" && Boolean(job.outputPath),
      );
      setRenderJobId((current) =>
        ready.some((job) => job.id === current) ? current : (ready[0]?.id ?? ""),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat render job.");
    }
  }

  async function loadUploads(nextProjectId: string) {
    if (!nextProjectId) {
      setUploads([]);
      return;
    }
    setIsLoadingUploads(true);
    try {
      const result = await fetchJson<UploadListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/youtube/uploads`,
      );
      setUploads(result.items);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat upload YouTube.");
    } finally {
      setIsLoadingUploads(false);
    }
  }

  async function loadAnalytics(nextChannelId: string) {
    if (!nextChannelId) {
      setAnalytics([]);
      return;
    }
    setIsAnalyticsLoading(true);
    try {
      const result = await fetchJson<AnalyticsListResponse>(
        apiBaseUrl,
        `/youtube/channels/${nextChannelId}/analytics?limit=14`,
      );
      setAnalytics(result.items);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat analitik.");
    } finally {
      setIsAnalyticsLoading(false);
    }
  }

  useEffect(() => {
    void loadStatus();
    void loadChannels();
    void loadProjects();
  }, [apiBaseUrl]);

  useEffect(() => {
    void loadJobs(projectId);
    void loadUploads(projectId);
    setEditingId("");
    setUploadFeedback(null);
  }, [apiBaseUrl, projectId]);

  useEffect(() => {
    setAnalyticsFeedback(null);
    void loadAnalytics(selectedChannelId);
  }, [apiBaseUrl, selectedChannelId]);

  useEffect(() => {
    if (!projectId || !hasActiveUploads) return;
    const timer = setInterval(() => {
      void loadUploads(projectId);
    }, 2000);
    return () => clearInterval(timer);
  }, [projectId, hasActiveUploads]);

  function resetUploadForm() {
    setEditingId("");
    setTitle("");
    setDescription("");
    setTagsText("");
    setCategoryId("22");
    setPrivacyStatus("private");
    setScheduledAt("");
    setRenderJobId((current) =>
      completedJobs.some((job) => job.id === current) ? current : (completedJobs[0]?.id ?? ""),
    );
  }

  async function handleConnectChannel() {
    setError(null);
    setChannelFeedback(null);
    setIsConnecting(true);
    try {
      const result = await fetchJson<{ authorizeUrl: string }>(
        apiBaseUrl,
        "/youtube/oauth/start",
        { method: "POST" },
      );
      const opened = window.open(result.authorizeUrl, "_blank", "noopener,noreferrer");
      setChannelFeedback(
        opened
          ? "Tab Google OAuth dibuka. Selesaikan izin di tab itu, lalu klik Muat ulang channel."
          : "Browser memblokir tab baru. Izinkan pop-up lalu coba lagi.",
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memulai OAuth Google.");
    } finally {
      setIsConnecting(false);
    }
  }

  async function refreshChannelsWithFeedback(message: string) {
    await loadChannels();
    setChannelFeedback(message);
  }

  async function handleSyncChannel(channel: YouTubeChannel) {
    setError(null);
    setChannelFeedback(null);
    setBusyAction(`sync-${channel.id}`);
    try {
      await fetchJson<YouTubeChannel>(
        apiBaseUrl,
        `/youtube/channels/${channel.id}/sync`,
        { method: "POST" },
      );
      await refreshChannelsWithFeedback(`Channel ${channel.title} disinkronkan.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menyinkronkan channel.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleDisconnectChannel(channel: YouTubeChannel) {
    const confirmed = window.confirm(
      `Putuskan channel "${channel.title}"? Draft upload proyek tetap ada, tetapi channel dan token akan dihapus.`,
    );
    if (!confirmed) return;
    setError(null);
    setChannelFeedback(null);
    setBusyAction(`delete-${channel.id}`);
    try {
      await fetchJson<void>(apiBaseUrl, `/youtube/channels/${channel.id}`, {
        method: "DELETE",
      });
      await refreshChannelsWithFeedback(`Channel ${channel.title} diputuskan.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memutuskan channel.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleSyncAnalytics() {
    if (!selectedChannelId) return;
    setError(null);
    setAnalyticsFeedback(null);
    setBusyAction(`analytics-${selectedChannelId}`);
    try {
      const result = await fetchJson<AnalyticsSyncResponse>(
        apiBaseUrl,
        `/youtube/channels/${selectedChannelId}/analytics/sync`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ days: 7 }),
        },
      );
      setAnalytics(result.items);
      await loadChannels();
      setAnalyticsFeedback(`Analitik disinkronkan (${result.synced} baris).`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menyinkronkan analitik.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleSaveUpload() {
    if (!projectId || !channelId || !renderJobId || !title.trim()) return;
    setError(null);
    setUploadFeedback(null);
    setIsSaving(true);
    try {
      const payload = {
        channelId,
        renderJobId,
        title: title.trim(),
        description,
        tags: tagsText
          .split(",")
          .map((tag) => tag.trim())
          .filter((tag) => tag.length > 0),
        categoryId,
        privacyStatus,
        scheduledAt: scheduledDate && !Number.isNaN(scheduledDate.getTime()) ? scheduledDate.toISOString() : null,
      };
      if (editingId) {
        await fetchJson<YouTubeUpload>(
          apiBaseUrl,
          `/projects/${projectId}/youtube/uploads/${editingId}`,
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          },
        );
      } else {
        await fetchJson<YouTubeUpload>(apiBaseUrl, `/projects/${projectId}/youtube/uploads`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      }
      const wasEditing = Boolean(editingId);
      resetUploadForm();
      await loadUploads(projectId);
      setUploadFeedback(wasEditing ? "Draft upload diperbarui." : "Draft upload tersimpan.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menyimpan draft upload.");
    } finally {
      setIsSaving(false);
    }
  }

  function handleEditUpload(upload: YouTubeUpload) {
    setEditingId(upload.id);
    setChannelId(upload.channelId);
    setRenderJobId(upload.renderJobId ?? "");
    setTitle(upload.title);
    setDescription(upload.description);
    setTagsText(upload.tags.join(", "));
    setCategoryId(upload.categoryId ?? "22");
    setPrivacyStatus(upload.privacyStatus);
    setScheduledAt(toLocalInput(upload.scheduledAt));
    setUploadFeedback(`Mengedit draft: ${upload.title}`);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function handlePublishUpload(upload: YouTubeUpload) {
    if (!projectId) return;
    setError(null);
    setUploadFeedback(null);
    setBusyAction(`publish-${upload.id}`);
    try {
      const result = await fetchJson<YouTubeUpload>(
        apiBaseUrl,
        `/projects/${projectId}/youtube/uploads/${upload.id}/publish`,
        { method: "POST" },
      );
      await loadUploads(projectId);
      setUploadFeedback(
        result.status === "scheduled"
          ? "Upload dijadwalkan sesuai waktu yang dipilih."
          : "Upload masuk antrean dan akan diproses.",
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal mempublikasikan upload.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleCancelUpload(upload: YouTubeUpload) {
    if (!projectId) return;
    setError(null);
    setUploadFeedback(null);
    setBusyAction(`cancel-${upload.id}`);
    try {
      await fetchJson<YouTubeUpload>(
        apiBaseUrl,
        `/projects/${projectId}/youtube/uploads/${upload.id}/cancel`,
        { method: "POST" },
      );
      await loadUploads(projectId);
      setUploadFeedback("Jadwal atau antrean upload dibatalkan; status kembali draft.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membatalkan upload.");
    } finally {
      setBusyAction("");
    }
  }

  async function handleDeleteUpload(upload: YouTubeUpload) {
    if (!projectId) return;
    const confirmed = window.confirm(`Hapus draft upload "${upload.title}"?`);
    if (!confirmed) return;
    setError(null);
    setUploadFeedback(null);
    setBusyAction(`delete-${upload.id}`);
    try {
      await fetchJson<void>(apiBaseUrl, `/projects/${projectId}/youtube/uploads/${upload.id}`, {
        method: "DELETE",
      });
      if (editingId === upload.id) {
        resetUploadForm();
      }
      await loadUploads(projectId);
      setUploadFeedback("Upload dihapus.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menghapus upload.");
    } finally {
      setBusyAction("");
    }
  }

  const scheduledDate = scheduledAt ? new Date(scheduledAt) : null;
  const scheduledValid = !scheduledAt || (scheduledDate !== null && !Number.isNaN(scheduledDate.getTime()));
  const canSave =
    Boolean(projectId && channelId && renderJobId && title.trim() && scheduledValid) && !isSaving;

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">PHASE 7 · YouTube Agent aktif</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            YouTube Agent
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            Hubungkan channel lewat Google OAuth 2.0, siapkan metadata upload dari render yang sudah
            selesai, lalu upload langsung atau jadwalkan publikasi. Token disimpan terenkripsi di
            backend.
          </p>
        </div>
      </section>

      {error ? (
        <div className="rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle>Channel YouTube</CardTitle>
            <CardDescription>
              {status?.oauthConfigured
                ? "OAuth 2.0 resmi aktif. Channel yang terhubung disimpan per workspace."
                : "Google OAuth belum dikonfigurasi di backend."}
            </CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            {status?.oauthConfigured ? (
              <Button
                onClick={() => void handleConnectChannel()}
                disabled={isConnecting}
              >
                {isConnecting ? "Membuka Google..." : "Hubungkan channel"}
              </Button>
            ) : null}
            <Button
              variant="secondary"
              onClick={() => void refreshChannelsWithFeedback("Daftar channel dimuat ulang.")}
            >
              Muat ulang channel
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {channelFeedback ? (
            <p role="status" className="text-xs text-emerald-300">
              {channelFeedback}
            </p>
          ) : null}
          {status && !status.oauthConfigured ? (
            <div className="rounded-2xl border border-amber-400/30 bg-amber-400/10 p-4 text-sm leading-relaxed text-amber-100">
              Isi <code>GOOGLE_OAUTH_CLIENT_ID</code> dan <code>GOOGLE_OAUTH_CLIENT_SECRET</code> di
              <code> .env</code> backend, lalu atur redirect URI Google ke{" "}
              <code className="break-all">{status.redirectUri}</code>.
            </div>
          ) : null}
          {channels.length ? (
            <div className="space-y-2">
              {channels.map((channel) => (
                <div
                  key={channel.id}
                  className={
                    channel.id === selectedChannelId
                      ? "flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-sky-400/50 bg-sky-500/10 p-4"
                      : "flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-studio-700/60 bg-studio-900/45 p-4"
                  }
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-white">{channel.title}</span>
                      {channel.handle ? (
                        <span className="text-xs text-studio-400">{channel.handle}</span>
                      ) : null}
                      <Badge variant="neutral">{channel.uploadCount} upload</Badge>
                    </div>
                    <div className="mt-1 break-all text-xs text-studio-400">
                      {channel.googleChannelId}
                      {channel.lastSyncedAt
                        ? ` · sinkron ${formatDateTime(channel.lastSyncedAt)}`
                        : ""}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={Boolean(busyAction)}
                      onClick={() => setSelectedChannelId(channel.id)}
                    >
                      Lihat analitik
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={Boolean(busyAction)}
                      onClick={() => void handleSyncChannel(channel)}
                    >
                      {busyAction === `sync-${channel.id}` ? "Menyinkronkan..." : "Sinkronkan channel"}
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      disabled={Boolean(busyAction)}
                      onClick={() => void handleDisconnectChannel(channel)}
                    >
                      {busyAction === `delete-${channel.id}` ? "Memutuskan..." : "Putuskan"}
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-studio-400">
              {status?.oauthConfigured
                ? "Belum ada channel terhubung. Klik Hubungkan channel untuk memulai OAuth Google."
                : "Belum ada channel terhubung. Lengkapi kredensial Google di backend untuk mengaktifkan tombol Hubungkan channel."}
            </div>
          )}
        </CardContent>
      </Card>

      {selectedChannel ? (
        <Card>
          <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle>Analitik: {selectedChannel.title}</CardTitle>
              <CardDescription>
                Data harian dari YouTube Analytics API. Metrik yang tidak tersedia ditandai tidak
                tersedia.
              </CardDescription>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={Boolean(busyAction) || isAnalyticsLoading}
              onClick={() => void handleSyncAnalytics()}
            >
              {busyAction === `analytics-${selectedChannel.id}`
                ? "Menyinkronkan..."
                : "Sinkronkan analitik (7 hari)"}
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {analyticsFeedback ? (
              <p role="status" className="text-xs text-emerald-300">
                {analyticsFeedback}
              </p>
            ) : null}
            {isAnalyticsLoading ? (
              <div className="text-sm text-studio-400">Memuat analitik...</div>
            ) : analytics.length ? (
              <div className="space-y-2">
                {analytics.map((row) => (
                  <div
                    key={row.id}
                    className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-3"
                  >
                    <div className="mb-2 text-sm font-semibold text-white">{row.date}</div>
                    <div className="grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
                      <div>
                        <div className="text-studio-400">Views</div>
                        <div className="mt-0.5 text-studio-100">{unavailable(row.views)}</div>
                      </div>
                      <div>
                        <div className="text-studio-400">Watch time (menit)</div>
                        <div className="mt-0.5 text-studio-100">
                          {unavailable(row.watchTimeMinutes)}
                        </div>
                      </div>
                      <div>
                        <div className="text-studio-400">Subscriber diperoleh</div>
                        <div className="mt-0.5 text-studio-100">
                          {unavailable(row.subscribersGained)}
                        </div>
                      </div>
                      <div>
                        <div className="text-studio-400">Subscriber hilang</div>
                        <div className="mt-0.5 text-studio-100">
                          {unavailable(row.subscribersLost)}
                        </div>
                      </div>
                      <div>
                        <div className="text-studio-400">Impressions</div>
                        <div className="mt-0.5 text-studio-100">
                          {unavailable(row.impressions)}
                        </div>
                      </div>
                      <div>
                        <div className="text-studio-400">CTR</div>
                        <div className="mt-0.5 text-studio-100">
                          {row.ctrPercent === null
                            ? "Tidak tersedia"
                            : `${row.ctrPercent.toLocaleString("id-ID")}%`}
                        </div>
                      </div>
                      <div>
                        <div className="text-studio-400">Estimasi pendapatan</div>
                        <div className="mt-0.5 text-studio-100">
                          {row.estimatedRevenueMicros === null
                            ? "Tidak tersedia"
                            : `Rp${(row.estimatedRevenueMicros / 1_000_000).toLocaleString("id-ID", { maximumFractionDigits: 2 })}`}
                        </div>
                      </div>
                      <div>
                        <div className="text-studio-400">RPM</div>
                        <div className="mt-0.5 text-studio-100">
                          {row.rpmMicros === null
                            ? "Tidak tersedia"
                            : `Rp${(row.rpmMicros / 1_000_000).toLocaleString("id-ID", { maximumFractionDigits: 2 })}`}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-sm text-studio-400">
                Belum ada data analitik. Klik Sinkronkan analitik untuk mengambil data 7 hari
                terakhir.
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Pilih proyek</CardTitle>
          <CardDescription>
            Upload dan jadwal YouTube terikat ke proyek serta render job yang sudah selesai.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <select
            className={inputClass}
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
            <CardTitle>{editingId ? "Edit draft upload" : "Buat draft upload"}</CardTitle>
            <CardDescription>
              Metadata disiapkan lokal dulu. Upload baru berjalan setelah draft dipublikasikan.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <label className="block space-y-1.5 text-sm text-studio-200">
              <span>Channel</span>
              <select
                className={inputClass}
                value={channelId}
                disabled={!channels.length}
                onChange={(event) => setChannelId(event.target.value)}
              >
                <option value="">Pilih channel</option>
                {channels.map((channel) => (
                  <option key={channel.id} value={channel.id}>
                    {channel.title}
                  </option>
                ))}
              </select>
            </label>
            <label className="block space-y-1.5 text-sm text-studio-200">
              <span>Render job selesai</span>
              <select
                className={inputClass}
                value={renderJobId}
                disabled={!completedJobs.length}
                onChange={(event) => setRenderJobId(event.target.value)}
              >
                <option value="">Pilih render job</option>
                {completedJobs.map((job) => {
                  const name = typeof job.settings.name === "string" ? job.settings.name : job.id;
                  return (
                    <option key={job.id} value={job.id}>
                      {name} ({job.mode})
                    </option>
                  );
                })}
              </select>
            </label>
            {!completedJobs.length && projectId ? (
              <p className="text-xs text-amber-200">
                Belum ada render job selesai dengan file output di proyek ini.
              </p>
            ) : null}
            <label className="block space-y-1.5 text-sm text-studio-200">
              <span>Judul (maks. 100 karakter)</span>
              <input
                className={inputClass}
                maxLength={100}
                placeholder="Judul video YouTube"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </label>
            <label className="block space-y-1.5 text-sm text-studio-200">
              <span>Deskripsi</span>
              <textarea
                className="min-h-28 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 py-2 text-sm text-studio-100"
                maxLength={5000}
                placeholder="Deskripsi video"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </label>
            <label className="block space-y-1.5 text-sm text-studio-200">
              <span>Tag (pisahkan dengan koma)</span>
              <input
                className={inputClass}
                placeholder="musik, playlist, original"
                value={tagsText}
                onChange={(event) => setTagsText(event.target.value)}
              />
            </label>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block space-y-1.5 text-sm text-studio-200">
                <span>Kategori</span>
                <select
                  className={inputClass}
                  value={categoryId}
                  onChange={(event) => setCategoryId(event.target.value)}
                >
                  {CATEGORIES.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1.5 text-sm text-studio-200">
                <span>Privasi</span>
                <select
                  className={inputClass}
                  value={privacyStatus}
                  onChange={(event) => setPrivacyStatus(event.target.value)}
                >
                  <option value="private">Private</option>
                  <option value="unlisted">Unlisted</option>
                  <option value="public">Public</option>
                </select>
              </label>
            </div>
            <label className="block space-y-1.5 text-sm text-studio-200">
              <span>Jadwal publikasi (opsional)</span>
              <input
                type="datetime-local"
                className={inputClass}
                value={scheduledAt}
                onChange={(event) => setScheduledAt(event.target.value)}
              />
              <span className="block text-xs leading-relaxed text-studio-400">
                Upload terjadwal wajib memakai privasi private. YouTube akan mempublikasikan sesuai
                waktu yang dipilih. Kosongkan untuk upload segera.
              </span>
            </label>
            <div className="flex flex-wrap items-center gap-3 border-t border-studio-700/60 pt-4">
              <Button onClick={() => void handleSaveUpload()} disabled={!canSave}>
                {isSaving ? "Menyimpan..." : editingId ? "Perbarui draft" : "Simpan draft"}
              </Button>
              {editingId ? (
                <Button variant="secondary" onClick={resetUploadForm}>
                  Batal edit
                </Button>
              ) : null}
              {uploadFeedback ? (
                <span role="status" className="text-xs text-emerald-300">
                  {uploadFeedback}
                </span>
              ) : null}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle>Upload proyek</CardTitle>
              <CardDescription>
                {isLoadingUploads
                  ? "Memuat upload..."
                  : `${uploads.length} upload di proyek ini.`}
              </CardDescription>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={!projectId}
              onClick={() => void loadUploads(projectId)}
            >
              Muat ulang
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {uploads.length ? (
              uploads.map((upload) => {
                const canEdit = EDITABLE_UPLOAD_STATUSES.has(upload.status);
                const canPublish = ["draft", "failed", "scheduled"].includes(upload.status);
                const canCancel = ["scheduled", "queued", "failed"].includes(upload.status);
                const canDelete = !["uploading", "uploaded"].includes(upload.status);
                return (
                  <div
                    key={upload.id}
                    className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-white">{upload.title}</span>
                          <Badge variant={statusVariant(upload.status)}>{upload.status}</Badge>
                        </div>
                        <div className="mt-1 text-xs text-studio-400">
                          {upload.channelTitle} · {upload.privacyStatus} · {upload.tags.length} tag
                        </div>
                      </div>
                    </div>
                    <div className="mt-2 space-y-1 text-xs text-studio-300">
                      {upload.scheduledAt ? (
                        <div>Jadwal: {formatDateTime(upload.scheduledAt)}</div>
                      ) : null}
                      {upload.uploadedAt ? (
                        <div>Diunggah: {formatDateTime(upload.uploadedAt)}</div>
                      ) : null}
                      {upload.youtubeVideoId ? (
                        <div>
                          Video:{" "}
                          <a
                            className="text-sky-300 hover:text-sky-200"
                            href={`https://www.youtube.com/watch?v=${upload.youtubeVideoId}`}
                            target="_blank"
                            rel="noreferrer"
                          >
                            {upload.youtubeVideoId}
                          </a>
                        </div>
                      ) : null}
                      {upload.description ? (
                        <p className="line-clamp-2 text-studio-400">{upload.description}</p>
                      ) : null}
                    </div>
                    {upload.error ? (
                      <div className="mt-2 rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-100">
                        {upload.error}
                      </div>
                    ) : null}
                    <div className="mt-3 flex flex-wrap gap-2">
                      {canEdit ? (
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={Boolean(busyAction)}
                          onClick={() => handleEditUpload(upload)}
                        >
                          Edit
                        </Button>
                      ) : null}
                      {canPublish ? (
                        <Button
                          size="sm"
                          disabled={Boolean(busyAction)}
                          onClick={() => void handlePublishUpload(upload)}
                        >
                          {busyAction === `publish-${upload.id}`
                            ? "Memproses..."
                            : upload.status === "scheduled"
                              ? "Jadwalkan ulang"
                              : upload.scheduledAt
                                ? "Jadwalkan / upload"
                                : "Upload sekarang"}
                        </Button>
                      ) : null}
                      {canCancel ? (
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={Boolean(busyAction)}
                          onClick={() => void handleCancelUpload(upload)}
                        >
                          {busyAction === `cancel-${upload.id}` ? "Membatalkan..." : "Batalkan"}
                        </Button>
                      ) : null}
                      {canDelete ? (
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={Boolean(busyAction)}
                          onClick={() => void handleDeleteUpload(upload)}
                        >
                          {busyAction === `delete-${upload.id}` ? "Menghapus..." : "Hapus"}
                        </Button>
                      ) : null}
                    </div>
                  </div>
                );
              })
            ) : (
              <div className="text-sm text-studio-400">
                Belum ada draft upload untuk proyek ini. Lengkapi formulir di samping.
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
