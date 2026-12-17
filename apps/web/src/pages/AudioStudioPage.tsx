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

interface AudioMetadata {
  filename: string;
  durationSeconds: number | null;
  sampleRate: number | null;
  channels: number | null;
  codec: string | null;
  bitrateKbps: number | null;
  sizeBytes: number;
  sha256: string;
}

interface Loudness {
  integratedLufs: number | null;
  loudnessRangeLu: number | null;
  truePeakDbfs: number | null;
  thresholdLufs: number | null;
}

interface Waveform {
  peaks: number[];
  sampleRate: number;
  durationSeconds: number | null;
  points: number;
}

interface AnalyzeResponse {
  metadata: AudioMetadata;
  loudness: Loudness;
  waveform: Waveform | null;
}

interface NormalizeResponse {
  outputPath: string;
  cached: boolean;
  cacheKey: string | null;
  input: AudioMetadata;
  output: AudioMetadata;
  loudness: Loudness;
}

interface CacheEntry {
  key: string;
  sourcePath: string;
  outputPath: string;
  operation: string;
  sizeBytes: number;
  createdAt: string;
}

interface CacheListResponse {
  items: CacheEntry[];
  total: number;
}

interface ProjectSummary {
  id: string;
  name: string;
}

interface ProjectListResponse {
  items: ProjectSummary[];
  total: number;
}

interface AssetItem {
  id: string;
  kind: string;
  filename: string;
  metadata: Record<string, unknown>;
}

interface AssetListResponse {
  items: AssetItem[];
  total: number;
}

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
  }
  return (await response.json()) as T;
}

