import { type ChangeEvent, useEffect, useState } from "react";

import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@satset/ui";

import { useSettingsStore } from "../stores/settings";

interface ProjectSummary {
  id: string;
  name: string;
}

interface ProjectListResponse {
  items: ProjectSummary[];
}

interface TimelineClip {
  id: string;
  trackId: string;
  assetId: string | null;
  position: number;
  startSeconds: number;
  durationSeconds: number;
  inPointSeconds: number;
  sourceDurationSeconds: number | null;
  label: string | null;
}

interface TimelineTrack {
  id: string;
  kind: string;
  name: string;
  position: number;
  locked: boolean;
  clips: TimelineClip[];
}

interface TimelineResponse {
  tracks: TimelineTrack[];
  totalDurationSeconds: number;
  clipCount: number;
}

interface Feedback {
  targetId: string;
  tone: "success" | "error";
  message: string;
}

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
  }
  return (await response.json()) as T;
}

const inputClass =
  "h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100";

export function TimelineEditorPage() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [isBusy, setIsBusy] = useState(false);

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

  async function loadTimeline(nextProjectId: string) {
    if (!nextProjectId) {
      setTimeline(null);
      return;
    }
    setError(null);
    setFeedback(null);
    try {
      const result = await fetchJson<TimelineResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/timeline`,
      );
      setTimeline(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat timeline.");
    }
  }

  useEffect(() => {
    void loadProjects();
  }, [apiBaseUrl]);

  useEffect(() => {
    void loadTimeline(projectId);
  }, [apiBaseUrl, projectId]);

  async function mutateTimeline(
    path: string,
    init: RequestInit,
    targetId: string,
    successMessage: string,
  ) {
    if (!projectId) return;
    setError(null);
    setFeedback(null);
    setIsBusy(true);
    try {
      const result = await fetchJson<TimelineResponse>(
        apiBaseUrl,
        `/projects/${projectId}/timeline${path}`,
        init,
      );
      setTimeline(result);
      setFeedback({ targetId, tone: "success", message: successMessage });
    } catch (caught) {
      const message = caught instanceof Error ? caught.message : "Gagal mengubah timeline.";
      setError(message);
      setFeedback({ targetId, tone: "error", message });
    } finally {
      setIsBusy(false);
    }
  }

  function updateTrack(track: TimelineTrack, patch: Record<string, unknown>) {
    const locked = patch.locked;
    const message =
      typeof locked === "boolean"
        ? locked
          ? "Track dikunci."
          : "Kunci track dibuka."
        : "Track diperbarui.";
    void mutateTimeline(
      `/tracks/${track.id}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      },
      track.id,
      message,
    );
  }

  function updateClip(
    clipId: string,
    values: { startSeconds: number; durationSeconds: number; inPointSeconds: number },
  ) {
    void mutateTimeline(
      `/clips/${clipId}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(values),
      },
      clipId,
      "Clip tersimpan.",
    );
  }

  function splitClip(clip: TimelineClip) {
    void mutateTimeline(
      `/clips/${clip.id}/split`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ atSeconds: clip.startSeconds + clip.durationSeconds / 2 }),
      },
      clip.id,
      "Clip dipotong menjadi dua.",
    );
  }

  function deleteClip(clip: TimelineClip) {
    void mutateTimeline(
      `/clips/${clip.id}`,
      { method: "DELETE" },
      clip.trackId,
      "Clip dihapus.",
    );
  }

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">PHASE 6 · Timeline Editor aktif</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Timeline Editor
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            Lihat track visual dan audio, ubah posisi dan in point clip, trim durasi audio, potong
            clip, serta kunci track. Perubahan langsung dipakai oleh render job berikutnya.
          </p>
        </div>
      </section>

      {error && !feedback ? (
        <div className="rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Pilih proyek</CardTitle>
          <CardDescription>Timeline berasal dari Timeline Planner di Playlist Manager.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <label className="min-w-60 flex-1 space-y-1.5 text-sm text-studio-200">
            <span>Proyek</span>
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
          </label>
          <Button
            variant="secondary"
            disabled={!projectId}
            onClick={() => void loadTimeline(projectId)}
          >
            Muat ulang
          </Button>
        </CardContent>
      </Card>

      {timeline ? (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-4">
              <div className="text-xs text-studio-400">Total durasi</div>
              <div className="mt-1 text-xl font-semibold text-white">
                {timeline.totalDurationSeconds.toFixed(2)} detik
              </div>
            </div>
            <div className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-4">
              <div className="text-xs text-studio-400">Jumlah clip</div>
              <div className="mt-1 text-xl font-semibold text-white">{timeline.clipCount}</div>
            </div>
            <div className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-4">
              <div className="text-xs text-studio-400">Jumlah track</div>
              <div className="mt-1 text-xl font-semibold text-white">{timeline.tracks.length}</div>
            </div>
          </div>

          {timeline.tracks.length ? (
            timeline.tracks.map((track) => (
              <Card key={track.id}>
                <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle>{track.name}</CardTitle>
                    <CardDescription>
                      Track {track.kind} · {track.clips.length} clip ·{" "}
                      {track.locked ? "terkunci" : "terbuka"}
                    </CardDescription>
                    {feedback?.targetId === track.id ? (
                      <p
                        role="status"
                        className={
                          feedback.tone === "error"
                            ? "mt-1 text-xs text-rose-300"
                            : "mt-1 text-xs text-emerald-300"
                        }
                      >
                        {feedback.message}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={isBusy}
                      onClick={() => updateTrack(track, { locked: !track.locked })}
                    >
                      {track.locked ? "Buka kunci" : "Kunci track"}
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  {track.clips.length ? (
                    track.clips.map((clip) => (
                      <ClipEditor
                        key={`${clip.id}-${clip.startSeconds}-${clip.durationSeconds}-${clip.inPointSeconds}`}
                        clip={clip}
                        trackKind={track.kind}
                        disabled={isBusy || track.locked}
                        feedback={feedback?.targetId === clip.id ? feedback : null}
                        onSave={updateClip}
                        onSplit={splitClip}
                        onDelete={deleteClip}
                      />
                    ))
                  ) : (
                    <div className="text-sm text-studio-400">Belum ada clip di track ini.</div>
                  )}
                </CardContent>
              </Card>
            ))
          ) : (
            <Card>
              <CardContent className="py-8 text-center text-sm text-studio-300">
                Timeline belum dibuat. Buka Playlist Manager, pilih playlist, lalu klik Buat
                timeline.
              </CardContent>
            </Card>
          )}
        </>
      ) : projectId ? (
        <Card>
          <CardContent className="py-8 text-center text-sm text-studio-400">
            Memuat timeline...
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}

function ClipEditor({
  clip,
  trackKind,
  disabled,
  feedback,
  onSave,
  onSplit,
  onDelete,
}: {
  clip: TimelineClip;
  trackKind: string;
  disabled: boolean;
  feedback: Feedback | null;
  onSave: (
    clipId: string,
    values: { startSeconds: number; durationSeconds: number; inPointSeconds: number },
  ) => void;
  onSplit: (clip: TimelineClip) => void;
  onDelete: (clip: TimelineClip) => void;
}) {
  const [startSeconds, setStartSeconds] = useState(clip.startSeconds);
  const [durationSeconds, setDurationSeconds] = useState(clip.durationSeconds);
  const [inPointSeconds, setInPointSeconds] = useState(clip.inPointSeconds);

  return (
    <div className="rounded-2xl border border-studio-700/60 bg-studio-900/45 p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium text-studio-100">{clip.label ?? "Clip tanpa nama"}</span>
        <span className="text-xs text-studio-400">Posisi {clip.position + 1}</span>
      </div>
      <div className="grid gap-2 sm:grid-cols-3">
        <label className="space-y-1 text-xs text-studio-400">
          <span>Mulai (detik)</span>
          <input
            type="number"
            min={0}
            step={0.05}
            className={inputClass}
            disabled={disabled}
            value={startSeconds}
            onChange={(event) => setStartSeconds(Number(event.target.value))}
          />
        </label>
        <label className="space-y-1 text-xs text-studio-400">
          <span>{trackKind === "visual" ? "Durasi (ikuti audio)" : "Durasi (detik)"}</span>
          <input
            type="number"
            min={0.05}
            step={0.05}
            className={inputClass}
            disabled={disabled || trackKind === "visual"}
            value={durationSeconds}
            onChange={(event) => setDurationSeconds(Number(event.target.value))}
          />
        </label>
        <label className="space-y-1 text-xs text-studio-400">
          <span>In point (detik)</span>
          <input
            type="number"
            min={0}
            step={0.05}
            className={inputClass}
            disabled={disabled}
            value={inPointSeconds}
            onChange={(event) => setInPointSeconds(Number(event.target.value))}
          />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button
          size="sm"
          disabled={disabled}
          onClick={() =>
            onSave(clip.id, {
              startSeconds: Math.max(0, startSeconds),
              durationSeconds,
              inPointSeconds: Math.max(0, inPointSeconds),
            })
          }
        >
          Simpan clip
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={disabled || clip.durationSeconds < 0.2}
          onClick={() => onSplit(clip)}
        >
          Potong tengah
        </Button>
        <Button
          variant="danger"
          size="sm"
          disabled={disabled}
          onClick={() => onDelete(clip)}
        >
          Hapus clip
        </Button>
        {feedback ? (
          <span
            role="status"
            className={
              feedback.tone === "error"
                ? "self-center text-xs text-rose-300"
                : "self-center text-xs text-emerald-300"
            }
          >
            {feedback.message}
          </span>
        ) : null}
      </div>
    </div>
  );
}
