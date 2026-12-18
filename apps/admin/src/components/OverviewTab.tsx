import { useEffect, useState } from "react";

import { adminFetch, AdminApiError } from "../api";
import type { AdminOverview } from "../types";

export function OverviewTab({ token }: { token: string | null }) {
  const [data, setData] = useState<AdminOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    adminFetch<AdminOverview>("/admin/overview", token)
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setError(null);
        }
      })
      .catch((cause: unknown) => {
        if (!cancelled) {
          setError(cause instanceof AdminApiError ? cause.message : "Gagal memuat ringkasan.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (error) {
    return <div className="error">{error}</div>;
  }
  if (!data) {
    return <p className="muted">Memuat ringkasan...</p>;
  }
  const items: Array<[string, number]> = [
    ["Pengguna", data.users],
    ["Organisasi", data.organizations],
    ["Perangkat", data.devices],
    ["Lisensi aktif", data.activeLicenses],
    ["Proyek", data.projects],
    ["Render", data.renders],
  ];
  return (
    <div className="stats">
      {items.map(([label, value]) => (
        <div className="stat" key={label}>
          <span className="muted">{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}
