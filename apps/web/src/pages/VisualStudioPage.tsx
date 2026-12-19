import { type ChangeEvent, useEffect, useRef, useState } from "react";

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

type VisualSection = "visual" | "looper" | "visualizer";

interface ProjectSummary {
  id: string;
  name: string;
}

interface ProjectListResponse {
  items: ProjectSummary[];
}

interface VisualSettings {
  camera: string;
  cameraStrength: number;
  brightness: number;
  contrast: number;
  saturation: number;
  transition: string;
  transitionDuration: number;
  loopVideos: boolean;
  visualizer: string;
  visualizerColor: string;
  visualizerPosition: string;
  visualizerOpacity: number;
}

interface AssetSummary {
  id: string;
  kind: string;
  filename: string;
  isValid: boolean;
}

interface AssetListResponse {
  items: AssetSummary[];
}

interface OverlayConfig {
  position: string;
  widthPercent: number;
  opacity: number;
  marginPercent: number;
}

interface OverlayItem {
  id: string;
  name: string;
  assetId: string | null;
  enabled: boolean;
  config: OverlayConfig;
}

interface OverlayListResponse {
  items: OverlayItem[];
}

const DEFAULT_SETTINGS: VisualSettings = {
  camera: "none",
  cameraStrength: 1.15,
  brightness: 0,
  contrast: 1,
  saturation: 1,
  transition: "none",
  transitionDuration: 0.5,
  loopVideos: false,
  visualizer: "off",
  visualizerColor: "#38bdf8",
  visualizerPosition: "bottom",
  visualizerOpacity: 0.7,
};

const SECTION_COPY: Record<VisualSection, { title: string; badge: string; detail: string }> = {
  visual: {
    title: "Video Studio",
    badge: "PHASE 5 · Visual Engine aktif",
    detail:
      "Atur gerakan kamera, color grading, dan transisi. Pengaturan ini dipakai saat render job berikutnya.",
  },
  looper: {
    title: "Looper Studio",
    badge: "PHASE 5 · Looper aktif",
    detail: "Ulangi visual video yang lebih pendek dari audio sampai durasi segmen terpenuhi.",
  },
  visualizer: {
    title: "Visualizer",
    badge: "PHASE 5 · Visualizer aktif",
    detail: "Tambahkan visual reaktif audio dari timeline ke video hasil render.",
  },
};

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
  }
  return (await response.json()) as T;
}

const selectClass =
  "h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100";
const inputClass =
  "h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100";

