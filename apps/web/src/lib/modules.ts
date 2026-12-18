import {
  AudioLines,
  AudioWaveform,
  Clapperboard,
  FolderKanban,
  LayoutDashboard,
  ListChecks,
  ListMusic,
  ListTree,
  MonitorPlay,
  Repeat2,
  Settings,
  TextQuote,
  type LucideIcon,
} from "lucide-react";
import type { StudioModuleId } from "@satset/shared-types";

export interface ModuleDefinition {
  id: StudioModuleId;
  label: string;
  icon: LucideIcon;
  phase: number;
  status: "active" | "planned";
  tagline: string;
  description: string;
  capabilities: string[];
}

export const MODULES: readonly ModuleDefinition[] = [
  {
    id: "dashboard",
    label: "Dashboard",
    icon: LayoutDashboard,
    phase: 1,
    status: "active",
    tagline: "Ringkasan kesehatan sistem",
    description: "Titik masuk ke semua modul produksi dan status fondasi aplikasi.",
    capabilities: [],
  },
  {
    id: "projects",
    label: "Project Manager",
    icon: FolderKanban,
    phase: 1,
    status: "active",
    tagline: "Proyek, konfigurasi, dan aset",
    description:
      "Kelola proyek, folder bahan visual dan audio, preset, riwayat perubahan, impor/ekspor, serta pemindaian aset.",
    capabilities: [
      "Buat, ubah, hapus, dan duplikasi proyek",
      "Konfigurasi proyek berversi dengan schemaVersion 1",
      "Auto-save, riwayat konfigurasi, dan pemulihan versi",
      "Preset bawaan dan preset milik pengguna",
      "Impor dan ekspor proyek sebagai dokumen JSON",
      "Pemindai aset: validasi file, metadata, durasi, dan thumbnail",
    ],
  },
  {
    id: "video-studio",
    label: "Video Studio",
    icon: Clapperboard,
    phase: 5,
    status: "active",
    tagline: "Visual dan efek",
    description:
      "Gerakan kamera, color grading, dan transisi yang disimpan per proyek dan dipakai saat render FFmpeg.",
    capabilities: [
      "Gerakan kamera: Ken Burns, zoom, dan pan",
      "Color grading: brightness, contrast, dan saturation",
      "Transisi fade antarsegmen",
      "Overlay logo gambar dengan posisi, lebar, dan transparansi",
      "Pengaturan visual dipakai langsung di render job",
    ],
  },
  {
    id: "looper-studio",
    label: "Looper Studio",
    icon: Repeat2,
    phase: 5,
    status: "active",
    tagline: "Loop visual",
    description: "Ulangi visual video yang lebih pendek dari audio sampai durasi segmen terpenuhi di render FFmpeg.",
    capabilities: ["Loop visual video mengikuti durasi audio", "Visual gambar otomatis diulang"],
  },
  {
    id: "audio-studio",
    label: "Audio Studio",
    icon: AudioLines,
    phase: 2,
    status: "active",
    tagline: "Playlist dan mastering audio",
    description:
      "Mesin pemrosesan audio untuk membaca playlist, menganalisis waveform, dan menyiapkan audio yang siap dirender.",
    capabilities: [
      "Membaca MP3, WAV, FLAC, AAC, M4A, dan OGG",
      "Durasi, metadata, total playlist, dan audio preview",
      "Waveform dan normalisasi EBU R128",
      "Loudness target, true peak, fade, crossfade, dan mixing",
      "Cache audio, invalidasi cache, dan multithreading",
    ],
  },
  {
    id: "visualizer",
    label: "Visualizer",
    icon: AudioWaveform,
    phase: 5,
    status: "active",
    tagline: "Visualizer reaktif audio",
    description: "Visual reaktif audio dari timeline yang digabungkan ke video hasil render melalui FFmpeg.",
    capabilities: [
      "Model waveform, frequency bars, dan spectrum",
      "Warna, posisi, dan transparansi",
      "Dipakai langsung saat render job",
    ],
  },
  {
    id: "lyrics",
    label: "Lyrics & Karaoke",
    icon: TextQuote,
    phase: 6,
    status: "active",
    tagline: "Lirik dan karaoke",
    description:
      "Impor lirik LRC, SRT, atau TXT, atur timestamp per baris, lalu cek sinkronisasi dengan audio proyek.",
    capabilities: [
      "Impor LRC, SRT, dan TXT",
      "Editor timestamp dan teks per baris",
      "Preview karaoke dengan audio aset proyek",
      "Simpan dan hapus dokumen lirik per proyek",
    ],
  },
  {
    id: "timeline",
    label: "Timeline Editor",
    icon: ListTree,
    phase: 6,
    status: "active",
    tagline: "Editor multi-track",
    description:
      "Edit track dan clip timeline dengan kontrol angka. Perubahan clip dipakai oleh render FFmpeg berikutnya.",
    capabilities: [
      "Ubah posisi dan in point clip, serta durasi audio",
      "Potong clip di tengah dan hapus clip",
      "Kunci track dari perubahan clip",
      "Perubahan clip dipakai saat render",
    ],
  },
  {
    id: "playlists",
    label: "Playlist Manager",
    icon: ListMusic,
    phase: 3,
    status: "active",
    tagline: "Playlist dan empat mode logika",
    description:
      "Penyusun playlist dan perencana timeline untuk mode L1, L2, L3, dan L4 dengan satu Timeline Planner.",
    capabilities: [
      "L1 Single Video Loop",
      "L2 Random Visual Loop",
      "L3 Perfect Sync",
      "L4 Full Playlist Shuffle",
      "Pin Top 3, hindari duplikat, target durasi, dan timestamp YouTube",
    ],
  },
  {
    id: "youtube",
    label: "YouTube Agent",
    icon: MonitorPlay,
    phase: 7,
    status: "active",
    tagline: "Multi-channel dan analitik",
    description:
      "Hubungkan channel lewat Google OAuth 2.0, siapkan upload dari render selesai, upload langsung atau terjadwal, dan sinkronkan analitik resmi.",
    capabilities: [
      "Google OAuth 2.0 dan token terenkripsi di backend",
      "Dashboard multi-channel: sinkronkan dan putuskan channel",
      "Draft upload: channel, render job, judul, deskripsi, tag, kategori, privasi",
      "Upload langsung atau terjadwal lewat YouTube Data API v3",
      "Sinkronisasi analitik harian; metrik kosong ditandai tidak tersedia",
    ],
  },
  {
    id: "render-queue",
    label: "Render Queue",
    icon: ListChecks,
    phase: 4,
    status: "active",
    tagline: "Antrean dan batch render",
    description:
      "Mesin render FFmpeg dengan antrean, batch, pemilihan encoder perangkat keras, fallback CPU, dan validasi output.",
    capabilities: [
      "Resolusi 720p sampai 4K dan FPS 24 sampai 60",
      "H.264, H.265, AAC, CBR, dan VBR",
      "Deteksi GPU otomatis dan fallback encoder",
      "Render queue, batch L1–L4, pembatalan, retry, progres nyata, dan log",
      "Pemulihan job macet saat backend mulai ulang",
      "Validasi hasil akhir dengan FFprobe",
    ],
  },
  {
    id: "settings",
    label: "Settings",
    icon: Settings,
    phase: 1,
    status: "active",
    tagline: "Koneksi dan konfigurasi aplikasi",
    description: "Atur alamat backend yang dipakai oleh web shell dan periksa kontrak aplikasi.",
    capabilities: [],
  },
];

export function getModule(id: StudioModuleId): ModuleDefinition {
  const found = MODULES.find((module) => module.id === id);
  if (!found) {
    throw new Error(`Modul tidak dikenal: ${id}`);
  }
  return found;
}
