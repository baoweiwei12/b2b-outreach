import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI backend serves dist/ at / in production. In dev, Vite serves the page and
// forwards /api to a backend started with `bin/outreach serve` (port 8765).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: "http://127.0.0.1:8765", changeOrigin: true },
    },
  },
  build: { outDir: "dist", emptyOutDir: true },
});