export function VisualStudioPage({ section }: { section: VisualSection }) {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);
  const copy = SECTION_COPY[section];

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const projectIdRef = useRef(projectId);
  projectIdRef.current = projectId;
  const [settings, setSettings] = useState<VisualSettings>(DEFAULT_SETTINGS);
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [overlays, setOverlays] = useState<OverlayItem[]>([]);
  const [imageAssets, setImageAssets] = useState<AssetSummary[]>([]);
  const [overlayName, setOverlayName] = useState("");
  const [overlayAssetId, setOverlayAssetId] = useState("");
  const [overlayPosition, setOverlayPosition] = useState("top-right");
  const [overlayWidth, setOverlayWidth] = useState(15);
  const [overlayOpacity, setOverlayOpacity] = useState(1);
  const [overlayMargin, setOverlayMargin] = useState(2);
  const [isSavingOverlay, setIsSavingOverlay] = useState(false);

  function patch(next: Partial<VisualSettings>) {
    setSettings((current) => ({ ...current, ...next }));
    setSaved(false);
  }

  useEffect(() => {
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
    void loadProjects();
  }, [apiBaseUrl]);

  useEffect(() => {
    async function loadSettings(nextProjectId: string) {
      if (!nextProjectId) {
        setSettings(DEFAULT_SETTINGS);
        return;
      }
      setIsLoading(true);
      setSaved(false);
      try {
        const result = await fetchJson<VisualSettings>(
          apiBaseUrl,
          `/projects/${nextProjectId}/visual-settings`,
        );
        setSettings(result);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Gagal memuat pengaturan visual.");
      } finally {
        setIsLoading(false);
      }
    }
    void loadSettings(projectId);
  }, [apiBaseUrl, projectId]);

  useEffect(() => {
    let cancelled = false;
    setOverlays([]);
    setImageAssets([]);
    setOverlayAssetId("");
    async function loadOverlays(nextProjectId: string) {
      if (!nextProjectId) return;
      try {
        const [assetResult, overlayResult] = await Promise.all([
          fetchJson<AssetListResponse>(apiBaseUrl, `/projects/${nextProjectId}/assets`),
          fetchJson<OverlayListResponse>(apiBaseUrl, `/projects/${nextProjectId}/overlays`),
        ]);
        if (cancelled) return;
        const images = assetResult.items.filter(
          (item) =>
            item.kind === "visual" &&
            item.isValid &&
            /\.(png|jpe?g|webp|bmp)$/i.test(item.filename),
        );
        setImageAssets(images);
        setOverlayAssetId(images[0]?.id ?? "");
        setOverlays(overlayResult.items);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof Error ? caught.message : "Gagal memuat overlay logo.");
      }
    }
    void loadOverlays(projectId);
    return () => {
      cancelled = true;
    };
  }, [apiBaseUrl, projectId]);

  async function reloadOverlays(targetProjectId: string) {
    if (!targetProjectId) return;
    const result = await fetchJson<OverlayListResponse>(
      apiBaseUrl,
      `/projects/${targetProjectId}/overlays`,
    );
    if (projectIdRef.current !== targetProjectId) return;
    setOverlays(result.items);
  }

  async function handleAddOverlay() {
    if (!projectId || !overlayAssetId) return;
    setError(null);
    setIsSavingOverlay(true);
    try {
      await fetchJson<OverlayItem>(apiBaseUrl, `/projects/${projectId}/overlays`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: overlayName.trim() || "Logo",
          assetId: overlayAssetId,
          enabled: true,
          config: {
            position: overlayPosition,
            widthPercent: overlayWidth,
            opacity: overlayOpacity,
            marginPercent: overlayMargin,
          },
        }),
      });
      setOverlayName("");
      await reloadOverlays(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menambah overlay logo.");
    } finally {
      setIsSavingOverlay(false);
    }
  }

  async function handleToggleOverlay(overlay: OverlayItem) {
    if (!projectId) return;
    setError(null);
    try {
      await fetchJson<OverlayItem>(apiBaseUrl, `/projects/${projectId}/overlays/${overlay.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: !overlay.enabled }),
      });
      await reloadOverlays(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal mengubah overlay logo.");
    }
  }

  async function handleDeleteOverlay(overlayId: string) {
    if (!projectId) return;
    setError(null);
    try {
      const response = await fetch(
        `${apiBaseUrl}/projects/${projectId}/overlays/${overlayId}`,
        { method: "DELETE" },
      );
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
      }
      await reloadOverlays(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menghapus overlay logo.");
    }
  }

  async function handleSave() {
    if (!projectId) return;
    setError(null);
    setIsSaving(true);
    try {
      const result = await fetchJson<VisualSettings>(
        apiBaseUrl,
        `/projects/${projectId}/visual-settings`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(settings),
        },
      );
      setSettings(result);
      setSaved(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menyimpan pengaturan visual.");
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">{copy.badge}</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            {copy.title}
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            {copy.detail}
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
          <CardDescription>Pengaturan visual disimpan per proyek.</CardDescription>
        </CardHeader>
        <CardContent>
          <select
            className={selectClass}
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

      <Card>
        <CardHeader>
          <CardTitle>{copy.title}</CardTitle>
          <CardDescription>
            {isLoading ? "Memuat pengaturan..." : "Semua nilai di bawah dipakai oleh FFmpeg saat render."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {section === "visual" ? (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Gerakan kamera</span>
                  <select
                    className={selectClass}
                    value={settings.camera}
                    onChange={(event) => patch({ camera: event.target.value })}
                  >
                    <option value="none">Tanpa gerakan</option>
                    <option value="ken-burns">Ken Burns</option>
                    <option value="zoom-in">Zoom in</option>
                    <option value="zoom-out">Zoom out</option>
                    <option value="pan-left">Pan kiri</option>
                    <option value="pan-right">Pan kanan</option>
                    <option value="pan-up">Pan atas</option>
                    <option value="pan-down">Pan bawah</option>
                  </select>
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Kekuatan gerakan: {settings.cameraStrength.toFixed(2)}x</span>
                  <input
                    type="range"
                    min={1}
                    max={2}
                    step={0.05}
                    className="w-full"
                    disabled={settings.camera === "none"}
                    value={settings.cameraStrength}
                    onChange={(event) => patch({ cameraStrength: Number(event.target.value) })}
                  />
                </label>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Brightness: {settings.brightness.toFixed(2)}</span>
                  <input
                    type="range"
                    min={-0.5}
                    max={0.5}
                    step={0.01}
                    className="w-full"
                    value={settings.brightness}
                    onChange={(event) => patch({ brightness: Number(event.target.value) })}
                  />
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Contrast: {settings.contrast.toFixed(2)}</span>
                  <input
                    type="range"
                    min={0.5}
                    max={1.5}
                    step={0.01}
                    className="w-full"
                    value={settings.contrast}
                    onChange={(event) => patch({ contrast: Number(event.target.value) })}
                  />
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Saturation: {settings.saturation.toFixed(2)}</span>
                  <input
                    type="range"
                    min={0}
                    max={2}
                    step={0.01}
                    className="w-full"
                    value={settings.saturation}
                    onChange={(event) => patch({ saturation: Number(event.target.value) })}
                  />
                </label>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Transisi antarsegmen</span>
                  <select
                    className={selectClass}
                    value={settings.transition}
                    onChange={(event) => patch({ transition: event.target.value })}
                  >
                    <option value="none">Potong langsung</option>
                    <option value="fade">Fade in/out</option>
                  </select>
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Durasi transisi: {settings.transitionDuration.toFixed(2)} detik</span>
                  <input
                    type="range"
                    min={0.1}
                    max={2}
                    step={0.05}
                    className="w-full"
                    disabled={settings.transition === "none"}
                    value={settings.transitionDuration}
                    onChange={(event) => patch({ transitionDuration: Number(event.target.value) })}
                  />
                </label>
              </div>
            </>
          ) : null}

          {section === "looper" ? (
            <label className="flex items-start gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 p-4 text-sm text-studio-200">
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4"
                checked={settings.loopVideos}
                onChange={(event) => patch({ loopVideos: event.target.checked })}
              />
              <span>
                <span className="block font-medium text-studio-100">Loop visual video</span>
                <span className="mt-1 block text-xs leading-relaxed text-studio-400">
                  Visual video yang lebih pendek dari audio diulang sampai durasi segmen selesai.
                  Visual gambar sudah otomatis diulang.
                </span>
              </span>
            </label>
          ) : null}

          {section === "visualizer" ? (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Model visualizer</span>
                  <select
                    className={selectClass}
                    value={settings.visualizer}
                    onChange={(event) => patch({ visualizer: event.target.value })}
                  >
                    <option value="off">Nonaktif</option>
                    <option value="waveform">Waveform</option>
                    <option value="bars">Frequency bars</option>
                    <option value="spectrum">Spectrum</option>
                  </select>
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Posisi</span>
                  <select
                    className={selectClass}
                    disabled={settings.visualizer === "off"}
                    value={settings.visualizerPosition}
                    onChange={(event) => patch({ visualizerPosition: event.target.value })}
                  >
                    <option value="bottom">Bawah</option>
                    <option value="center">Tengah</option>
                    <option value="top">Atas</option>
                  </select>
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Warna (waveform dan bars)</span>
                  <input
                    type="color"
                    className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-1 disabled:opacity-40"
                    disabled={settings.visualizer === "off"}
                    value={settings.visualizerColor}
                    onChange={(event) => patch({ visualizerColor: event.target.value })}
                  />
                </label>
                <label className="space-y-1.5 text-sm text-studio-200">
                  <span>Transparansi: {settings.visualizerOpacity.toFixed(2)}</span>
                  <input
                    type="range"
                    min={0.1}
                    max={1}
                    step={0.05}
                    className="w-full"
                    disabled={settings.visualizer === "off"}
                    value={settings.visualizerOpacity}
                    onChange={(event) => patch({ visualizerOpacity: Number(event.target.value) })}
                  />
                </label>
              </div>
            </>
          ) : null}

          <div className="flex flex-wrap items-center gap-3 border-t border-studio-700/60 pt-4">
            <Button onClick={() => void handleSave()} disabled={!projectId || isSaving || isLoading}>
              {isSaving ? "Menyimpan..." : "Simpan pengaturan"}
            </Button>
            {saved ? <span className="text-xs text-emerald-300">Pengaturan tersimpan.</span> : null}
          </div>
        </CardContent>
      </Card>

      {section === "visual" ? (
        <Card>
          <CardHeader>
            <CardTitle>Overlay logo</CardTitle>
            <CardDescription>
              Logo gambar ditempel di atas video hasil render. Posisi, lebar, dan transparansi
              dipakai FFmpeg saat render job berikutnya.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="space-y-1.5 text-sm text-studio-200">
                <span>Gambar logo</span>
                <select
                  className={selectClass}
                  value={overlayAssetId}
                  disabled={!imageAssets.length}
                  onChange={(event) => setOverlayAssetId(event.target.value)}
                >
                  {imageAssets.length ? (
                    imageAssets.map((asset) => (
                      <option key={asset.id} value={asset.id}>
                        {asset.filename}
                      </option>
                    ))
                  ) : (
                    <option value="">Belum ada aset gambar</option>
                  )}
                </select>
              </label>
              <label className="space-y-1.5 text-sm text-studio-200">
                <span>Nama overlay</span>
                <input
                  className={inputClass}
                  placeholder="Logo"
                  maxLength={160}
                  value={overlayName}
                  onChange={(event) => setOverlayName(event.target.value)}
                />
              </label>
              <label className="space-y-1.5 text-sm text-studio-200">
                <span>Posisi</span>
                <select
                  className={selectClass}
                  value={overlayPosition}
                  onChange={(event) => setOverlayPosition(event.target.value)}
                >
                  <option value="top-left">Kiri atas</option>
                  <option value="top-right">Kanan atas</option>
                  <option value="bottom-left">Kiri bawah</option>
                  <option value="bottom-right">Kanan bawah</option>
                  <option value="center">Tengah</option>
                </select>
              </label>
              <label className="space-y-1.5 text-sm text-studio-200">
                <span>Lebar: {overlayWidth}% dari lebar video</span>
                <input
                  type="range"
                  min={1}
                  max={100}
                  step={1}
                  className="w-full"
                  value={overlayWidth}
                  onChange={(event) => setOverlayWidth(Number(event.target.value))}
                />
              </label>
              <label className="space-y-1.5 text-sm text-studio-200">
                <span>Transparansi: {overlayOpacity.toFixed(2)}</span>
                <input
                  type="range"
                  min={0.1}
                  max={1}
                  step={0.05}
                  className="w-full"
                  value={overlayOpacity}
                  onChange={(event) => setOverlayOpacity(Number(event.target.value))}
                />
              </label>
              <label className="space-y-1.5 text-sm text-studio-200">
                <span>Margin: {overlayMargin}% dari sisi video</span>
                <input
                  type="range"
                  min={0}
                  max={20}
                  step={0.5}
                  className="w-full"
                  value={overlayMargin}
                  onChange={(event) => setOverlayMargin(Number(event.target.value))}
                />
              </label>
            </div>
            <Button
              onClick={() => void handleAddOverlay()}
              disabled={!projectId || !overlayAssetId || isSavingOverlay}
            >
              {isSavingOverlay ? "Menambah..." : "Tambah overlay"}
            </Button>

            {overlays.length ? (
              <div className="space-y-2">
                {overlays.map((overlay) => (
                  <div
                    key={overlay.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 p-3 text-sm"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-studio-100">{overlay.name}</span>
                        <Badge variant={overlay.enabled ? "success" : "neutral"}>
                          {overlay.enabled ? "Aktif" : "Nonaktif"}
                        </Badge>
                      </div>
                      <div className="mt-1 text-xs text-studio-400">
                        {overlay.config.position} · lebar {overlay.config.widthPercent}% ·
                        transparansi {overlay.config.opacity} · margin {overlay.config.marginPercent}%
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => void handleToggleOverlay(overlay)}
                      >
                        {overlay.enabled ? "Nonaktifkan" : "Aktifkan"}
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        onClick={() => void handleDeleteOverlay(overlay.id)}
                      >
                        Hapus
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-sm text-studio-400">Belum ada overlay logo untuk proyek ini.</div>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
