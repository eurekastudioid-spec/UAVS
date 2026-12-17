import { useEffect, useRef, useState } from "react";
import {
  CircleAlert,
  CircleCheck,
  Copy,
  Download,
  FileJson,
  Film,
  FolderOpen,
  History,
  Info,
  Layers,
  ListMusic,
  Loader2,
  RefreshCw,
  Save,
  Settings2,
  Trash2,
  TriangleAlert,
  X,
} from "lucide-react";
import type { ProjectDetail, ProjectStatus } from "@satset/api-client";
import {
  CURRENT_PROJECT_SCHEMA_VERSION,
  ProjectConfigSchema,
  type ProjectConfig,
} from "@satset/project-schema";
import { useQueryClient } from "@tanstack/react-query";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  cn,
} from "@satset/ui";

import { describeApiError } from "../../lib/errors";
import { formatDateTime } from "../../lib/format";
import {
  projectKeys,
  usePresetsQuery,
  useProjectDetailQuery,
  useStudioApi,
} from "../../lib/projects";
import { CheckboxField, Field, NumberInput, OptionalNumberInput, SelectInput, TextArea, TextInput } from "./FormControls";
import { ProjectAssets } from "./ProjectAssets";
import { ProjectHistory } from "./ProjectHistory";
import { ProjectPresets } from "./ProjectPresets";

type TabId = "config" | "history" | "assets";
type SaveState = "idle" | "dirty" | "saving" | "saved" | "error";

interface EditorDraft {
  name: string;
  description: string;
  status: ProjectStatus;
  config: ProjectConfig;
}

const STATUS_LABEL: Record<ProjectStatus, string> = {
  draft: "Draft",
  active: "Aktif",
  archived: "Arsip",
};

const MODE_OPTIONS = [
  { value: "L1", label: "L1 · Single Video Loop", detail: "Satu visual dipakai untuk seluruh audio." },
  { value: "L2", label: "L2 · Random Visual Loop", detail: "Visual berganti acak mengikuti audio." },
  { value: "L3", label: "L3 · Perfect Sync", detail: "Potongan visual sinkron dengan bagian audio." },
  { value: "L4", label: "L4 · Full Playlist Shuffle", detail: "Seluruh playlist diacak sesuai pengaturan." },
] as const;

const FIELD_LABELS: Record<string, string> = {
  name: "Nama proyek",
  "folders.visual": "Folder visual",
  "folders.audio": "Folder audio",
  "folders.output": "Folder output",
  "render.resolution": "Resolusi",
  "render.fps": "FPS",
  "render.videoCodec": "Codec video",
  "render.encoder": "Encoder",
  "render.rateControl": "Kontrol bitrate",
  "render.bitrateKbps": "Bitrate video",
  "render.audioBitrateKbps": "Bitrate audio",
  "playlist.mode": "Mode logika",
  "playlist.targetDurationSeconds": "Target durasi",
  "playlist.randomSeed": "Random seed",
};

function draftFromDetail(detail: ProjectDetail): EditorDraft {
  return {
    name: detail.name,
    description: detail.description ?? "",
    status: detail.status,
    config: detail.config,
  };
}

function normalizeDraft(draft: EditorDraft): EditorDraft {
  const name = draft.name.trim();
  return {
    name,
    description: draft.description.trim(),
    status: draft.status,
    config: {
      ...draft.config,
      name,
      folders: {
        visual: draft.config.folders.visual.trim(),
        audio: draft.config.folders.audio.trim(),
        output: draft.config.folders.output.trim(),
      },
    },
  };
}

interface DraftValidation {
  valid: boolean;
  config: ProjectConfig | null;
  issues: { path: string; message: string }[];
}

