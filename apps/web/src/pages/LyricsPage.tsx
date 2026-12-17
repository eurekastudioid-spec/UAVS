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

interface AssetItem {
  id: string;
  kind: string;
  filename: string;
}

interface AssetListResponse {
  items: AssetItem[];
}

interface LyricSegment {
  id: string;
  position: number;
  startMs: number;
  endMs: number;
  text: string;
}

interface LyricsDetail {
  id: string;
  projectId: string;
  title: string;
  sourceType: string;
  language: string | null;
  rawText: string | null;
  segments: LyricSegment[];
}

interface LyricsListResponse {
  items: LyricsDetail[];
  total: number;
}

interface SegmentDraft {
  startMs: number;
  endMs: number;
  text: string;
}

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

const inputClass =
  "h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100";

export function LyricsPage() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const [audioAssets, setAudioAssets] = useState<AssetItem[]>([]);
  const [assetId, setAssetId] = useState("");
  const [lyricsList, setLyricsList] = useState<LyricsDetail[]>([]);
  const [selectedLyricsId, setSelectedLyricsId] = useState("");
  const [current, setCurrent] = useState<LyricsDetail | null>(null);
  const [drafts, setDrafts] = useState<SegmentDraft[]>([]);

  const [title, setTitle] = useState("");
  const [sourceType, setSourceType] = useState("lrc");
  const [language, setLanguage] = useState("id");
  const [rawText, setRawText] = useState("");

  const [currentTime, setCurrentTime] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [segmentFeedback, setSegmentFeedback] = useState<{
    tone: "success" | "error";
    message: string;
  } | null>(null);

  const activeIndex = drafts.findIndex(
    (item) => currentTime * 1000 >= item.startMs && currentTime * 1000 < item.endMs,
  );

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

  async function loadAssets(nextProjectId: string) {
    if (!nextProjectId) {
      setAudioAssets([]);
      setAssetId("");
      return;
    }
    try {
      const result = await fetchJson<AssetListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/assets`,
      );
      const audio = result.items.filter((item) => item.kind === "audio");
      setAudioAssets(audio);
      setAssetId(audio[0]?.id ?? "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat aset audio.");
    }
  }

  async function loadLyrics(nextProjectId: string) {
    if (!nextProjectId) {
      setLyricsList([]);
      setSelectedLyricsId("");
      setCurrent(null);
      setDrafts([]);
      return;
    }
    try {
      const result = await fetchJson<LyricsListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/lyrics`,
      );
      setLyricsList(result.items);
      setSelectedLyricsId((currentId) =>
        result.items.some((item) => item.id === currentId) ? currentId : (result.items[0]?.id ?? ""),
      );
      if (!result.items.length) {
        setCurrent(null);
        setDrafts([]);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat daftar lirik.");
    }
  }

  async function loadLyricsDetail(nextProjectId: string, lyricsId: string) {
    if (!nextProjectId || !lyricsId) {
      setCurrent(null);
      setDrafts([]);
      return;
    }
    try {
      const result = await fetchJson<LyricsDetail>(
        apiBaseUrl,
        `/projects/${nextProjectId}/lyrics/${lyricsId}`,
      );
      setCurrent(result);
      setDrafts(
        result.segments.map((segment) => ({
          startMs: segment.startMs,
          endMs: segment.endMs,
          text: segment.text,
        })),
      );
      setSegmentFeedback(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat detail lirik.");
    }
  }

  useEffect(() => {
    void loadProjects();
  }, [apiBaseUrl]);

  useEffect(() => {
    void loadAssets(projectId);
    void loadLyrics(projectId);
    setCurrentTime(0);
  }, [apiBaseUrl, projectId]);

  useEffect(() => {
    void loadLyricsDetail(projectId, selectedLyricsId);
  }, [apiBaseUrl, projectId, selectedLyricsId]);

  async function handleCreateLyrics() {
    if (!projectId || !title.trim()) return;
    setError(null);
    setIsCreating(true);
    try {
      const created = await fetchJson<LyricsDetail>(
        apiBaseUrl,
        `/projects/${projectId}/lyrics`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: title.trim(),
            sourceType,
            language: language.trim() || null,
            rawText,
          }),
        },
      );
      setTitle("");
      setRawText("");
      setSegmentFeedback(null);
      await loadLyrics(projectId);
      setSelectedLyricsId(created.id);
      setCurrent(created);
      setDrafts(
        created.segments.map((segment) => ({
          startMs: segment.startMs,
          endMs: segment.endMs,
          text: segment.text,
        })),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membuat lirik.");
    } finally {
      setIsCreating(false);
    }
  }

  async function handleSaveSegments() {
    if (!projectId || !current) return;
    setError(null);
    setSegmentFeedback(null);
    setIsSaving(true);
    try {
      const payload = {
        segments: drafts
          .filter((item) => item.text.trim().length > 0)
          .map((item) => ({
            startMs: Math.max(0, Math.round(item.startMs)),
            endMs: Math.max(0, Math.round(item.endMs)),
            text: item.text.trim(),
          })),
      };
      const saved = await fetchJson<LyricsDetail>(
        apiBaseUrl,
        `/projects/${projectId}/lyrics/${current.id}/segments`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      setCurrent(saved);
      setDrafts(
        saved.segments.map((segment) => ({
          startMs: segment.startMs,
          endMs: segment.endMs,
          text: segment.text,
        })),
      );
      setLyricsList((items) => items.map((item) => (item.id === saved.id ? saved : item)));
      setSegmentFeedback({ tone: "success", message: "Segmen tersimpan." });
    } catch (caught) {
      const message = caught instanceof Error ? caught.message : "Gagal menyimpan segmen lirik.";
      setError(message);
      setSegmentFeedback({ tone: "error", message });
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDeleteLyrics() {
    if (!projectId || !current) return;
    setError(null);
    setSegmentFeedback(null);
    setIsDeleting(true);
    try {
      await fetchJson<void>(apiBaseUrl, `/projects/${projectId}/lyrics/${current.id}`, {
        method: "DELETE",
      });
      setSelectedLyricsId("");
      setCurrent(null);
      setDrafts([]);
      await loadLyrics(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menghapus lirik.");
    } finally {
      setIsDeleting(false);
    }
  }

  function updateDraft(index: number, patch: Partial<SegmentDraft>) {
    setSegmentFeedback(null);
    setDrafts((items) =>
      items.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)),
    );
  }

  function addDraft() {
    const last = drafts[drafts.length - 1];
    const startMs = last ? last.endMs : 0;
    setSegmentFeedback(null);
    setDrafts((items) => [...items, { startMs, endMs: startMs + 3000, text: "" }]);
  }

  function removeDraft(index: number) {
    setSegmentFeedback(null);
    setDrafts((items) => items.filter((_, itemIndex) => itemIndex !== index));
  }

  const activeText = activeIndex >= 0 ? drafts[activeIndex]?.text : null;

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">PHASE 6 · Lyrics & Karaoke aktif</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Lyrics &amp; Karaoke
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            Impor lirik LRC, SRT, atau TXT, atur timestamp per baris, lalu cek sinkronisasi dengan
            audio aset proyek.
          </p>
        </div>
      </section>

      {error && segmentFeedback?.tone !== "error" ? (
        <div className="rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-100">
          {error}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Pilih proyek</CardTitle>
          <CardDescription>Lirik dan audio mengikuti proyek yang dipilih.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2">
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
          <select
            className={inputClass}
            value={selectedLyricsId}
            disabled={!lyricsList.length}
            onChange={(event) => setSelectedLyricsId(event.target.value)}
          >
            <option value="">Pilih lirik</option>
            {lyricsList.map((item) => (
              <option key={item.id} value={item.id}>
                {item.title} ({item.sourceType.toUpperCase()})
              </option>
            ))}
          </select>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Impor lirik</CardTitle>
            <CardDescription>
              Buat dokumen lirik baru dari teks LRC, SRT, atau TXT.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <input
              className={inputClass}
              placeholder="Judul lirik"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <select
                className={inputClass}
                value={sourceType}
                onChange={(event) => setSourceType(event.target.value)}
              >
                <option value="lrc">LRC</option>
                <option value="srt">SRT</option>
                <option value="txt">TXT</option>
              </select>
              <input
                className={inputClass}
                placeholder="Bahasa (opsional)"
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
              />
            </div>
            <textarea
              className="min-h-40 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 py-2 font-mono text-xs text-studio-100"
              placeholder="[00:01.00] Baris lirik pertama"
              value={rawText}
              onChange={(event) => setRawText(event.target.value)}
            />
            <Button
              onClick={() => void handleCreateLyrics()}
              disabled={!projectId || !title.trim() || isCreating}
            >
              {isCreating ? "Mengimpor..." : "Impor lirik"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Preview karaoke</CardTitle>
            <CardDescription>Gunakan audio aset proyek untuk memeriksa sinkronisasi.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <select
              className={inputClass}
              value={assetId}
              disabled={!audioAssets.length}
              onChange={(event) => setAssetId(event.target.value)}
            >
              <option value="">Pilih aset audio</option>
              {audioAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.filename}
                </option>
              ))}
            </select>
            {projectId && assetId ? (
              <audio
                controls
                className="w-full"
                src={`${apiBaseUrl}/projects/${projectId}/assets/${assetId}/audio`}
                onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime)}
                onSeeked={(event) => setCurrentTime(event.currentTarget.currentTime)}
              />
            ) : (
              <div className="text-sm text-studio-400">Belum ada aset audio untuk proyek ini.</div>
            )}
            <div className="flex min-h-28 items-center justify-center rounded-2xl border border-sky-400/25 bg-gradient-to-br from-sky-500/15 to-studio-950/60 p-5 text-center text-lg font-semibold text-white">
              {activeText || "Tekan play untuk melihat baris yang aktif."}
            </div>
            {current ? (
              <div className="text-xs text-studio-400">
                {current.title} · {drafts.length} baris
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>

      {current ? (
        <Card>
          <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle>Editor segmen: {current.title}</CardTitle>
              <CardDescription>
                Ubah waktu mulai, waktu selesai (milidetik), dan teks tiap baris.
              </CardDescription>
            </div>
            <Button
              variant="danger"
              size="sm"
              disabled={isDeleting}
              onClick={() => void handleDeleteLyrics()}
            >
              {isDeleting ? "Menghapus..." : "Hapus lirik"}
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {drafts.map((segment, index) => {
              const isActive = index === activeIndex;
              return (
                <div
                  key={index}
                  className={
                    isActive
                      ? "grid gap-2 rounded-2xl border border-sky-400/50 bg-sky-500/10 p-3 sm:grid-cols-[110px_110px_1fr_auto]"
                      : "grid gap-2 rounded-2xl border border-studio-700/60 bg-studio-900/45 p-3 sm:grid-cols-[110px_110px_1fr_auto]"
                  }
                >
                  <input
                    type="number"
                    min={0}
                    className={inputClass}
                    aria-label={`Waktu mulai baris ${index + 1}`}
                    value={segment.startMs}
                    onChange={(event) =>
                      updateDraft(index, { startMs: Number(event.target.value) })
                    }
                  />
                  <input
                    type="number"
                    min={0}
                    className={inputClass}
                    aria-label={`Waktu selesai baris ${index + 1}`}
                    value={segment.endMs}
                    onChange={(event) => updateDraft(index, { endMs: Number(event.target.value) })}
                  />
                  <input
                    className={inputClass}
                    aria-label={`Teks baris ${index + 1}`}
                    value={segment.text}
                    onChange={(event) => updateDraft(index, { text: event.target.value })}
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-10"
                    onClick={() => removeDraft(index)}
                  >
                    Hapus
                  </Button>
                </div>
              );
            })}
            <div className="flex flex-wrap items-center gap-3 border-t border-studio-700/60 pt-4">
              <Button variant="secondary" onClick={addDraft}>
                Tambah baris
              </Button>
              <Button onClick={() => void handleSaveSegments()} disabled={isSaving}>
                {isSaving ? "Menyimpan..." : "Simpan segmen"}
              </Button>
              {segmentFeedback ? (
                <span
                  role="status"
                  className={
                    segmentFeedback.tone === "error"
                      ? "text-xs text-rose-300"
                      : "text-xs text-emerald-300"
                  }
                >
                  {segmentFeedback.message}
                </span>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
