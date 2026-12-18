import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

const adminRoot = fileURLToPath(new URL(".", import.meta.url));
const apiTarget = process.env.VITE_DEV_API_TARGET ?? "http://127.0.0.1:8000";

function requireAdminAuthSecret(mode: string): void {
  const fileEnv = loadEnv(mode, adminRoot, "");
  const secret = (process.env.AUTH_SECRET ?? fileEnv.AUTH_SECRET ?? "").trim();
  if (!secret) {
    throw new Error(
      "AUTH_SECRET wajib diisi untuk menjalankan Admin Dashboard. " +
        "Set AUTH_SECRET di environment atau apps/admin/.env (jangan pakai secret backend).",
    );
  }
}

export default defineConfig(({ command, mode }) => {
  if (command === "serve") {
    requireAdminAuthSecret(mode);
  }
  return {
    root: adminRoot,
    plugins: [react()],
    server: {
      host: "0.0.0.0",
      port: 3001,
      strictPort: true,
      proxy: {
        "/api": {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
    preview: {
      host: "0.0.0.0",
      port: 3001,
      strictPort: true,
    },
  };
});
