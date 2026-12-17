import { Clapperboard, X } from "lucide-react";
import { APP_NAME, RELEASE_STAGE } from "@satset/shared-types";
import { Button, cn } from "@satset/ui";

import { MODULES } from "../lib/modules";
import { useUiStore } from "../stores/ui";

export function Sidebar() {
  const activeModule = useUiStore((state) => state.activeModule);
  const sidebarOpen = useUiStore((state) => state.sidebarOpen);
  const setActiveModule = useUiStore((state) => state.setActiveModule);
  const setSidebarOpen = useUiStore((state) => state.setSidebarOpen);

  return (
    <>
      {sidebarOpen ? (
        <button
          type="button"
          aria-label="Tutup menu navigasi"
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-sm lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      <aside
        aria-label="Navigasi utama"
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-[272px] flex-col border-r border-studio-700/70 bg-studio-900/95 backdrop-blur-xl transition-transform duration-200 lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex items-center gap-3 border-b border-studio-700/60 px-5 py-4">
          <span className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-sky-400 via-blue-500 to-blue-700 text-white shadow-[0_12px_30px_-12px_rgba(14,165,233,0.95)]">
            <Clapperboard className="h-5 w-5" aria-hidden />
            <span className="absolute -bottom-1 -right-1 h-3 w-3 rounded-full border-2 border-studio-900 bg-orange-400" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[13px] font-extrabold leading-tight tracking-[0.16em] text-white">
              ULTIMATE
            </p>
            <p className="mt-0.5 text-[9.5px] font-semibold leading-tight tracking-[0.13em] text-sky-300">
              AUTO VIDEO STUDIO
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="-mr-2 h-9 w-9 lg:hidden"
            aria-label="Tutup menu navigasi"
            onClick={() => setSidebarOpen(false)}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3" aria-label="Menu modul studio">
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.22em] text-studio-400">
            Ruang kerja
          </p>
          <ul className="space-y-0.5">
            {MODULES.map((module) => {
              const Icon = module.icon;
              const isActive = module.id === activeModule;
              return (
                <li key={module.id}>
                  <button
                    type="button"
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => setActiveModule(module.id)}
                    className={cn(
                      "group relative flex w-full cursor-pointer items-center gap-3 rounded-xl px-3 py-2 text-left text-[13px] font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-sky-400/70",
                      isActive
                        ? "bg-gradient-to-r from-sky-500/25 via-sky-500/10 to-transparent text-white ring-1 ring-inset ring-sky-400/30"
                        : "text-studio-300 hover:bg-studio-800/70 hover:text-white",
                    )}
                  >
                    {isActive ? (
                      <span
                        aria-hidden
                        className="absolute left-0 top-1/2 h-6 w-0.5 -translate-y-1/2 rounded-full bg-sky-400 shadow-[0_0_12px_rgba(56,189,248,0.9)]"
                      />
                    ) : null}
                    <Icon
                      aria-hidden
                      className={cn(
                        "h-[18px] w-[18px] shrink-0 transition-colors",
                        isActive ? "text-sky-300" : "text-studio-400 group-hover:text-sky-300",
                      )}
                    />
                    <span className="min-w-0 flex-1 truncate">{module.label}</span>
                    {isActive ? (
                      <span
                        aria-hidden
                        className="h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400 shadow-[0_0_10px_rgba(52,211,153,0.9)]"
                      />
                    ) : module.status === "active" ? (
                      <span
                        aria-hidden
                        className="shrink-0 rounded-full border border-emerald-400/25 bg-emerald-400/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wider text-emerald-300"
                      >
                        Aktif
                      </span>
                    ) : (
                      <span className="shrink-0 text-[10px] font-semibold tracking-wider text-studio-500">
                        F{module.phase}
                      </span>
                    )}
                    <span className="sr-only">
                      {isActive
                        ? "aktif"
                        : module.status === "active"
                          ? "modul aktif"
                          : `dijadwalkan pada fase ${module.phase}`}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="border-t border-studio-700/60 px-5 py-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-studio-300">Studio v0.1.0</span>
            <span className="rounded-full border border-sky-400/25 bg-sky-400/10 px-2 py-0.5 text-[10px] font-bold tracking-wider text-sky-300">
              {RELEASE_STAGE}
            </span>
          </div>
          <p className="mt-1 truncate text-[10px] text-studio-400" title={APP_NAME}>
            {APP_NAME}
          </p>
        </div>
      </aside>
    </>
  );
}