function validateDraft(draft: EditorDraft): DraftValidation {
  const normalized = normalizeDraft(draft);
  if (!normalized.name) {
    return { valid: false, config: null, issues: [{ path: "name", message: "Nama proyek wajib diisi." }] };
  }
  const parsed = ProjectConfigSchema.safeParse(normalized.config);
  if (parsed.success) {
    return { valid: true, config: parsed.data, issues: [] };
  }
  const issues = parsed.error.issues.map((issue) => {
    const path = issue.path.join(".");
    const label = FIELD_LABELS[path] ?? path;
    let message: string;
    if (path === "render.bitrateKbps") {
      message = "harus 500 sampai 200.000 kbps.";
    } else if (path === "render.audioBitrateKbps") {
      message = "harus 64 sampai 512 kbps.";
    } else if (path === "playlist.targetDurationSeconds") {
      message = "harus bilangan bulat positif, atau kosongkan.";
    } else if (path === "playlist.randomSeed") {
      message = "harus bilangan bulat, atau kosongkan.";
    } else if (issue.code === "too_small") {
      message = path === "name" ? "Nama proyek wajib diisi." : "nilai terlalu kecil.";
    } else if (issue.code === "too_big") {
      message = "nilai terlalu besar.";
    } else if (issue.code === "invalid_type") {
      const expected = (issue as { expected?: unknown }).expected;
      message = expected === "int" ? "harus berupa bilangan bulat." : "harus berupa angka yang valid.";
    } else if (issue.code === "invalid_value") {
      message = "pilihan tidak valid.";
    } else {
      message = issue.message;
    }
    return { path, message: `${label}: ${message}` };
  });
  return { valid: false, config: null, issues };
}

function errorForPath(validation: DraftValidation, prefix: string): string | null {
  const found = validation.issues.find((issue) => issue.path === prefix || issue.path.startsWith(`${prefix}.`));
  return found ? found.message : null;
}

