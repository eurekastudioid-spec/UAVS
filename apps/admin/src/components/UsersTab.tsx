import { useState } from "react";

import { adminFetch, AdminApiError } from "../api";
import { formatDate, useAdminList } from "../hooks/useAdminList";
import type { AdminUser } from "../types";

export function UsersTab({ token }: { token: string | null }) {
  const { data, error, loading, reload } = useAdminList<AdminUser>("/admin/users", token);
  const [actionError, setActionError] = useState<string | null>(null);

  async function toggleActive(user: AdminUser) {
    setActionError(null);
    try {
      await adminFetch<AdminUser>(`/admin/users/${user.id}`, token, {
        method: "PATCH",
        body: JSON.stringify({ isActive: !user.isActive }),
      });
      reload();
    } catch (cause) {
      setActionError(cause instanceof AdminApiError ? cause.message : "Gagal mengubah pengguna.");
    }
  }

  return (
    <div className="panel">
      <h2>Pengguna</h2>
      {error ? <div className="error">{error}</div> : null}
      {actionError ? <div className="error">{actionError}</div> : null}
      {loading && !data ? <p className="muted">Memuat...</p> : null}
      {data ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Email</th>
                <th>Nama</th>
                <th>Peran</th>
                <th>Organisasi</th>
                <th>Status</th>
                <th>Aksi</th>
              </tr>
            </thead>
            <tbody>
              {data.map((user) => (
                <tr key={user.id}>
                  <td>{user.email}</td>
                  <td>{user.displayName}</td>
                  <td>{user.isSuperadmin ? <span className="badge warn">superadmin</span> : "pengguna"}</td>
                  <td className="muted">
                    {user.organizations.length
                      ? user.organizations.map((org) => `${org.name} (${org.role})`).join(", ")
                      : "-"}
                  </td>
                  <td>
                    <span className={user.isActive ? "badge ok" : "badge bad"}>
                      {user.isActive ? "aktif" : "nonaktif"}
                    </span>
                    <div className="muted">Dibuat {formatDate(user.createdAt)}</div>
                  </td>
                  <td>
                    <button
                      className={user.isActive ? "button danger" : "button secondary"}
                      type="button"
                      onClick={() => void toggleActive(user)}
                    >
                      {user.isActive ? "Nonaktifkan" : "Aktifkan"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
