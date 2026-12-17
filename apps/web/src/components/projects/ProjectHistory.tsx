import { useState } from "react";
import { Eye, EyeOff, History, Loader2, RotateCcw } from "lucide-react";
import type { ConfigVersionDetail, ProjectDetail } from "@satset/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@satset/ui";

import { describeApiError } from "../../lib/errors";
import { formatDateTime } from "../../lib/format";
import {
  projectKeys,
  useConfigHistoryQuery,
  useProjectDetailQuery,
  useStudioApi,
} from "../../lib/projects";

export function ProjectHistory({
  projectId,
  onRestored,
  onNotify,
  busy,
}: {
  projectId: string;
  onRestored: (project: ProjectDetail) => void;
  onNotify: (tone: "success" | "danger", text: string) => void;
  busy?: boolean;
}) {
  const api = useStudioApi();
  const queryClient = useQueryClient();
  const historyQuery = useConfigHistoryQuery(projectId);
  const detailQuery = useProjectDetailQuery(projectId);
  const [expandedVersion, setExpandedVersion] = useState<number | null>(null);
  const [expandedDetail, setExpandedDetail] = useState<ConfigVersionDetail | null>(null);
  const [loadingVersion, setLoadingVersion] = useState<number | null>(null);
  const [restoringVersion, setRestoringVersion] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function toggleDetail(version: number) {
    if (expandedVersion === version) {
      setExpandedVersion(null);
      setExpandedDetail(null);
      return;
    }
    setLoadingVersion(version);
    setError(null);
    try {
      const detail = await api.getConfigVersion(projectId, version);
      setExpandedVersion(version);
      setExpandedDetail(detail);
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setLoadingVersion(null);
    }
  }

  async function handleRestore(version: number) {
    setRestoringVersion(version);
    setError(null);
    try {
      const restored = await api.restoreConfigVersion(projectId, version);
      queryClient.setQueryData(projectKeys.detail(api.getBaseUrl(), projectId), restored);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: projectKeys.configs(api.getBaseUrl(), projectId) }),
        queryClient.invalidateQueries({ queryKey: [projectKeys.all, api.getBaseUrl(), "list"] }),
      ]);
      onRestored(restored);
      onNotify(
        "success",
        `Versi ${version} dipulihkan sebagai versi ${restored.currentConfigVersion}. Versi lama tetap tersimpan.`,
      );
    } catch (cause) {
      const message = describeApiError(cause).message;
      setError(message);
      onNotify("danger", message);
    } finally {
      setRestoringVersion(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle>Riwayat konfigurasi</CardTitle>
            <CardDescription>
              Setiap perubahan yang disimpan menjadi versi baru. Memulihkan versi lama tidak menghapus
              riwayat.
            </CardDescription>
          </div>
          <Badge variant="neutral">
            <History className="h-3.5 w-3.5" aria-hidden />
            {historyQuery.data ? `${historyQuery.data.total} versi` : "Memuat..."}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {error ? (
          <p role="alert" className="rounded-xl border border-rose-400/25 bg-rose-500/[0.07] px-3.5 py-3 text-sm text-rose-100">
            {error}
          </p>
        ) : null}

        {historyQuery.isPending ? (
          <div className="flex items-center gap-2 text-sm text-studio-300" role="status">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            Memuat riwayat...
          </div>
        ) : historyQuery.error ? (
          <p role="alert" className="text-sm text-rose-200">
            {describeApiError(historyQuery.error).message}
          </p>
        ) : (
          <ol className="space-y-2.5">
            {historyQuery.data?.items.map((item) => {
              const isCurrent = item.isCurrent;
              const expanded = expandedVersion === item.version;
              return (
                <li
                  key={item.version}
                  className="rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3"
                >
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-semibold text-sky-300">
                          Versi {item.version}
                        </span>
                        {isCurrent ? <Badge variant="success">Terkini</Badge> : null}
                        <span className="text-sm font-medium text-studio-100">{item.name}</span>
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-studio-400">
                        {formatDateTime(item.createdAt)} · {item.mode} · {item.resolution} · {item.fps}{" "}
                        fps · {item.videoCodec.toUpperCase()} · skema v{item.schemaVersion}
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={loadingVersion === item.version}
                        onClick={() => void toggleDetail(item.version)}
                        aria-expanded={expanded}
                      >
                        {loadingVersion === item.version ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                        ) : expanded ? (
                          <EyeOff className="h-3.5 w-3.5" aria-hidden />
                        ) : (
                          <Eye className="h-3.5 w-3.5" aria-hidden />
                        )}
                        {expanded ? "Tutup" : "Lihat"}
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busy || restoringVersion !== null || isCurrent || detailQuery.isPending}
                        title={isCurrent ? "Versi ini sedang dipakai." : undefined}
                        onClick={() => void handleRestore(item.version)}
                      >
                        {restoringVersion === item.version ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                        ) : (
                          <RotateCcw className="h-3.5 w-3.5" aria-hidden />
                        )}
                        Pulihkan
                      </Button>
                    </div>
                  </div>

                  {expanded && expandedDetail?.version === item.version ? (
                    <pre className="mt-3 max-h-80 overflow-auto rounded-lg border border-studio-700/70 bg-studio-950/70 p-3 font-mono text-[11px] leading-relaxed text-studio-200">
                      {JSON.stringify(expandedDetail.config, null, 2)}
                    </pre>
                  ) : null}
                </li>
              );
            })}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
