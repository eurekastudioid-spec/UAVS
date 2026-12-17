import { Menu, RefreshCw } from "lucide-react";
import { Badge, Button, cn, type BadgeProps } from "@satset/ui";

import { useHealthQuery } from "../lib/health";
import type { ModuleDefinition } from "../lib/modules";
import { useUiStore } from "../stores/ui";

interface ConnectionBadge {
  label: string;
  variant: NonNullable<BadgeProps["variant"]>;
  dotClass: string;
  title: string;
}

export function Topbar({ module }: { module: ModuleDefinition }) {
  const setSidebarOpen = useUiStore((state) => state.setSidebarOpen);
  const { data, error, isPending, isFetching, refetch } = useHealthQuery();

  let connection: ConnectionBadge;
  if (isPending) {
    connection = {
      label: "Memeriksa backend",
      variant: "neutral",
      dotClass: "bg-studio-400",
      title: "Sedang memeriksa endpoint health.",
    };
  } else if (error) {
    connection = {
      label: "Backend offline",
      variant: "danger",
      dotClass: "bg-rose-400",
      title: "Backend tidak dapat dihubungi. Buka Dashboard untuk detail.",
    };
  } else if (data.health.status === "ok") {
    connection = {
      label: "Sistem sehat",
      variant: "success",
      dotClass: "bg-emerald-400",
      title: "Backend dan database tersambung, migrasi sudah diterapkan.",
    };
  } else {
    connection = {
      label: "Perlu perhatian",
      variant: "warning",
      dotClass: "bg-amber-400",
      title: data.health.database.message ?? "Backend tersambung, tetapi ada yang perlu diperiksa.",
    };
  }

  return (
    <header className="sticky top-0 z-20 border-b border-studio-700/60 bg-studio-950/75 backdrop-blur-xl">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-6 lg:px-8">
        <Button
          variant="ghost"
          size="icon"
          className="-ml-2 h-9 w-9 lg:hidden"
          aria-label="Buka menu navigasi"
          onClick={() => setSidebarOpen(true)}
        >
          <Menu className="h-5 w-5" />
        </Button>

        <div className="min-w-0 flex-1">
          <p className="truncate text-[10px] font-semibold uppercase tracking-[0.2em] text-studio-400">
            Studio / {module.label}
          </p>
          <h1 className="truncate text-sm font-semibold text-white sm:text-base">
            {module.tagline}
          </h1>
        </div>

        <Badge
          variant={connection.variant}
          className="hidden sm:inline-flex"
          title={connection.title}
          aria-live="polite"
        >
          <span aria-hidden className={cn("h-1.5 w-1.5 rounded-full", connection.dotClass)} />
          {connection.label}
        </Badge>

        <Button
          variant="outline"
          size="icon"
          className="h-9 w-9"
          aria-label="Uji ulang koneksi backend"
          title="Uji ulang koneksi backend"
          disabled={isFetching}
          onClick={() => void refetch()}
        >
          <RefreshCw className={cn("h-4 w-4", isFetching && "animate-spin")} aria-hidden />
        </Button>
      </div>
    </header>
  );
}