export function AudioStudioPage() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const [assets, setAssets] = useState<AssetItem[]>([]);
  const [assetId, setAssetId] = useState("");

  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [normalized, setNormalized] = useState<NormalizeResponse | null>(null);
  const [cache, setCache] = useState<CacheListResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isNormalizing, setIsNormalizing] = useState(false);

  const audioAssets = assets.filter((asset) => asset.kind === "audio");

  async function loadProjects() {
    try {
      const result = await fetchJson<ProjectListResponse>(apiBaseUrl, "/projects");
      setProjects(result.items);
      if (result.items.length > 0 && !projectId) {
        const firstProject = result.items[0];
        if (firstProject) setProjectId(firstProject.id);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat proyek.");
    }
  }

  async function loadAssets(nextProjectId: string) {
    if (!nextProjectId) {
      setAssets([]);
      setAssetId("");
      return;
    }
    try {
      const result = await fetchJson<AssetListResponse>(apiBaseUrl, `/projects/${nextProjectId}/assets`);
      setAssets(result.items);
      const firstAudio = result.items.find((asset) => asset.kind === "audio");
      setAssetId(firstAudio?.id ?? "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat aset.");
    }
  }

  async function loadCache() {
    try {
      setCache(await fetchJson<CacheListResponse>(apiBaseUrl, "/audio/cache"));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat cache audio.");
    }
  }

  useEffect(() => {
    void loadProjects();
    void loadCache();
  }, []);

  useEffect(() => {
    void loadAssets(projectId);
    setAnalysis(null);
    setNormalized(null);
  }, [projectId]);

  async function handleAnalyze() {
    if (!projectId || !assetId) return;
    setError(null);
    setIsAnalyzing(true);
    try {
      const result = await fetchJson<AnalyzeResponse>(apiBaseUrl, `/projects/${projectId}/audio/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ assetId, includeWaveform: true, waveformPoints: 160 }),
      });
      setAnalysis(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menganalisis audio.");
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleNormalize() {
    if (!projectId || !assetId) return;
    setError(null);
    setIsNormalizing(true);
    try {
      const result = await fetchJson<NormalizeResponse>(apiBaseUrl, `/projects/${projectId}/audio/normalize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ assetId, targetLufs: -16, useCache: true }),
      });
      setNormalized(result);
      await loadCache();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menormalisasi audio.");
    } finally {
      setIsNormalizing(false);
    }
  }

  async function handleClearCache() {
    setError(null);
    try {
      const response = await fetch(`${apiBaseUrl}/audio/cache`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ clearAll: true }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(payload?.detail ?? `Gagal mengosongkan cache (${response.status}).`);
      }
      await loadCache();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal mengosongkan cache.");
    }
  }

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">PHASE 2 · Audio Engine aktif</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Audio Studio
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            Pilih proyek dan aset audio yang sudah dipindai. Analisis dan normalisasi memakai
            file sumber aset dan menyimpan hasilnya di metadata aset.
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
          <CardTitle>Pilih sumber audio</CardTitle>
          <CardDescription>Gunakan aset audio dari Project Manager.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <select
              className="h-10 rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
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
              className="h-10 rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
              value={assetId}
              onChange={(event: ChangeEvent<HTMLSelectElement>) => setAssetId(event.target.value)}
              disabled={!projectId}
            >
              <option value="">Pilih aset audio</option>
              {audioAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.filename}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap gap-3">
            <Button onClick={() => void handleAnalyze()} disabled={!assetId || isAnalyzing}>
              {isAnalyzing ? "Menganalisis..." : "Analisis"}
            </Button>
            <Button variant="secondary" onClick={() => void handleNormalize()} disabled={!assetId || isNormalizing}>
              {isNormalizing ? "Menormalisasi..." : "Normalisasi"}
            </Button>
          </div>

          {analysis ? (
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="space-y-2 rounded-2xl border border-studio-700/70 bg-studio-950/40 p-4 text-sm">
                <div className="font-semibold text-studio-100">{analysis.metadata.filename}</div>
                <div className="text-studio-300">
                  Durasi: {analysis.metadata.durationSeconds?.toFixed(2) ?? "tidak tersedia"} detik
                </div>
                <div className="text-studio-300">
                  Sample rate: {analysis.metadata.sampleRate ?? "tidak tersedia"} Hz
                </div>
                <div className="text-studio-300">
                  Kanal: {analysis.metadata.channels ?? "tidak tersedia"}
                </div>
                <div className="text-studio-300">
                  Codec: {analysis.metadata.codec ?? "tidak tersedia"}
                </div>
                <div className="text-studio-300">
                  Bitrate: {analysis.metadata.bitrateKbps ?? "tidak tersedia"} kbps
                </div>
              </div>
              <div className="space-y-2 rounded-2xl border border-studio-700/70 bg-studio-950/40 p-4 text-sm">
                <div className="font-semibold text-studio-100">Loudness EBU R128</div>
                <div className="text-studio-300">
                  Integrated: {analysis.loudness.integratedLufs?.toFixed(2) ?? "tidak tersedia"} LUFS
                </div>
                <div className="text-studio-300">
                  True peak: {analysis.loudness.truePeakDbfs?.toFixed(2) ?? "tidak tersedia"} dBFS
                </div>
                <div className="text-studio-300">
                  LRA: {analysis.loudness.loudnessRangeLu?.toFixed(2) ?? "tidak tersedia"} LU
                </div>
                <div className="text-studio-300">
                  Threshold: {analysis.loudness.thresholdLufs?.toFixed(2) ?? "tidak tersedia"} LUFS
                </div>
              </div>
              {analysis.waveform ? (
                <div className="lg:col-span-2">
                  <div className="mb-2 text-sm font-semibold text-studio-100">Waveform</div>
                  <div className="flex h-24 items-end gap-px rounded-2xl border border-studio-700/70 bg-studio-950/40 p-3">
                    {analysis.waveform.peaks.map((peak, index) => (
                      <div
                        key={index}
                        className="flex-1 rounded-sm bg-sky-400/70"
                        style={{ height: `${Math.max(2, peak * 100)}%` }}
                      />
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}

          {normalized ? (
            <div className="rounded-2xl border border-emerald-400/30 bg-emerald-500/10 p-4 text-sm text-emerald-50">
              <div className="font-semibold">
                {normalized.cached ? "Hasil dari cache" : "Hasil normalisasi baru"}
              </div>
              <div className="mt-1 break-all text-emerald-100/90">{normalized.outputPath}</div>
              <div className="mt-2 text-emerald-100/80">
                Loudness hasil: {normalized.loudness.integratedLufs?.toFixed(2) ?? "tidak tersedia"}{" "}
                LUFS · True peak:{" "}
                {normalized.loudness.truePeakDbfs?.toFixed(2) ?? "tidak tersedia"} dBFS
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Cache audio</CardTitle>
          <CardDescription>Daftar file hasil pemrosesan yang disimpan di backend.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="text-sm text-studio-300">Total: {cache?.total ?? 0}</div>
            <Button variant="secondary" onClick={() => void handleClearCache()}>
              Kosongkan cache
            </Button>
          </div>
          <div className="space-y-2">
            {cache?.items.length ? (
              cache.items.map((entry) => (
                <div
                  key={entry.key}
                  className="rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-xs text-studio-200"
                >
                  <div className="font-medium text-studio-100">{entry.key}</div>
                  <div className="mt-1 break-all text-studio-400">{entry.outputPath}</div>
                </div>
              ))
            ) : (
              <div className="text-sm text-studio-400">Cache kosong.</div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
