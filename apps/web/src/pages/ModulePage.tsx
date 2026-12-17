import { ArrowLeft, CircleCheck, Clock } from "lucide-react";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@satset/ui";

import type { ModuleDefinition } from "../lib/modules";
import { useUiStore } from "../stores/ui";

/** Honest placeholder for modules that belong to a later phase. It has no fake actions. */
export function ModulePage({ module }: { module: ModuleDefinition }) {
  const setActiveModule = useUiStore((state) => state.setActiveModule);
  const Icon = module.icon;

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-3xl border border-studio-700/80 bg-studio-900/70 p-6 shadow-panel sm:p-8">
        <div
          aria-hidden
          className="pointer-events-none absolute -right-20 -top-24 h-72 w-72 rounded-full bg-sky-500/15 blur-3xl"
        />
        <div className="relative">
          <Badge variant="accent">
            <Clock className="h-3.5 w-3.5" aria-hidden />
            Dijadwalkan · FASE {module.phase}
          </Badge>

          <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-start">
            <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-sky-400/25 bg-gradient-to-br from-sky-400/20 to-blue-600/10 text-sky-300">
              <Icon className="h-6 w-6" aria-hidden />
            </span>
            <div className="min-w-0">
              <h2 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">
                {module.label}
              </h2>
              <p className="mt-2 max-w-3xl text-sm leading-relaxed text-studio-300 sm:text-[15px]">
                {module.description}
              </p>
            </div>
          </div>

          <p className="mt-6 max-w-3xl rounded-xl border border-studio-700/70 bg-studio-950/50 px-4 py-3 text-xs leading-relaxed text-studio-300 sm:text-[13px]">
            Modul ini belum aktif di PHASE 1. Layar ini tidak menampilkan data contoh dan tidak
            memiliki tombol produksi palsu. Fungsi nyata modul akan dibangun pada FASE {module.phase}
            {" "}dan diuji sebelum dinyatakan selesai.
          </p>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-[1.35fr_0.65fr]">
        <Card>
          <CardHeader>
            <CardTitle>Ruang lingkup yang direncanakan</CardTitle>
            <CardDescription>
              Daftar kemampuan utama yang menjadi target modul ini.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-2.5 sm:grid-cols-2">
              {module.capabilities.map((capability) => (
                <li
                  key={capability}
                  className="flex items-start gap-2.5 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-[13px] leading-relaxed text-studio-200"
                >
                  <CircleCheck
                    className="mt-0.5 h-4 w-4 shrink-0 text-sky-300"
                    aria-hidden
                  />
                  <span>{capability}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Status modul</CardTitle>
            <CardDescription>Informasi tahap pembangunan.</CardDescription>
          </CardHeader>
          <CardContent className="flex-1 space-y-2.5">
            <div className="flex items-center justify-between gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-sm">
              <span className="text-studio-400">Status</span>
              <Badge variant="warning">Belum aktif</Badge>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-sm">
              <span className="text-studio-400">Fase</span>
              <span className="font-semibold text-studio-100">FASE {module.phase}</span>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-studio-700/60 bg-studio-900/45 px-3.5 py-3 text-sm">
              <span className="text-studio-400">Tahap saat ini</span>
              <span className="font-semibold text-studio-100">PHASE 1</span>
            </div>
            <p className="pt-2 text-xs leading-relaxed text-studio-400">
              Tahap saat ini mencakup fondasi aplikasi dan Project Manager: proyek, konfigurasi
              berversi, preset, impor/ekspor, serta pemindai aset. Mesin produksi menyusul pada fase
              berikutnya.
            </p>
          </CardContent>
          <CardFooter>
            <Button variant="secondary" onClick={() => setActiveModule("dashboard")}>
              <ArrowLeft className="h-4 w-4" aria-hidden />
              Kembali ke Dashboard
            </Button>
          </CardFooter>
        </Card>
      </div>
    </div>
  );
}
