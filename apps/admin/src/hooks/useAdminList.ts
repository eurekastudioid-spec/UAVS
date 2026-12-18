import { useCallback, useEffect, useState } from "react";

import { adminFetch, AdminApiError } from "../api";

export function useAdminList<T>(path: string, token: string | null) {
  const [data, setData] = useState<T[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(() => {
    let cancelled = false;
    setLoading(true);
    adminFetch<T[]>(path, token)
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setError(null);
        }
      })
      .catch((cause: unknown) => {
        if (!cancelled) {
          setError(cause instanceof AdminApiError ? cause.message : "Gagal memuat data.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [path, token]);

  useEffect(() => {
    const cancel = reload();
    return cancel;
  }, [reload]);

  return { data, error, loading, reload };
}

export function formatDate(value: string | null): string {
  if (!value) {
    return "-";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("id-ID");
}

export function statusClass(status: string | null): string {
  if (!status) {
    return "badge";
  }
  if (status === "active" || status === "trialing") {
    return status === "trialing" ? "badge warn" : "badge ok";
  }
  if (status === "revoked" || status === "expired" || status === "suspended") {
    return "badge bad";
  }
  return "badge";
}
