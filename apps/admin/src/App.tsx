import { useState } from "react";

import { adminFetch } from "./api";
import { AuditTab } from "./components/AuditTab";
import { DevicesTab } from "./components/DevicesTab";
import { LicensesTab } from "./components/LicensesTab";
import { LoginView } from "./components/LoginView";
import { OrganizationsTab } from "./components/OrganizationsTab";
import { OverviewTab } from "./components/OverviewTab";
import { UsersTab } from "./components/UsersTab";
import type { LoginResult } from "./types";

const TOKEN_KEY = "satset.adminToken";
const USER_KEY = "satset.adminUser";

type TabId = "overview" | "organizations" | "licenses" | "users" | "devices" | "audit";

const TABS: Array<{ id: TabId; label: string }> = [
  { id: "overview", label: "Ringkasan" },
  { id: "organizations", label: "Organisasi" },
  { id: "licenses", label: "Lisensi" },
  { id: "users", label: "Pengguna" },
  { id: "devices", label: "Perangkat" },
  { id: "audit", label: "Audit log" },
];

function loadStoredUser(): LoginResult["user"] | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as LoginResult["user"]) : null;
  } catch {
    return null;
  }
}

export default function App() {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<LoginResult["user"] | null>(loadStoredUser);
  const [tab, setTab] = useState<TabId>("overview");

  function handleLogin(result: LoginResult) {
    localStorage.setItem(TOKEN_KEY, result.token);
    localStorage.setItem(USER_KEY, JSON.stringify(result.user));
    setToken(result.token);
    setUser(result.user);
    setTab("overview");
  }

  async function handleLogout() {
    try {
      if (token) {
        await adminFetch<unknown>("/auth/logout", token, { method: "POST" });
      }
    } catch {
      // The local session is still cleared when the server cannot be reached.
    }
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setToken(null);
    setUser(null);
  }

  if (!token) {
    return <LoginView onLogin={handleLogin} />;
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <h1>Admin Dashboard</h1>
          <p>ULTIMATE AUTO VIDEO STUDIO · {user ? user.email : "superadmin"}</p>
        </div>
        <button className="button secondary" type="button" onClick={() => void handleLogout()}>
          Keluar
        </button>
      </header>
      <nav className="tabs">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={tab === item.id ? "tab active" : "tab"}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>
      {tab === "overview" ? <OverviewTab token={token} /> : null}
      {tab === "organizations" ? <OrganizationsTab token={token} /> : null}
      {tab === "licenses" ? <LicensesTab token={token} /> : null}
      {tab === "users" ? <UsersTab token={token} /> : null}
      {tab === "devices" ? <DevicesTab token={token} /> : null}
      {tab === "audit" ? <AuditTab token={token} /> : null}
    </div>
  );
}