function safeFileName(name: string): string {
  const cleaned = name
    .trim()
    .replace(/[\\/:*?"<>|]+/g, "-")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  return cleaned || "proyek";
}

export function ProjectEditor({
  projectId,
  onSelectProject,
  onDeleted,
  onNotify,
}: {
  projectId: string;
  onSelectProject: (projectId: string) => void;
  onDeleted: () => void;
  onNotify: (tone: "success" | "danger", text: string) => void;
}) {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  const queryClient = useQueryClient();
  const detailQuery = useProjectDetailQuery(projectId);
  const presetsQuery = usePresetsQuery();
  const server = detailQuery.data;

  const [draft, setDraft] = useState<EditorDraft | null>(null);
  const [tab, setTab] = useState<TabId>("config");
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState<"duplicate" | "export" | "delete" | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [presetName, setPresetName] = useState("");

  const initialisedRef = useRef(false);
  const savingRef = useRef(false);
  const mountedRef = useRef(true);
  const draftRef = useRef<EditorDraft | null>(null);
  draftRef.current = draft;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // Load the server copy into the form once per project (the editor is keyed by project id).
  useEffect(() => {
    if (server && !initialisedRef.current) {
      initialisedRef.current = true;
      setDraft(draftFromDetail(server));
    }
  }, [server]);

  const normalized = draft ? normalizeDraft(draft) : null;
  const validation = draft ? validateDraft(draft) : { valid: false, config: null, issues: [] };

  const metaDirty = Boolean(
    server &&
      normalized &&
      (normalized.name !== server.name ||
        normalized.description !== (server.description ?? "") ||
        normalized.status !== server.status),
  );
  const configDirty = Boolean(
    server && normalized && JSON.stringify(normalized.config) !== JSON.stringify(server.config),
  );
  const dirty = metaDirty || configDirty;

  async function saveNow() {
    if (!draft || !server || !validation.valid || !validation.config || savingRef.current) {
      return;
    }
    const current = normalizeDraft({ ...draft, config: validation.config });
    const requestKey = JSON.stringify(current);
    savingRef.current = true;
    setSaveState("saving");
    setSaveError(null);
    try {
      let latest = server;
      const needsMeta =
        current.name !== latest.name ||
        current.description !== (latest.description ?? "") ||
        current.status !== latest.status;
      if (needsMeta) {
        latest = await api.updateProject(projectId, {
          name: current.name,
          description: current.description || null,
          status: current.status,
        });
        queryClient.setQueryData(projectKeys.detail(baseUrl, projectId), latest);
      }
      if (JSON.stringify(current.config) !== JSON.stringify(latest.config)) {
        latest = await api.saveProjectConfig(projectId, current.config);
        queryClient.setQueryData(projectKeys.detail(baseUrl, projectId), latest);
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: projectKeys.configs(baseUrl, projectId) }),
        queryClient.invalidateQueries({ queryKey: [projectKeys.all, baseUrl, "list"] }),
      ]);
      if (mountedRef.current) {
        // Adopt normalized server values only when the user has not typed more meanwhile.
        if (draftRef.current && JSON.stringify(normalizeDraft(draftRef.current)) === requestKey) {
          setDraft(draftFromDetail(latest));
        }
        setSaveState("saved");
      }
    } catch (cause) {
      if (mountedRef.current) {
        setSaveState("error");
        setSaveError(describeApiError(cause).message);
      }
    } finally {
      savingRef.current = false;
    }
  }

  // Debounced auto-save for valid changes.
  useEffect(() => {
    if (!draft || !server || !dirty || !validation.valid) {
      return;
    }
    if (saveState === "saving" || savingRef.current) {
      return;
    }
    const timer = setTimeout(() => {
      void saveNow();
    }, 900);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft, server, dirty, validation.valid, saveState]);

  if (detailQuery.isPending) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-studio-700/80 bg-studio-850/85 p-6 text-sm text-studio-300" role="status">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
        Memuat proyek...
      </div>
    );
  }

  if (detailQuery.error && !server) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Proyek tidak dapat dimuat</CardTitle>
          <CardDescription>{describeApiError(detailQuery.error).message}</CardDescription>
        </CardHeader>
        <CardFooter>
          <Button variant="secondary" onClick={() => void detailQuery.refetch()}>
            <RefreshCw className="h-4 w-4" aria-hidden />
            Coba lagi
          </Button>
        </CardFooter>
      </Card>
    );
  }

  if (!server || !draft || !normalized) {
    return null;
  }

  function patchDraft(updater: (previous: EditorDraft) => EditorDraft) {
    setDraft((previous) => (previous ? updater(previous) : previous));
    setSaveState((previous) => (previous === "error" ? "idle" : previous));
  }

  function updateRender<K extends keyof ProjectConfig["render"]>(
    key: K,
    value: ProjectConfig["render"][K],
  ) {
    patchDraft((previous) => ({
      ...previous,
      config: { ...previous.config, render: { ...previous.config.render, [key]: value } },
    }));
  }

  function updatePlaylist<K extends keyof ProjectConfig["playlist"]>(
    key: K,
    value: ProjectConfig["playlist"][K],
  ) {
    patchDraft((previous) => ({
      ...previous,
      config: { ...previous.config, playlist: { ...previous.config.playlist, [key]: value } },
    }));
  }

  function updateFolder(key: keyof ProjectConfig["folders"], value: string) {
    patchDraft((previous) => ({
      ...previous,
      config: { ...previous.config, folders: { ...previous.config.folders, [key]: value } },
    }));
  }

  function applyPreset(render: ProjectConfig["render"], playlist: ProjectConfig["playlist"]) {
    patchDraft((previous) => ({
      ...previous,
      config: { ...previous.config, render, playlist },
    }));
    onNotify("success", "Preset diterapkan ke formulir. Perubahan disimpan otomatis.");
  }

  async function handleDuplicate() {
    setActionBusy("duplicate");
    try {
      const copy = await api.duplicateProject(projectId);
      await queryClient.invalidateQueries({ queryKey: [projectKeys.all, baseUrl, "list"] });
      onNotify("success", `Proyek diduplikasi menjadi "${copy.name}".`);
      onSelectProject(copy.id);
    } catch (cause) {
      onNotify("danger", describeApiError(cause).message);
    } finally {
      setActionBusy(null);
    }
  }

  async function handleExport() {
    setActionBusy("export");
    try {
      const document = await api.exportProject(projectId);
      const json = JSON.stringify(document, null, 2);
      const blob = new Blob([json], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = window.document.createElement("a");
      const fileName = `${safeFileName(document.project.name)}.satset-project.json`;
      anchor.href = url;
      anchor.download = fileName;
      window.document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      onNotify("success", `Proyek diekspor ke file ${fileName}.`);
    } catch (cause) {
      onNotify("danger", describeApiError(cause).message);
    } finally {
      setActionBusy(null);
    }
  }

  async function handleDelete() {
    setActionBusy("delete");
    try {
      await api.deleteProject(projectId);
      setConfirmDelete(false);
      queryClient.removeQueries({ queryKey: projectKeys.detail(baseUrl, projectId) });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [projectKeys.all, baseUrl, "list"] }),
        queryClient.invalidateQueries({ queryKey: projectKeys.presetList(baseUrl) }),
      ]);
      onNotify("success", `Proyek "${server?.name ?? draft?.name ?? ""}" dihapus.`);
      onDeleted();
    } catch (cause) {
      onNotify("danger", describeApiError(cause).message);
    } finally {
      setActionBusy(null);
    }
  }

  function handleRestored(restored: ProjectDetail) {
    setDraft(draftFromDetail(restored));
    setSaveState("saved");
    setSaveError(null);
    savingRef.current = false;
  }

  const isSaving = saveState === "saving";
  const isValid = validation.valid;

  const saveBadge = isSaving
    ? { label: "Menyimpan...", variant: "info" as const }
    : saveState === "error"
      ? { label: "Gagal menyimpan", variant: "danger" as const }
      : dirty
        ? { label: "Belum tersimpan", variant: isValid ? "warning" as const : "danger" as const }
        : { label: "Tersimpan", variant: "success" as const };

  const savedLabel = isSaving
    ? "Menyimpan perubahan..."
    : saveState === "error"
      ? null
      : dirty
        ? isValid
          ? "Perubahan menunggu auto-save..."
          : "Perbaiki isian yang tidak valid. Perubahan belum disimpan."
        : `Tersimpan otomatis · versi konfigurasi ${server.currentConfigVersion}`;

  return (
    <div className="min-w-0 space-y-5">
      <Card>
        <CardHeader className="gap-4">
          <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="info">Proyek</Badge>
                <Badge variant={saveBadge.variant} aria-live="polite">
                  {saveBadge.label}
                </Badge>
                <span className="text-xs text-studio-400">
                  Versi konfigurasi {server.currentConfigVersion} · skema v{server.schemaVersion}
                </span>
              </div>
              <h2 className="mt-3 break-words text-xl font-semibold tracking-tight text-white sm:text-2xl">
                {server.name}
              </h2>
              <p className="mt-1 text-xs text-studio-400">
                Dibuat {formatDateTime(server.createdAt)} · Diperbarui {formatDateTime(server.updatedAt)}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={actionBusy !== null || isSaving}
                onClick={() => void handleDuplicate()}
              >
                {actionBusy === "duplicate" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                ) : (
                  <Copy className="h-3.5 w-3.5" aria-hidden />
                )}
                Duplikat
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={actionBusy !== null || isSaving}
                onClick={() => void handleExport()}
              >
                {actionBusy === "export" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                ) : (
                  <Download className="h-3.5 w-3.5" aria-hidden />
                )}
                Ekspor
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="text-studio-300 hover:text-rose-300"
                disabled={actionBusy !== null}
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden />
                Hapus
              </Button>
            </div>
          </div>

          {confirmDelete ? (
            <div
              role="alertdialog"
              aria-label="Konfirmasi hapus proyek"
              className="flex flex-col gap-3 rounded-xl border border-rose-400/30 bg-rose-500/[0.08] p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-2.5">
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden />
                <p className="text-sm leading-relaxed text-rose-50">
                  Hapus proyek beserta seluruh riwayat konfigurasi, data aset, dan thumbnail? File
                  media asli di folder tidak dihapus.
                </p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <Button
                  variant="danger"
                  size="sm"
                  disabled={actionBusy === "delete"}
                  onClick={() => void handleDelete()}
                >
                  {actionBusy === "delete" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                  ) : (
                    <Trash2 className="h-3.5 w-3.5" aria-hidden />
                  )}
                  Ya, hapus proyek
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={actionBusy === "delete"}
                  onClick={() => setConfirmDelete(false)}
                >
                  <X className="h-3.5 w-3.5" aria-hidden />
                  Batal
                </Button>
              </div>
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-studio-700/60 pt-4">
            <Button
              size="sm"
              disabled={!dirty || !isValid || isSaving}
              onClick={() => void saveNow()}
            >
              {isSaving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
              ) : (
                <Save className="h-3.5 w-3.5" aria-hidden />
              )}
              Simpan sekarang
            </Button>
            <span
              role="status"
              aria-live="polite"
              className={cn(
                "flex min-w-0 items-center gap-1.5 text-xs leading-relaxed",
                saveState === "error"
                  ? "text-rose-300"
                  : dirty
                    ? isValid
                      ? "text-amber-300"
                      : "text-rose-300"
                    : "text-emerald-300",
              )}
            >
              {saveState === "error" ? (
                <>
                  <CircleAlert className="h-3.5 w-3.5 shrink-0" aria-hidden />
                  Gagal menyimpan: {saveError ?? "kesalahan tidak diketahui."}
                </>
              ) : (
                <>
                  {!dirty && !isSaving ? (
                    <CircleCheck className="h-3.5 w-3.5 shrink-0" aria-hidden />
                  ) : isSaving ? (
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden />
                  ) : (
                    <Info className="h-3.5 w-3.5 shrink-0" aria-hidden />
                  )}
                  {savedLabel}
                </>
              )}
            </span>
            {saveState === "error" ? (
              <Button variant="secondary" size="sm" onClick={() => void saveNow()}>
                Coba simpan lagi
              </Button>
            ) : null}
          </div>

          <div role="tablist" aria-label="Bagian proyek" className="flex flex-wrap gap-1.5 border-t border-studio-700/60 pt-4">
            {(
              [
                ["config", "Konfigurasi", Settings2],
                ["history", "Riwayat", History],
                ["assets", "Aset", Film],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                role="tab"
                id={`project-tab-${id}`}
                aria-selected={tab === id}
                aria-controls={`project-panel-${id}`}
                onClick={() => setTab(id)}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-sky-400/70",
                  tab === id
                    ? "bg-sky-400/15 text-sky-200 ring-1 ring-inset ring-sky-400/30"
                    : "text-studio-300 hover:bg-studio-800/70 hover:text-white",
                )}
              >
                <Icon className="h-4 w-4" aria-hidden />
                {label}
                {id === "assets" ? (
                  <span className="rounded-full bg-studio-800 px-1.5 py-0.5 text-[10px] font-semibold text-studio-300">
                    {server.counts.visualAssetCount + server.counts.audioAssetCount}
                  </span>
                ) : null}
              </button>
            ))}
          </div>
        </CardHeader>
      </Card>

      {tab === "config" ? (
        <div
          id="project-panel-config"
          role="tabpanel"
          aria-labelledby="project-tab-config"
          className="grid gap-5 2xl:grid-cols-[1.25fr_0.75fr]"
        >
          <div className="min-w-0 space-y-5">
            <Card>
              <CardHeader>
                <CardTitle>Identitas proyek</CardTitle>
                <CardDescription>Nama, deskripsi, dan status proyek.</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-4 sm:grid-cols-2">
                <Field
                  label="Nama proyek"
                  htmlFor="project-name"
                  error={draft.name.trim() ? errorForPath(validation, "name") : null}
                  hint="Maksimal 200 karakter."
                  className="sm:col-span-2"
                >
                  <TextInput
                    id="project-name"
                    name="name"
                    value={draft.name}
                    maxLength={200}
                    aria-invalid={!draft.name.trim()}
                    onChange={(event) =>
                      patchDraft((previous) => ({
                        ...previous,
                        name: event.target.value,
                        config: { ...previous.config, name: event.target.value },
                      }))
                    }
                  />
                </Field>
                <Field
                  label="Status"
                  htmlFor="project-status"
                  hint="Status hanya penanda organisasi pekerjaan. Belum memengaruhi render."
                >
                  <SelectInput
                    id="project-status"
                    name="status"
                    value={draft.status}
                    onChange={(event) =>
                      patchDraft((previous) => ({
                        ...previous,
                        status: event.target.value as ProjectStatus,
                      }))
                    }
                  >
                    {(Object.keys(STATUS_LABEL) as ProjectStatus[]).map((status) => (
                      <option key={status} value={status}>
                        {STATUS_LABEL[status]}
                      </option>
                    ))}
                  </SelectInput>
                </Field>
                <div className="flex items-end pb-1">
                  <p className="text-xs leading-relaxed text-studio-400">
                    Kontrak konfigurasi: <code className="text-sky-300">schemaVersion {CURRENT_PROJECT_SCHEMA_VERSION}</code>
                    . Setiap simpan membuat versi baru di Riwayat.
                  </p>
                </div>
                <Field label="Deskripsi" htmlFor="project-description" hint="Opsional, maksimal 4000 karakter." className="sm:col-span-2">
                  <TextArea
                    id="project-description"
                    name="description"
                    value={draft.description}
                    maxLength={4000}
                    placeholder="Catatan singkat tentang proyek ini"
                    onChange={(event) =>
                      patchDraft((previous) => ({ ...previous, description: event.target.value }))
                    }
                  />
                </Field>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Folder bahan dan output</CardTitle>
                <CardDescription>
                  Path folder di komputer yang menjalankan backend. Folder visual dan audio dipakai
                  oleh Pemindai Aset; folder output disiapkan untuk Render Queue (FASE 4).
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-4 lg:grid-cols-3">
                <Field
                  label="Folder visual"
                  htmlFor="folder-visual"
                  hint="Contoh: D:\Bahan\Visual atau /home/user/bahan/visual"
                  error={errorForPath(validation, "folders.visual")}
                >
                  <TextInput
                    id="folder-visual"
                    name="folderVisual"
                    value={draft.config.folders.visual}
                    spellCheck={false}
                    autoComplete="off"
                    placeholder="Belum diisi"
                    className="font-mono text-xs"
                    onChange={(event) => updateFolder("visual", event.target.value)}
                  />
                </Field>
                <Field
                  label="Folder audio"
                  htmlFor="folder-audio"
                  hint="Contoh: D:\Bahan\Audio"
                  error={errorForPath(validation, "folders.audio")}
                >
                  <TextInput
                    id="folder-audio"
                    name="folderAudio"
                    value={draft.config.folders.audio}
                    spellCheck={false}
                    autoComplete="off"
                    placeholder="Belum diisi"
                    className="font-mono text-xs"
                    onChange={(event) => updateFolder("audio", event.target.value)}
                  />
                </Field>
                <Field
                  label="Folder output"
                  htmlFor="folder-output"
                  hint="Tujuan hasil render. Belum dipakai di PHASE 1."
                  error={errorForPath(validation, "folders.output")}
                >
                  <TextInput
                    id="folder-output"
                    name="folderOutput"
                    value={draft.config.folders.output}
                    spellCheck={false}
                    autoComplete="off"
                    placeholder="Belum diisi"
                    className="font-mono text-xs"
                    onChange={(event) => updateFolder("output", event.target.value)}
                  />
                </Field>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-start gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-sky-400/25 bg-sky-400/10 text-sky-300">
                    <Film className="h-4 w-4" aria-hidden />
                  </span>
                  <div>
                    <CardTitle>Render video</CardTitle>
                    <CardDescription>
                      Pengaturan encoder dan bitrate yang akan dipakai Render Engine (FASE 4). Di
                      PHASE 1 nilai ini disimpan dan divalidasi, belum dirender.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="grid gap-4 sm:grid-cols-2">
                <Field label="Resolusi" htmlFor="render-resolution" error={errorForPath(validation, "render.resolution")}>
                  <SelectInput
                    id="render-resolution"
                    value={draft.config.render.resolution}
                    onChange={(event) =>
                      updateRender("resolution", event.target.value as ProjectConfig["render"]["resolution"])
                    }
                  >
                    <option value="720p">720p (HD)</option>
                    <option value="1080p">1080p (Full HD)</option>
                    <option value="1440p">1440p (QHD)</option>
                    <option value="2160p">2160p (4K UHD)</option>
                  </SelectInput>
                </Field>
                <Field label="Frame rate" htmlFor="render-fps" error={errorForPath(validation, "render.fps")}>
                  <SelectInput
                    id="render-fps"
                    value={String(draft.config.render.fps)}
                    onChange={(event) =>
                      updateRender("fps", Number(event.target.value) as ProjectConfig["render"]["fps"])
                    }
                  >
                    {[24, 25, 30, 50, 60].map((fps) => (
                      <option key={fps} value={fps}>
                        {fps} fps
                      </option>
                    ))}
                  </SelectInput>
                </Field>
                <Field label="Codec video" htmlFor="render-video-codec" error={errorForPath(validation, "render.videoCodec")}>
                  <SelectInput
                    id="render-video-codec"
                    value={draft.config.render.videoCodec}
                    onChange={(event) =>
                      updateRender("videoCodec", event.target.value as ProjectConfig["render"]["videoCodec"])
                    }
                  >
                    <option value="h264">H.264 (AVC)</option>
                    <option value="h265">H.265 (HEVC)</option>
                  </SelectInput>
                </Field>
                <Field
                  label="Encoder"
                  htmlFor="render-encoder"
                  hint="Auto mendeteksi GPU saat render nanti dan jatuh ke CPU bila gagal."
                  error={errorForPath(validation, "render.encoder")}
                >
                  <SelectInput
                    id="render-encoder"
                    value={draft.config.render.encoder}
                    onChange={(event) =>
                      updateRender("encoder", event.target.value as ProjectConfig["render"]["encoder"])
                    }
                  >
                    <option value="auto">Otomatis (deteksi GPU)</option>
                    <option value="cpu">CPU</option>
                    <option value="nvenc">NVIDIA NVENC</option>
                    <option value="qsv">Intel Quick Sync</option>
                    <option value="amf">AMD AMF</option>
                  </SelectInput>
                </Field>
                <Field label="Kontrol bitrate" htmlFor="render-rate-control" error={errorForPath(validation, "render.rateControl")}>
                  <SelectInput
                    id="render-rate-control"
                    value={draft.config.render.rateControl}
                    onChange={(event) =>
                      updateRender("rateControl", event.target.value as ProjectConfig["render"]["rateControl"])
                    }
                  >
                    <option value="vbr">VBR (kualitas variabel)</option>
                    <option value="cbr">CBR (bitrate tetap)</option>
                  </SelectInput>
                </Field>
                <Field label="Codec audio" htmlFor="render-audio-codec" hint="AAC dipakai untuk semua proyek.">
                  <SelectInput id="render-audio-codec" value="aac" disabled>
                    <option value="aac">AAC</option>
                  </SelectInput>
                </Field>
                <Field
                  label="Bitrate video (kbps)"
                  htmlFor="render-bitrate"
                  hint="500 sampai 200.000 kbps."
                  error={errorForPath(validation, "render.bitrateKbps")}
                >
                  <NumberInput
                    id="render-bitrate"
                    min={500}
                    max={200000}
                    step={100}
                    value={draft.config.render.bitrateKbps}
                    onChange={(value) => updateRender("bitrateKbps", value)}
                  />
                </Field>
                <Field
                  label="Bitrate audio (kbps)"
                  htmlFor="render-audio-bitrate"
                  hint="64 sampai 512 kbps."
                  error={errorForPath(validation, "render.audioBitrateKbps")}
                >
                  <NumberInput
                    id="render-audio-bitrate"
                    min={64}
                    max={512}
                    step={32}
                    value={draft.config.render.audioBitrateKbps}
                    onChange={(value) => updateRender("audioBitrateKbps", value)}
                  />
                </Field>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-start gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-orange-400/25 bg-orange-400/10 text-orange-300">
                    <ListMusic className="h-4 w-4" aria-hidden />
                  </span>
                  <div>
                    <CardTitle>Playlist dan mode logika</CardTitle>
                    <CardDescription>
                      Pilihan mode L1–L4 dan aturan urutan. Penyusun playlist dan Timeline Planner
                      dibangun pada FASE 3.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <Field label="Mode logika" htmlFor="playlist-mode" error={errorForPath(validation, "playlist.mode")}>
                  <SelectInput
                    id="playlist-mode"
                    value={draft.config.playlist.mode}
                    onChange={(event) =>
                      updatePlaylist("mode", event.target.value as ProjectConfig["playlist"]["mode"])
                    }
                  >
                    {MODE_OPTIONS.map((mode) => (
                      <option key={mode.value} value={mode.value}>
                        {mode.label}
                      </option>
                    ))}
                  </SelectInput>
                </Field>
                <p className="flex items-start gap-2 rounded-xl border border-studio-700/70 bg-studio-900/50 px-3.5 py-2.5 text-xs leading-relaxed text-studio-300">
                  <Layers className="mt-0.5 h-3.5 w-3.5 shrink-0 text-orange-300" aria-hidden />
                  {MODE_OPTIONS.find((mode) => mode.value === draft.config.playlist.mode)?.detail}
                </p>

                <div className="grid gap-2.5 sm:grid-cols-2">
                  <CheckboxField
                    id="playlist-shuffle"
                    label="Acak urutan"
                    description="Playlist atau visual diacak dengan seed tertentu."
                    checked={draft.config.playlist.shuffle}
                    onChange={(checked) => updatePlaylist("shuffle", checked)}
                  />
                  <CheckboxField
                    id="playlist-pin-top-three"
                    label="Pin Top 3"
                    description="Tiga lagu teratas dipertahankan di urutan awal."
                    checked={draft.config.playlist.pinTopThree}
                    onChange={(checked) => updatePlaylist("pinTopThree", checked)}
                  />
                  <CheckboxField
                    id="playlist-allow-duplicates"
                    label="Izinkan duplikat"
                    description="Lagu yang sama boleh muncul lebih dari sekali."
                    checked={draft.config.playlist.allowDuplicates}
                    onChange={(checked) => updatePlaylist("allowDuplicates", checked)}
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <Field
                    label="Target durasi (detik)"
                    htmlFor="playlist-target-duration"
                    hint="Kosongkan bila tidak ada batas durasi. Harus bilangan bulat positif."
                    error={errorForPath(validation, "playlist.targetDurationSeconds")}
                  >
                    <OptionalNumberInput
                      id="playlist-target-duration"
                      min={1}
                      step={1}
                      value={draft.config.playlist.targetDurationSeconds}
                      placeholder="Tanpa batas"
                      onChange={(value) => updatePlaylist("targetDurationSeconds", value)}
                    />
                  </Field>
                  <Field
                    label="Random seed"
                    htmlFor="playlist-random-seed"
                    hint="Opsional. Seed yang sama menghasilkan urutan acak yang sama."
                    error={errorForPath(validation, "playlist.randomSeed")}
                  >
                    <OptionalNumberInput
                      id="playlist-random-seed"
                      step={1}
                      value={draft.config.playlist.randomSeed}
                      placeholder="Acak bebas"
                      onChange={(value) => updatePlaylist("randomSeed", value)}
                    />
                  </Field>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="min-w-0 space-y-5">
            <ProjectPresets
              payload={{ render: draft.config.render, playlist: draft.config.playlist }}
              presetName={presetName}
              onPresetNameChange={setPresetName}
              onApply={(preset) => applyPreset(preset.config.render, preset.config.playlist)}
              disabled={isSaving}
            />
            <div className="flex items-start gap-2.5 rounded-2xl border border-studio-700/70 bg-studio-900/45 p-4">
              <FileJson className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" aria-hidden />
              <p className="text-xs leading-relaxed text-studio-300">
                Konfigurasi disimpan sebagai JSON berversi di server. Gunakan tombol{" "}
                <span className="font-semibold text-studio-100">Ekspor</span> untuk mengunduh file
                proyek, lalu{" "}
                <span className="font-semibold text-studio-100">Impor proyek</span> di daftar proyek
                untuk memuatnya kembali di workspace ini atau workspace lain.
              </p>
            </div>
            {presetsQuery.data ? (
              <p className="text-xs leading-relaxed text-studio-400">
                {presetsQuery.data.total} preset tersedia. Preset bawaan dibuat sekali untuk
                workspace lokal.
              </p>
            ) : null}
          </div>
        </div>
      ) : null}

      {tab === "history" ? (
        <div id="project-panel-history" role="tabpanel" aria-labelledby="project-tab-history">
          <ProjectHistory
            projectId={projectId}
            onRestored={handleRestored}
            onNotify={onNotify}
            busy={isSaving}
          />
        </div>
      ) : null}

      {tab === "assets" ? (
        <div id="project-panel-assets" role="tabpanel" aria-labelledby="project-tab-assets">
          <ProjectAssets
            projectId={projectId}
            folders={server.config.folders}
            onGoToConfig={() => setTab("config")}
          />
        </div>
      ) : null}

      <div className="flex items-start gap-2.5 rounded-2xl border border-studio-700/70 bg-studio-900/45 p-4">
        <FolderOpen className="mt-0.5 h-4 w-4 shrink-0 text-sky-300" aria-hidden />
        <p className="text-xs leading-relaxed text-studio-300">
          Semua data di halaman ini berasal dari backend <code className="text-sky-300">/api/v1</code>.
          Proyek tersimpan di database workspace lokal. Autentikasi dan isolasi akun penuh baru
          dibangun pada FASE 9; header <code className="text-sky-300">X-Organization-Id</code> sudah
          memisahkan data antarorganisasi di API.
        </p>
      </div>
    </div>
  );
}
