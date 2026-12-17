import { useEffect, useState } from "react";
import {
  AudioLines,
  CircleAlert,
  CircleCheck,
  Clock,
  Film,
  FolderOpen,
  Image as ImageIcon,
  Info,
  Loader2,
  RefreshCw,
  TriangleAlert,
} from "lucide-react";
import type { AssetKind, AssetResponse, AssetScanResponse } from "@satset/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, cn } from "@satset/ui";

import { describeApiError } from "../../lib/errors";
import { formatBytes, formatDuration } from "../../lib/format";
import {
  projectKeys,
  useProjectAssetsQuery,
  useStudioApi,
} from "../../lib/projects";
import type { ProjectConfig } from "@satset/project-schema";

type AssetFilter = "all" | "visual" | "audio" | "invalid";

const KIND_LABEL: Record<AssetKind, string> = { visual: "Visual", audio: "Audio" };

function metaNumber(asset: AssetResponse, key: string): number | null {
  const value = asset.metadata[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function metaString(asset: AssetResponse, key: string): string | null {
  const value = asset.metadata[key];
  return typeof value === "string" && value ? value : null;
}

export function ProjectAssets({
  projectId,
  folders,
  onGoToConfig,
}: {
  projectId: string;
  folders: ProjectConfig["folders"];
  onGoToConfig: () => void;
}) {
  const api = useStudioApi();
  const queryClient = useQueryClient();
  const assetsQuery = useProjectAssetsQuery(projectId);
  const [scanningKind, setScanningKind] = useState<AssetKind | null>(null);
  const [scanResults, setScanResults] = useState<Partial<Record<AssetKind, AssetScanResponse>>>({});
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<AssetFilter>("all");

  const assets = assetsQuery.data?.items ?? [];
  const counts = {
    all: assets.length,
    visual: assets.filter((asset) => asset.kind === "visual").length,
    audio: assets.filter((asset) => asset.kind === "audio").length,
    invalid: assets.filter((asset) => !asset.isValid).length,
  };
  const visibleAssets = assets.filter((asset) => {
    if (filter === "all") return true;
    if (filter === "invalid") return !asset.isValid;
    return asset.kind === filter;
  });

  async function handleScan(kind: AssetKind) {
    const folder = folders[kind].trim();
    if (!folder || scanningKind) {
      return;
    }
    setScanningKind(kind);
    setError(null);
    try {
      const result = await api.scanProjectAssets(projectId, { folder, kind });
      queryClient.setQueryData(projectKeys.assets(api.getBaseUrl(), projectId), {
        items: result.assets,
        total: result.assets.length,
      });
      setScanResults((previous) => ({ ...previous, [kind]: result }));
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: projectKeys.detail(api.getBaseUrl(), projectId) }),
        queryClient.invalidateQueries({ queryKey: [projectKeys.all, api.getBaseUrl(), "list"] }),
      ]);
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setScanningKind(null);
    }
  }

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader>
          <CardTitle>Pemindai aset</CardTitle>
          <CardDescription>
            Backend membaca folder di komputer tempat backend berjalan. File asli tidak diubah atau
            dipindahkan. Thumbnail dan metadata disimpan di database aplikasi.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <ScanFolderCard
              kind="visual"
              folder={folders.visual}
              formats="MP4, MOV, MKV, WebM, AVI, JPG, JPEG, PNG, WebP, BMP"
              result={scanResults.visual}
              isScanning={scanningKind === "visual"}
              disabled={scanningKind !== null}
              onScan={() => void handleScan("visual")}
            />
            <ScanFolderCard
              kind="audio"
              folder={folders.audio}
              formats="MP3, WAV, FLAC, AAC, M4A, OGG"
              result={scanResults.audio}
              isScanning={scanningKind === "audio"}
              disabled={scanningKind !== null}
              onScan={() => void handleScan("audio")}
            />
          </div>

          <div className="flex items-start gap-2.5 rounded-xl border border-studio-700/70 bg-studio-900/50 p-3.5">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" aria-hidden />
            <p className="text-xs leading-relaxed text-studio-300">
              Folder diambil dari konfigurasi yang tersimpan. Untuk mengubah folder, buka tab{" "}
              <button
                type="button"
                onClick={onGoToConfig}
                className="cursor-pointer font-semibold text-sky-300 underline decoration-sky-400/40 underline-offset-2 hover:text-sky-200"
              >
                Konfigurasi
              </button>
              . Memindai ulang folder yang sama akan memperbarui aset dan menghapus aset dari folder
              itu yang filenya sudah tidak ada.
            </p>
          </div>

          {error ? (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border border-rose-400/25 bg-rose-500/[0.07] p-3.5"
            >
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden />
              <p className="text-sm leading-relaxed text-rose-100">{error}</p>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle>Aset proyek</CardTitle>
              <CardDescription>
                Hasil validasi nyata: durasi, resolusi, codec, dan thumbnail dari file asli.
              </CardDescription>
            </div>
            <Button
              variant="secondary"
              size="sm"
              disabled={assetsQuery.isFetching}
              onClick={() => void assetsQuery.refetch()}
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", assetsQuery.isFetching && "animate-spin")}
                aria-hidden
              />
              Muat ulang daftar
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Saring jenis aset">
            {(
              [
                ["all", "Semua"],
                ["visual", "Visual"],
                ["audio", "Audio"],
                ["invalid", "Tidak valid"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
                className={cn(
                  "cursor-pointer rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors",
                  filter === value
                    ? "border-sky-400/50 bg-sky-400/15 text-sky-200"
                    : "border-studio-700 bg-studio-900/50 text-studio-300 hover:border-sky-400/40 hover:text-white",
                )}
              >
                {label} ({counts[value]})
              </button>
            ))}
          </div>

          {assetsQuery.isPending ? (
            <div className="flex items-center gap-2 text-sm text-studio-300" role="status">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
              Memuat aset...
            </div>
          ) : assetsQuery.error ? (
            <div
              role="alert"
              className="rounded-xl border border-rose-400/25 bg-rose-500/[0.07] p-3.5 text-sm text-rose-100"
            >
              {describeApiError(assetsQuery.error).message}
            </div>
          ) : assets.length === 0 ? (
            <div className="rounded-xl border border-dashed border-studio-600 bg-studio-950/40 px-4 py-8 text-center">
              <FolderOpen className="mx-auto h-8 w-8 text-studio-500" aria-hidden />
              <p className="mt-3 text-sm font-medium text-studio-100">Belum ada aset</p>
              <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-studio-400">
                Isi folder visual atau audio di tab Konfigurasi, lalu tekan tombol pindai di atas.
                Folder harus berisi file media yang didukung.
              </p>
            </div>
          ) : visibleAssets.length === 0 ? (
            <p className="text-sm text-studio-400">Tidak ada aset untuk saringan ini.</p>
          ) : (
            <ul className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3">
              {visibleAssets.map((asset) => (
                <AssetCard key={asset.id} asset={asset} api={api} projectId={projectId} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function ScanFolderCard({
  kind,
  folder,
  formats,
  result,
  isScanning,
  disabled,
  onScan,
}: {
  kind: AssetKind;
  folder: string;
  formats: string;
  result?: AssetScanResponse;
  isScanning: boolean;
  disabled: boolean;
  onScan: () => void;
}) {
  const Icon = kind === "visual" ? Film : AudioLines;
  const trimmedFolder = folder.trim();
  return (
    <div className="flex flex-col rounded-xl border border-studio-700/60 bg-studio-900/45 p-4">
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-sky-400/25 bg-sky-400/10 text-sky-300">
          <Icon className="h-4 w-4" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-white">Folder {KIND_LABEL[kind].toLowerCase()}</p>
          <p className="mt-0.5 text-[11px] leading-relaxed text-studio-400">Format: {formats}</p>
        </div>
      </div>

      <div className="mt-3 rounded-lg border border-studio-700/60 bg-studio-950/50 px-3 py-2">
        {trimmedFolder ? (
          <code className="block break-all font-mono text-xs text-sky-200">{trimmedFolder}</code>
        ) : (
          <p className="text-xs text-amber-300">Folder belum diisi di Konfigurasi.</p>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button
          variant="accent"
          size="sm"
          disabled={!trimmedFolder || disabled}
          onClick={onScan}
          aria-label={`Pindai folder ${KIND_LABEL[kind].toLowerCase()}`}
        >
          {isScanning ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
          ) : (
            <RefreshCw className="h-3.5 w-3.5" aria-hidden />
          )}
          {isScanning ? "Memindai..." : `Pindai folder ${KIND_LABEL[kind].toLowerCase()}`}
        </Button>
      </div>

      {result ? (
        <div
          role="status"
          className={cn(
            "mt-3 flex items-start gap-2 rounded-lg border px-3 py-2.5 text-xs leading-relaxed",
            result.invalid > 0
              ? "border-amber-400/25 bg-amber-400/[0.06] text-amber-100"
              : "border-emerald-400/25 bg-emerald-400/[0.06] text-emerald-100",
          )}
        >
          {result.invalid > 0 ? (
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" aria-hidden />
          ) : (
            <CircleCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-300" aria-hidden />
          )}
          <span>
            {result.scanned} dipindai · {result.added} baru · {result.updated} diperbarui ·{" "}
            {result.removed} dihapus · {result.invalid} tidak valid
            {result.skippedFiles > 0 ? ` · ${result.skippedFiles} dilewati` : ""}
          </span>
        </div>
      ) : null}
    </div>
  );
}

function AssetThumbnail({ asset, api, projectId }: { asset: AssetResponse; api: ReturnType<typeof useStudioApi>; projectId: string }) {
  const [failed, setFailed] = useState(false);
  const src = api.assetThumbnailUrl(projectId, asset.id, asset.updatedAt);
  useEffect(() => {
    setFailed(false);
  }, [src]);

  if (!asset.hasThumbnail || failed) {
    return (
      <div className="flex h-full w-full flex-col items-center justify-center gap-1.5 bg-gradient-to-br from-studio-800 to-studio-950 text-studio-500">
        {asset.kind === "visual" ? (
          <ImageIcon className="h-8 w-8" aria-hidden />
        ) : (
          <AudioLines className="h-8 w-8" aria-hidden />
        )}
        <span className="text-[10px] font-semibold uppercase tracking-wider">
          {asset.isValid ? "Tanpa thumbnail" : "Thumbnail tidak tersedia"}
        </span>
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={`Thumbnail ${asset.filename}`}
      loading="lazy"
      onError={() => setFailed(true)}
      className="h-full w-full object-cover"
    />
  );
}

function AssetCard({
  asset,
  api,
  projectId,
}: {
  asset: AssetResponse;
  api: ReturnType<typeof useStudioApi>;
  projectId: string;
}) {
  const width = metaNumber(asset, "width");
  const height = metaNumber(asset, "height");
  const fps = metaNumber(asset, "fps");
  const channels = metaNumber(asset, "channels");
  const videoCodec = metaString(asset, "video_codec");
  const audioCodec = metaString(asset, "audio_codec");

  const facts: string[] = [];
  if (width && height) {
    facts.push(`${width}×${height}`);
  }
  if (videoCodec) {
    facts.push(videoCodec.toUpperCase());
  }
  if (fps) {
    facts.push(`${Number.isInteger(fps) ? fps : fps.toFixed(2)} fps`);
  }
  if (audioCodec) {
    facts.push(audioCodec.toUpperCase());
  }
  if (channels) {
    facts.push(channels === 1 ? "Mono" : channels === 2 ? "Stereo" : `${channels} kanal`);
  }

  return (
    <li
      className={cn(
        "flex min-w-0 flex-col overflow-hidden rounded-2xl border bg-studio-900/45",
        asset.isValid ? "border-studio-700/60" : "border-rose-400/35",
      )}
    >
      <div className="relative aspect-video w-full overflow-hidden bg-studio-950/70">
        <AssetThumbnail asset={asset} api={api} projectId={projectId} />
        <div className="absolute left-2 top-2 flex gap-1.5">
          <Badge variant={asset.kind === "visual" ? "info" : "accent"} className="backdrop-blur-sm">
            {KIND_LABEL[asset.kind]}
          </Badge>
        </div>
        <div className="absolute right-2 top-2">
          {asset.isValid ? (
            <Badge variant="success" className="backdrop-blur-sm">
              <CircleCheck className="h-3 w-3" aria-hidden />
              Valid
            </Badge>
          ) : (
            <Badge variant="danger" className="backdrop-blur-sm">
              <CircleAlert className="h-3 w-3" aria-hidden />
              Tidak valid
            </Badge>
          )}
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-2 p-3.5">
        <div>
          <p className="truncate text-sm font-semibold text-white" title={asset.filename}>
            {asset.filename}
          </p>
          <p className="mt-0.5 truncate font-mono text-[10px] text-studio-400" title={asset.relativePath}>
            {asset.relativePath}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-studio-300">
          {asset.durationSeconds !== null ? (
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3 w-3 text-sky-300" aria-hidden />
              {formatDuration(asset.durationSeconds)}
            </span>
          ) : null}
          <span>{formatBytes(asset.sizeBytes)}</span>
          {facts.length > 0 ? <span>{facts.join(" · ")}</span> : null}
        </div>

        {!asset.isValid && asset.validationError ? (
          <p className="rounded-lg border border-rose-400/25 bg-rose-500/[0.08] px-2.5 py-2 text-xs leading-relaxed text-rose-100">
            {asset.validationError}
          </p>
        ) : null}

        {asset.sha256 ? (
          <p
            className="mt-auto truncate font-mono text-[10px] text-studio-500"
            title={`SHA-256: ${asset.sha256}`}
          >
            SHA-256 {asset.sha256.slice(0, 16)}…
          </p>
        ) : null}
      </div>
    </li>
  );
}
