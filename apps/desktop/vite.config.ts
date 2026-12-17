import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// envDir points to the monorepo root so VITE_DESKTOP_API_BASE_URL comes from the root .env.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  envDir: "../..",
  clearScreen: false,
  server: {
    host: "127.0.0.1",
    port: 1420,
    strictPort: true,
  },
  preview: {
    host: "127.0.0.1",
    port: 1420,
    strictPort: true,
  },
});
