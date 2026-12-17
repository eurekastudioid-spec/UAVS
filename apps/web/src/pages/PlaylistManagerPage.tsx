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
  total: number;
}

interface AssetItem {
  id: string;
  kind: string;
  filename: string;
}

interface AssetListResponse {
  items: AssetItem[];
  total: number;
}

interface PlaylistTrack {
  id: string;
  assetId: string;
  filename: string;
  durationSeconds: number | null;
  position: number;
  pinned: boolean;
}

interface PlaylistTrackListResponse {
  items: PlaylistTrack[];
  total: number;
}

interface PlaylistSummary {
  id: string;
  name: string;
  mode: string;
  trackCount: number;
  totalDurationSeconds: number;
}

interface PlaylistListResponse {
  items: PlaylistSummary[];
  total: number;
}

interface TimelineClip {
  id: string;
  assetId: string | null;
  startSeconds: number;
  durationSeconds: number;
}

interface TimelineTrack {
  id: string;
  kind: string;
  name: string;
  clips: TimelineClip[];
}

interface TimelineResponse {
  tracks: TimelineTrack[];
  totalDurationSeconds: number;
  clipCount: number;
}

async function fetchJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? `Permintaan gagal (${response.status}).`);
  }
  return (await response.json()) as T;
}

export function PlaylistManagerPage() {
  const apiBaseUrl = useSettingsStore((state) => state.apiBaseUrl);

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectId, setProjectId] = useState("");
  const [assets, setAssets] = useState<AssetItem[]>([]);
  const [playlists, setPlaylists] = useState<PlaylistSummary[]>([]);
  const [selectedPlaylistId, setSelectedPlaylistId] = useState("");
  const [tracks, setTracks] = useState<PlaylistTrack[]>([]);
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);

  const [playlistName, setPlaylistName] = useState("");
  const [playlistMode, setPlaylistMode] = useState("L1");
  const [selectedAssetId, setSelectedAssetId] = useState("");
  const [planMode, setPlanMode] = useState("L1");
  const [error, setError] = useState<string | null>(null);

  const audioAssets = assets.filter((asset) => asset.kind === "audio");

  async function loadProjects() {
    try {
      const result = await fetchJson<ProjectListResponse>(apiBaseUrl, "/projects");
      setProjects(result.items);
      if (result.items.length > 0 && !projectId) {
        const first = result.items[0];
        if (first) setProjectId(first.id);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat proyek.");
    }
  }

  async function loadAssets(nextProjectId: string) {
    if (!nextProjectId) {
      setAssets([]);
      return;
    }
    try {
      const result = await fetchJson<AssetListResponse>(apiBaseUrl, `/projects/${nextProjectId}/assets`);
      setAssets(result.items);
      const firstAudio = result.items.find((asset) => asset.kind === "audio");
      setSelectedAssetId(firstAudio?.id ?? "");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat aset.");
    }
  }

  async function loadPlaylists(nextProjectId: string) {
    if (!nextProjectId) {
      setPlaylists([]);
      setSelectedPlaylistId("");
      return;
    }
    try {
      const result = await fetchJson<PlaylistListResponse>(apiBaseUrl, `/projects/${nextProjectId}/playlists`);
      setPlaylists(result.items);
      if (result.items.length > 0 && !selectedPlaylistId) {
        const first = result.items[0];
        if (first) setSelectedPlaylistId(first.id);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat playlist.");
    }
  }

  async function loadTracks(nextProjectId: string, playlistId: string) {
    if (!nextProjectId || !playlistId) {
      setTracks([]);
      return;
    }
    try {
      const result = await fetchJson<PlaylistTrackListResponse>(
        apiBaseUrl,
        `/projects/${nextProjectId}/playlists/${playlistId}/tracks`,
      );
      setTracks(result.items);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal memuat track.");
    }
  }

  async function loadTimeline(nextProjectId: string) {
    if (!nextProjectId) {
      setTimeline(null);
      return;
    }
    try {
      const result = await fetchJson<TimelineResponse>(apiBaseUrl, `/projects/${nextProjectId}/timeline`);
      setTimeline(result);
    } catch {
      setTimeline(null);
    }
  }

  useEffect(() => {
    void loadProjects();
  }, []);

  useEffect(() => {
    void loadAssets(projectId);
    void loadPlaylists(projectId);
    void loadTimeline(projectId);
    setTracks([]);
    setSelectedPlaylistId("");
  }, [projectId]);

  useEffect(() => {
    void loadTracks(projectId, selectedPlaylistId);
  }, [projectId, selectedPlaylistId]);

  async function handleCreatePlaylist() {
    if (!projectId || !playlistName.trim()) return;
    setError(null);
    try {
      await fetchJson(apiBaseUrl, `/projects/${projectId}/playlists`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: playlistName.trim(), mode: playlistMode }),
      });
      setPlaylistName("");
      await loadPlaylists(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membuat playlist.");
    }
  }

  async function handleAddTrack() {
    if (!projectId || !selectedPlaylistId || !selectedAssetId) return;
    setError(null);
    try {
      await fetchJson(apiBaseUrl, `/projects/${projectId}/playlists/${selectedPlaylistId}/tracks`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ assetId: selectedAssetId }),
      });
      await loadTracks(projectId, selectedPlaylistId);
      await loadPlaylists(projectId);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal menambah track.");
    }
  }

  async function handlePlanTimeline() {
    if (!projectId || !selectedPlaylistId) return;
    setError(null);
    try {
      const result = await fetchJson<TimelineResponse>(apiBaseUrl, `/projects/${projectId}/timeline/plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ playlistId: selectedPlaylistId, mode: planMode }),
      });
      setTimeline(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Gagal membuat timeline.");
    }
  }

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div className="relative">
          <Badge variant="success">PHASE 3 · Playlist Manager aktif</Badge>
          <h2 className="mt-5 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
            Playlist Manager
          </h2>
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
            Susun playlist audio, tetapkan visual, dan buat timeline L1-L4.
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
        </CardHeader>
        <CardContent>
          <select
            className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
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
            <CardTitle>Buat playlist</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <input
              className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
              placeholder="Nama playlist"
              value={playlistName}
              onChange={(event) => setPlaylistName(event.target.value)}
            />
            <select
              className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
              value={playlistMode}
              onChange={(event) => setPlaylistMode(event.target.value)}
            >
              {["L1", "L2", "L3", "L4"].map((mode) => (
                <option key={mode} value={mode}>
                  {mode}
                </option>
              ))}
            </select>
            <Button onClick={() => void handleCreatePlaylist()} disabled={!projectId || !playlistName.trim()}>
              Buat playlist
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Pilih playlist</CardTitle>
          </CardHeader>
          <CardContent>
            <select
              className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
              value={selectedPlaylistId}
              onChange={(event) => setSelectedPlaylistId(event.target.value)}
            >
              <option value="">Pilih playlist</option>
              {playlists.map((playlist) => (
                <option key={playlist.id} value={playlist.id}>
                  {playlist.name} ({playlist.trackCount} track)
                </option>
              ))}
            </select>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Track playlist</CardTitle>
          <CardDescription>Tambah aset audio ke playlist terpilih.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <select
              className="h-10 flex-1 rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
              value={selectedAssetId}
              onChange={(event) => setSelectedAssetId(event.target.value)}
            >
              <option value="">Pilih aset audio</option>
              {audioAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.filename}
                </option>
              ))}
            </select>
            <Button onClick={() => void handleAddTrack()} disabled={!selectedPlaylistId || !selectedAssetId}>
              Tambah track
            </Button>
          </div>
          <div className="space-y-2">
            {tracks.length ? (
              tracks.map((track) => (
                <div
                  key={track.id}
                  className="rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-sm text-studio-200"
                >
                  {track.position + 1}. {track.filename}
                  {track.pinned ? " (pinned)" : ""}
                </div>
              ))
            ) : (
              <div className="text-sm text-studio-400">Belum ada track.</div>
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Buat timeline</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <select
            className="h-10 w-full rounded-xl border border-studio-700/80 bg-studio-900/60 px-3 text-sm text-studio-100"
            value={planMode}
            onChange={(event) => setPlanMode(event.target.value)}
          >
            {["L1", "L2", "L3", "L4"].map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
          <Button onClick={() => void handlePlanTimeline()} disabled={!selectedPlaylistId}>
            Buat timeline
          </Button>
          {timeline ? (
            <div className="text-sm text-studio-200">
              Durasi total: {timeline.totalDurationSeconds.toFixed(2)} detik · Clip: {timeline.clipCount}
              {timeline.tracks.map((track) => (
                <div key={track.id} className="mt-2 text-studio-300">
                  {track.name}: {track.clips.length} clip
                </div>
              ))}
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
