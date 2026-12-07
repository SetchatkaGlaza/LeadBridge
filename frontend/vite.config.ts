import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Сборка кладётся прямо в бэкенд: FastAPI отдаёт её как статику (/, /demo, /avito, /bitrix, /admin).
// В режиме разработки (npm run dev) запросы к API проксируются на uvicorn :8050.
const backend = process.env.LEADBRIDGE_API ?? "http://127.0.0.1:8050";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "../backend/app/web",
    emptyOutDir: true,
    chunkSizeWarningLimit: 900,
  },
  server: {
    host: "0.0.0.0",
    port: 5173,
    allowedHosts: true,
    proxy: {
      "/api": backend,
      "/emulator": backend,
      "/docs": backend,
      "/openapi.json": backend,
    },
  },
  test: {
    include: ["src/**/*.test.ts"],
  },
} as any);
