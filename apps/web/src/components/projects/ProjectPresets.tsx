import { useState, type FormEvent } from "react";
import { Bookmark, Loader2, Trash2 } from "lucide-react";
import type { PresetPayload, PresetResponse } from "@satset/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, cn } from "@satset/ui";

import { describeApiError } from "../../lib/errors";
import { projectKeys, usePresetsQuery, useStudioApi } from "../../lib/projects";
import { Field, TextInput, inputClass } from "./FormControls";

export function ProjectPresets({
  payload,
  presetName,
  onPresetNameChange,
  onApply,
  disabled,
}: {
  payload: PresetPayload;
  presetName: string;
  onPresetNameChange: (value: string) => void;
  onApply: (preset: PresetResponse) => void;
  disabled?: boolean;
}) {
  const api = useStudioApi();
  const queryClient = useQueryClient();
  const presetsQuery = usePresetsQuery();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const presets = presetsQuery.data?.items ?? [];

  async function refreshPresets() {
    await queryClient.invalidateQueries({ queryKey: projectKeys.presetList(api.getBaseUrl()) });
  }

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = presetName.trim();
    if (!name) {
      setError("Nama preset wajib diisi.");
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await api.createPreset({ name, config: payload });
      onPresetNameChange("");
      setNotice(`Preset "${name}" tersimpan.`);
      await refreshPresets();
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(preset: PresetResponse) {
    setBusyId(preset.id);
    setError(null);
    setNotice(null);
    try {
      await api.deletePreset(preset.id);
      setNotice(`Preset "${preset.name}" dihapus.`);
      await refreshPresets();
    } catch (cause) {
      setError(describeApiError(cause).message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Preset konfigurasi</CardTitle>
        <CardDescription>
          Preset menyimpan pengaturan render dan playlist. Folder tetap milik proyek ini.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {presetsQuery.isPending ? (
          <div className="flex items-center gap-2 text-sm text-studio-300" role="status">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            Memuat preset...
          </div>
        ) : presetsQuery.error ? (
          <p role="alert" className="rounded-xl border border-rose-400/25 bg-rose-500/[0.07] px-3.5 py-3 text-sm text-rose-100">
            {describeApiError(presetsQuery.error).message}
          </p>
        ) : presets.length === 0 ? (
          <p className="text-sm text-studio-400">Belum ada preset.</p>
        ) : (
          <ul className="space-y-2">
            {presets.map((preset) => (
              <li
                key={preset.id}
                className="flex flex-col gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-studio-100">{preset.name}</span>
                    {preset.isBuiltin ? <Badge variant="info">Bawaan</Badge> : <Badge variant="neutral">Milik saya</Badge>}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-studio-400">
                    {preset.config.playlist.mode} · {preset.config.render.resolution} ·{" "}
                    {preset.config.render.fps} fps · {preset.config.render.videoCodec.toUpperCase()} ·{" "}
                    {preset.config.render.bitrateKbps.toLocaleString("id-ID")} kbps
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={disabled}
                    onClick={() => onApply(preset)}
                  >
                    <Bookmark className="h-3.5 w-3.5" aria-hidden />
                    Terapkan
                  </Button>
                  {!preset.isBuiltin ? (
                    <Button
                      size="icon"
                      variant="ghost"
                      className="h-8 w-8 text-studio-400 hover:text-rose-300"
                      aria-label={`Hapus preset ${preset.name}`}
                      title="Hapus preset"
                      disabled={busyId === preset.id}
                      onClick={() => void handleDelete(preset)}
                    >
                      {busyId === preset.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" aria-hidden />
                      )}
                    </Button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}

        <form
          onSubmit={handleSave}
          className="rounded-xl border border-studio-700/70 bg-studio-950/40 p-4"
        >
          <Field
            label="Simpan pengaturan saat ini sebagai preset"
            htmlFor="preset-name"
            hint="Nama harus unik di workspace ini. Maksimal 80 karakter."
          >
            <div className="flex flex-col gap-2 sm:flex-row">
              <TextInput
                id="preset-name"
                name="presetName"
                value={presetName}
                maxLength={80}
                placeholder="Contoh: Gaya channel saya"
                onChange={(event) => {
                  onPresetNameChange(event.target.value);
                  setError(null);
                  setNotice(null);
                }}
                className={cn(inputClass, "sm:flex-1")}
              />
              <Button type="submit" variant="outline" disabled={saving || !presetName.trim()}>
                {saving ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                ) : (
                  <Bookmark className="h-4 w-4" aria-hidden />
                )}
                Simpan preset
              </Button>
            </div>
          </Field>
          <div aria-live="polite" className="mt-2 min-h-0">
            {error ? (
              <p role="alert" className="text-xs leading-relaxed text-rose-300">
                {error}
              </p>
            ) : notice ? (
              <p className="text-xs leading-relaxed text-emerald-300">{notice}</p>
            ) : null}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
