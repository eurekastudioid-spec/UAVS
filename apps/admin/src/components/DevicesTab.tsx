import { formatDate, useAdminList } from "../hooks/useAdminList";
import type { AdminDevice } from "../types";

export function DevicesTab({ token }: { token: string | null }) {
  const { data, error, loading } = useAdminList<AdminDevice>("/admin/devices", token);
  return (
    <div className="panel">
      <h2>Perangkat</h2>
      {error ? <div className="error">{error}</div> : null}
      {loading && !data ? <p className="muted">Memuat...</p> : null}
      {data && data.length === 0 ? <p className="muted">Belum ada perangkat terdaftar.</p> : null}
      {data && data.length > 0 ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Organisasi</th>
                <th>Nama</th>
                <th>Platform</th>
                <th>Versi</th>
                <th>Status</th>
                <th>Terakhir aktif</th>
              </tr>
            </thead>
            <tbody>
              {data.map((device) => (
                <tr key={device.id}>
                  <td>{device.organizationName}</td>
                  <td>{device.name}</td>
                  <td>{device.platform}</td>
                  <td className="muted">{device.appVersion ?? "-"}</td>
                  <td>
                    <span className={device.status === "revoked" ? "badge bad" : "badge ok"}>
                      {device.status}
                    </span>
                  </td>
                  <td className="muted">{formatDate(device.lastSeenAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
