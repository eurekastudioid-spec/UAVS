import { useState, type FormEvent } from "react";

import { adminFetch, AdminApiError } from "../api";
import { formatDate, statusClass, useAdminList } from "../hooks/useAdminList";
import type {
  AdminLicense,
  AdminLicenseCreateResult,
  AdminOrganization,
} from "../types";

const PLANS = ["free", "personal", "pro", "agency", "enterprise"];

export function LicensesTab({ token }: { token: string | null }) {
  const licenses = useAdminList<AdminLicense>("/admin/licenses", token);
  const organizations = useAdminList<AdminOrganization>("/admin/organizations", token);
  const [organizationId, setOrganizationId] = useState("");
  const [plan, setPlan] = useState("pro");
  const [expiresInDays, setExpiresInDays] = useState("365");
  const [maxDevices, setMaxDevices] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [issuedKey, setIssuedKey] = useState<string | null>(null);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setActionError(null);
    setIssuedKey(null);
    try {
      const body: Record<string, unknown> = { organizationId, plan };
      if (expiresInDays.trim()) {
        body.expiresInDays = Number(expiresInDays);
      }
      if (maxDevices.trim()) {
        body.maxDevices = Number(maxDevices);
      }
      const result = await adminFetch<AdminLicenseCreateResult>("/admin/licenses", token, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setIssuedKey(result.licenseKey);
      licenses.reload();
    } catch (cause) {
      setActionError(cause instanceof AdminApiError ? cause.message : "Gagal membuat lisensi.");
    } finally {
      setBusy(false);
    }
  }

  async function updateStatus(license: AdminLicense, status: string) {
    setActionError(null);
    try {
      await adminFetch<AdminLicense>(`/admin/licenses/${license.id}`, token, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      licenses.reload();
      organizations.reload();
    } catch (cause) {
      setActionError(cause instanceof AdminApiError ? cause.message : "Gagal mengubah lisensi.");
    }
  }

  return (
    <div className="panel">
      <h2>Lisensi</h2>
      {licenses.error ? <div className="error">{licenses.error}</div> : null}
      {actionError ? <div className="error">{actionError}</div> : null}
      {issuedKey ? (
        <div className="success">
          Kunci lisensi baru (hanya ditampilkan sekali): <span className="key-box">{issuedKey}</span>
        </div>
      ) : null}

      <form className="form-row" onSubmit={handleCreate}>
        <label className="field">
          Organisasi
          <select
            required
            value={organizationId}
            onChange={(event) => setOrganizationId(event.target.value)}
          >
            <option value="">Pilih organisasi</option>
            {(organizations.data ?? []).map((org) => (
              <option key={org.id} value={org.id}>
                {org.name} ({org.plan})
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Paket
          <select value={plan} onChange={(event) => setPlan(event.target.value)}>
            {PLANS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Berlaku (hari, kosong = selamanya)
          <input
            type="number"
            min={1}
            max={3650}
            value={expiresInDays}
            onChange={(event) => setExpiresInDays(event.target.value)}
          />
        </label>
        <label className="field">
          Maks perangkat (opsional)
          <input
            type="number"
            min={1}
            max={1000}
            value={maxDevices}
            onChange={(event) => setMaxDevices(event.target.value)}
          />
        </label>
        <button className="button" type="submit" disabled={busy || !organizationId}>
          {busy ? "Menerbitkan..." : "Terbitkan kunci"}
        </button>
      </form>

      {licenses.loading && !licenses.data ? <p className="muted">Memuat...</p> : null}
      {licenses.data ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Organisasi</th>
                <th>Paket</th>
                <th>Status</th>
                <th>Kedaluwarsa</th>
                <th>Maks perangkat</th>
                <th>Aksi</th>
              </tr>
            </thead>
            <tbody>
              {licenses.data.map((license) => (
                <tr key={license.id}>
                  <td>{license.organizationName}</td>
                  <td>{license.plan}</td>
                  <td>
                    <span className={statusClass(license.status)}>{license.status}</span>
                    <div className="muted">Dibuat {formatDate(license.createdAt)}</div>
                  </td>
                  <td className="muted">
                    {license.expiresAt
                      ? formatDate(license.expiresAt)
                      : license.trialEndsAt
                        ? `trial s/d ${formatDate(license.trialEndsAt)}`
                        : "selamanya"}
                  </td>
                  <td>{license.maxDevices}</td>
                  <td>
                    <div className="actions">
                      {license.status !== "active" ? (
                        <button
                          className="button secondary"
                          type="button"
                          onClick={() => void updateStatus(license, "active")}
                        >
                          Aktifkan
                        </button>
                      ) : null}
                      {license.status !== "suspended" && license.status !== "revoked" ? (
                        <button
                          className="button secondary"
                          type="button"
                          onClick={() => void updateStatus(license, "suspended")}
                        >
                          Tangguhkan
                        </button>
                      ) : null}
                      {license.status !== "revoked" ? (
                        <button
                          className="button danger"
                          type="button"
                          onClick={() => void updateStatus(license, "revoked")}
                        >
                          Cabut
                        </button>
                      ) : null}
                    </div>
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
