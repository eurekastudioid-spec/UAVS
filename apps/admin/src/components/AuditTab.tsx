import { formatDate, useAdminList } from "../hooks/useAdminList";
import type { AdminAuditLog } from "../types";

export function AuditTab({ token }: { token: string | null }) {
  const { data, error, loading } = useAdminList<AdminAuditLog>("/admin/audit-logs?limit=200", token);
  return (
    <div className="panel">
      <h2>Audit log</h2>
      {error ? <div className="error">{error}</div> : null}
      {loading && !data ? <p className="muted">Memuat...</p> : null}
      {data && data.length === 0 ? <p className="muted">Belum ada catatan audit.</p> : null}
      {data && data.length > 0 ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Waktu</th>
                <th>Aksi</th>
                <th>Entitas</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {data.map((log) => (
                <tr key={log.id}>
                  <td className="muted">{formatDate(log.createdAt)}</td>
                  <td>{log.action}</td>
                  <td className="muted">
                    {log.entityType ?? "-"} {log.entityId ? `· ${log.entityId.slice(0, 8)}` : ""}
                  </td>
                  <td>
                    <pre>{JSON.stringify(log.details)}</pre>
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
