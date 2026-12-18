import { formatDate, statusClass, useAdminList } from "../hooks/useAdminList";
import type { AdminOrganization } from "../types";

export function OrganizationsTab({ token }: { token: string | null }) {
  const { data, error, loading } = useAdminList<AdminOrganization>("/admin/organizations", token);
  return (
    <div className="panel">
      <h2>Organisasi</h2>
      {error ? <div className="error">{error}</div> : null}
      {loading && !data ? <p className="muted">Memuat...</p> : null}
      {data ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Nama</th>
                <th>Slug</th>
                <th>Paket</th>
                <th>Lisensi</th>
                <th>Pengguna</th>
                <th>Proyek</th>
                <th>Perangkat</th>
                <th>Dibuat</th>
              </tr>
            </thead>
            <tbody>
              {data.map((item) => (
                <tr key={item.id}>
                  <td>{item.name}</td>
                  <td className="muted">{item.slug}</td>
                  <td>{item.plan}</td>
                  <td>
                    <span className={statusClass(item.licenseStatus)}>
                      {item.licensePlan ? `${item.licensePlan} · ${item.licenseStatus}` : "tanpa lisensi"}
                    </span>
                  </td>
                  <td>{item.userCount}</td>
                  <td>{item.projectCount}</td>
                  <td>{item.deviceCount}</td>
                  <td className="muted">{formatDate(item.createdAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
