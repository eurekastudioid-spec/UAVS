import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import {
  CircleAlert,
  CircleCheck,
  FolderKanban,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import type { ProjectDetail, ProjectStatus } from "@satset/api-client";
import { createDefaultProjectConfig } from "@satset/project-schema";
import { useQueryClient } from "@tanstack/react-query";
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

import { Field, SelectInput, TextArea, TextInput, inputClass } from "../components/projects/FormControls";
import { ProjectEditor } from "../components/projects/ProjectEditor";
import { describeApiError } from "../lib/errors";
import { formatDateTime } from "../lib/format";
import {
  projectKeys,
  useDebouncedValue,
  usePresetsQuery,
  useProjectListQuery,
  useStudioApi,
} from "../lib/projects";

type Notice = { tone: "success" | "danger"; text: string };

const STATUS_LABEL: Record<ProjectStatus, string> = {
  draft: "Draft",
  active: "Aktif",
  archived: "Arsip",
};

const STATUS_BADGE: Record<ProjectStatus, "neutral" | "success" | "warning"> = {
  draft: "neutral",
  active: "success",
  archived: "warning",
};

const MAX_IMPORT_BYTES = 1_000_000;

export function ProjectsPage() {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search, 250);
  const [statusFilter, setStatusFilter] = useState<ProjectStatus | "all">("all");
  const listQuery = useProjectListQuery(debouncedSearch, statusFilter);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [importing, setImporting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const projects = listQuery.data?.items ?? [];

  useEffect(() => {
    if (selectedId === null && projects.length > 0) {
      setSelectedId(projects[0]?.id ?? null);
    }
  }, [projects, selectedId]);

  useEffect(() => {
    if (!notice || notice.tone !== "success") {
      return;
    }
    const timer = setTimeout(() => setNotice(null), 7000);
    return () => clearTimeout(timer);
  }, [notice]);

  function notify(tone: "success" | "danger", text: string) {
    setNotice({ tone, text });
  }

  function handleCreated(project: ProjectDetail) {
    setSearch("");
    setStatusFilter("all");
    setSelectedId(project.id);
    notify("success", `Proyek "${project.name}" dibuat dengan konfigurasi versi 1.`);
  }

  function handleDeleted() {
    const remaining = projects.filter((project) => project.id !== selectedId);
    setSelectedId(remaining[0]?.id ?? null);
  }

  async function handleImportFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    if (file.size > MAX_IMPORT_BYTES) {
      notify("danger", "Ukuran file impor melebihi 1 MB. Pilih file ekspor proyek yang benar.");
      return;
    }
    setImporting(true);
    try {
      const text = await file.text();
      let parsed: unknown;
      try {
        parsed = JSON.parse(text);
      } catch {
        notify("danger", "File bukan JSON yang valid.");
        return;
      }
      const project = await api.importProject(parsed);
      await queryClient.invalidateQueries({ queryKey: [projectKeys.all, baseUrl, "list"] });
      setSearch("");
      setStatusFilter("all");
      setSelectedId(project.id);
      notify(
        "success",
        `Proyek "${project.name}" diimpor dari ${file.name}. Riwayat konfigurasi mulai dari versi 1.`,
      );
    } catch (cause) {
      notify("danger", `Impor gagal: ${describeApiError(cause).message}`);
    } finally {
      setImporting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <p className="text-[10px] font-semibold uppercase tracking-[0.22em] text-studio-400">
            Project Manager · FASE 1
          </p>
          <h2 className="mt-1 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Proyek dan konfigurasi
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300">
            Buat proyek, atur folder bahan, render, dan playlist. Perubahan yang valid disimpan
            otomatis sebagai versi baru. Folder bahan dapat dipindai untuk validasi file, metadata,
            durasi, dan thumbnail.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2.5">
          <input
            ref={fileInputRef}
            id="project-import-input"
            type="file"
            accept=".json,application/json"
            className="sr-only"
            aria-label="Pilih file proyek untuk diimpor"
            onChange={(event) => void handleImportFile(event)}
          />
          <Button
            variant="secondary"
            disabled={importing}
            onClick={() => fileInputRef.current?.click()}
          >
            {importing ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            ) : (
              <Upload className="h-4 w-4" aria-hidden />
            )}
            {importing ? "Mengimpor..." : "Impor proyek"}
          </Button>
          <Button onClick={() => setDialogOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden />
            Proyek baru
          </Button>
        </div>
      </div>

      {notice ? (
        <div
          role={notice.tone === "danger" ? "alert" : "status"}
          aria-live="polite"
          className={cn(
            "flex items-start gap-2.5 rounded-2xl border px-4 py-3 text-sm leading-relaxed",
            notice.tone === "danger"
              ? "border-rose-400/30 bg-rose-500/[0.08] text-rose-100"
              : "border-emerald-400/30 bg-emerald-500/[0.08] text-emerald-100",
          )}
        >
          {notice.tone === "danger" ? (
            <CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden />
          ) : (
            <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden />
          )}
          <p className="min-w-0 flex-1 break-words">{notice.text}</p>
          <button
            type="button"
            aria-label="Tutup pemberitahuan"
            className="cursor-pointer rounded p-0.5 text-studio-400 transition-colors hover:text-white"
            onClick={() => setNotice(null)}
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-[330px_minmax(0,1fr)]">
        <Card className="h-fit xl:sticky xl:top-20">
          <CardHeader>
            <div className="flex items-start justify-between gap-3">
              <div>
                <CardTitle>Daftar proyek</CardTitle>
                <CardDescription>
                  {listQuery.data ? `${listQuery.data.total} proyek di workspace ini.` : "Memuat daftar proyek..."}
                </CardDescription>
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8"
                aria-label="Muat ulang daftar proyek"
                title="Muat ulang daftar proyek"
                disabled={listQuery.isFetching}
                onClick={() => void listQuery.refetch()}
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", listQuery.isFetching && "animate-spin")}
                  aria-hidden
                />
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-studio-400"
                aria-hidden
              />
              <input
                type="search"
                aria-label="Cari nama proyek"
                placeholder="Cari nama proyek..."
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                className={cn(inputClass, "pl-9")}
              />
            </div>
            <SelectInput
              aria-label="Saring status proyek"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value as ProjectStatus | "all")}
            >
              <option value="all">Semua status</option>
              <option value="draft">Draft</option>
              <option value="active">Aktif</option>
              <option value="archived">Arsip</option>
            </SelectInput>

            {listQuery.isPending ? (
              <div className="space-y-2" role="status" aria-label="Memuat daftar proyek">
                {[0, 1, 2].map((item) => (
                  <div key={item} className="h-[74px] animate-pulse rounded-xl bg-studio-800/70" />
                ))}
              </div>
            ) : listQuery.error ? (
              <div
                role="alert"
                className="rounded-xl border border-rose-400/25 bg-rose-500/[0.07] p-3.5 text-xs leading-relaxed text-rose-100"
              >
                <p className="font-medium">{describeApiError(listQuery.error).title}</p>
                <p className="mt-1">{describeApiError(listQuery.error).message}</p>
                <Button
                  variant="secondary"
                  size="sm"
                  className="mt-3"
                  onClick={() => void listQuery.refetch()}
                >
                  Coba lagi
                </Button>
              </div>
            ) : projects.length === 0 ? (
              <div className="rounded-xl border border-dashed border-studio-600 bg-studio-950/40 px-4 py-6 text-center">
                <FolderKanban className="mx-auto h-7 w-7 text-studio-500" aria-hidden />
                <p className="mt-2.5 text-sm font-medium text-studio-100">
                  {search.trim() || statusFilter !== "all"
                    ? "Tidak ada proyek yang cocok."
                    : "Belum ada proyek."}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-studio-400">
                  {search.trim() || statusFilter !== "all"
                    ? "Ubah kata pencarian atau saringan status."
                    : "Tekan “Proyek baru” untuk membuat proyek pertama, atau impor file proyek."}
                </p>
              </div>
            ) : (
              <ul className="space-y-1.5" aria-label="Daftar proyek">
                {projects.map((project) => {
                  const isActive = project.id === selectedId;
                  const assetTotal = project.counts.visualAssetCount + project.counts.audioAssetCount;
                  return (
                    <li key={project.id}>
                      <button
                        type="button"
                        aria-current={isActive ? "true" : undefined}
                        onClick={() => setSelectedId(project.id)}
                        className={cn(
                          "w-full cursor-pointer rounded-xl border px-3.5 py-3 text-left transition-colors outline-none focus-visible:ring-2 focus-visible:ring-sky-400/70",
                          isActive
                            ? "border-sky-400/45 bg-gradient-to-r from-sky-500/20 via-sky-500/8 to-transparent"
                            : "border-studio-700/60 bg-studio-900/45 hover:border-sky-400/35 hover:bg-studio-800/60",
                        )}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="min-w-0 flex-1 break-words text-sm font-semibold text-white">
                            {project.name}
                          </span>
                          <Badge variant={STATUS_BADGE[project.status]}>{STATUS_LABEL[project.status]}</Badge>
                        </div>
                        <p className="mt-1.5 text-[11px] leading-relaxed text-studio-400">
                          {assetTotal} aset · {project.counts.invalidAssetCount > 0 ? (
                            <span className="text-amber-300">{project.counts.invalidAssetCount} tidak valid · </span>
                          ) : null}
                          versi {project.currentConfigVersion}
                        </p>
                        <p className="mt-0.5 text-[11px] text-studio-500">
                          Diperbarui {formatDateTime(project.updatedAt)}
                        </p>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>

        <div className="min-w-0">
          {selectedId ? (
            <ProjectEditor
              key={selectedId}
              projectId={selectedId}
              onSelectProject={setSelectedId}
              onDeleted={handleDeleted}
              onNotify={notify}
            />
          ) : (
            <Card>
              <CardContent className="flex flex-col items-center px-6 py-14 text-center">
                <span className="flex h-14 w-14 items-center justify-center rounded-2xl border border-sky-400/25 bg-gradient-to-br from-sky-400/20 to-blue-600/10 text-sky-300">
                  <FolderKanban className="h-6 w-6" aria-hidden />
                </span>
                <h3 className="mt-4 text-lg font-semibold text-white">Pilih atau buat proyek</h3>
                <p className="mt-2 max-w-md text-sm leading-relaxed text-studio-300">
                  Proyek menyimpan folder bahan, pengaturan render, mode playlist, dan riwayat
                  konfigurasi. Pilih proyek di daftar, atau buat proyek baru untuk mulai.
                </p>
                <div className="mt-5 flex flex-wrap justify-center gap-2.5">
                  <Button onClick={() => setDialogOpen(true)}>
                    <Plus className="h-4 w-4" aria-hidden />
                    Proyek baru
                  </Button>
                  <Button variant="secondary" onClick={() => fileInputRef.current?.click()}>
                    <Upload className="h-4 w-4" aria-hidden />
                    Impor proyek
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {dialogOpen ? (
        <NewProjectDialog
          onClose={() => setDialogOpen(false)}
          onCreated={(project) => {
            setDialogOpen(false);
            handleCreated(project);
          }}
        />
      ) : null}
    </div>
  );
}

function NewProjectDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (project: ProjectDetail) => void;
}) {
  const api = useStudioApi();
  const baseUrl = api.getBaseUrl();
  const queryClient = useQueryClient();
  const presetsQuery = usePresetsQuery();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [presetId, setPresetId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const presets = presetsQuery.data?.items ?? [];

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setError("Nama proyek wajib diisi.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const config = createDefaultProjectConfig(trimmedName);
      const preset = presets.find((item) => item.id === presetId);
      if (preset) {
        config.render = preset.config.render;
        config.playlist = preset.config.playlist;
      }
      const project = await api.createProject({
        name: trimmedName,
        description: description.trim() || null,
        status: "draft",
        config,
      });
      await queryClient.invalidateQueries({ queryKey: [projectKeys.all, baseUrl, "list"] });
      onCreated(project);
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/75 p-4 backdrop-blur-sm sm:items-center"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !submitting) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="new-project-title"
        className="my-auto w-full max-w-lg rounded-2xl border border-studio-700 bg-studio-850 p-5 shadow-panel sm:p-6"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="new-project-title" className="text-lg font-semibold text-white">
              Proyek baru
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-studio-400">
              Proyek dibuat dengan konfigurasi versi 1 (schemaVersion 1).
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8"
            aria-label="Tutup dialog proyek baru"
            disabled={submitting}
            onClick={onClose}
          >
            <X className="h-4 w-4" aria-hidden />
          </Button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4" noValidate>
          <Field label="Nama proyek" htmlFor="new-project-name">
            <TextInput
              id="new-project-name"
              name="projectName"
              value={name}
              autoFocus
              maxLength={200}
              placeholder="Contoh: Lagu Kenangan Vol. 1"
              onChange={(event) => {
                setName(event.target.value);
                setError(null);
              }}
            />
          </Field>
          <Field label="Deskripsi" htmlFor="new-project-description" hint="Opsional.">
            <TextArea
              id="new-project-description"
              name="projectDescription"
              value={description}
              maxLength={4000}
              placeholder="Catatan singkat tentang proyek"
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          <Field
            label="Mulai dari preset"
            htmlFor="new-project-preset"
            hint="Preset hanya mengisi pengaturan render dan playlist. Semua nilai masih bisa diubah."
          >
            <SelectInput
              id="new-project-preset"
              value={presetId}
              onChange={(event) => setPresetId(event.target.value)}
            >
              <option value="">Pengaturan standar (1080p · 30 fps · L1)</option>
              {presets.map((preset) => (
                <option key={preset.id} value={preset.id}>
                  {preset.name} ({preset.config.render.resolution} · {preset.config.render.fps} fps ·{" "}
                  {preset.config.playlist.mode})
                </option>
              ))}
            </SelectInput>
          </Field>

          {error ? (
            <p
              role="alert"
              className="rounded-xl border border-rose-400/25 bg-rose-500/[0.07] px-3.5 py-2.5 text-xs leading-relaxed text-rose-100"
            >
              {error}
            </p>
          ) : null}

          <div className="flex flex-wrap justify-end gap-2.5 pt-1">
            <Button variant="ghost" disabled={submitting} onClick={onClose}>
              Batal
            </Button>
            <Button type="submit" disabled={submitting || !name.trim()}>
              {submitting ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
              ) : (
                <Plus className="h-4 w-4" aria-hidden />
              )}
              {submitting ? "Membuat..." : "Buat proyek"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
