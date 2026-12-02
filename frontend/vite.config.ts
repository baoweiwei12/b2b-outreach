import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The built page ships inside the skill (skills/b2b-outreach/web), where the FastAPI backend
// serves it, so people who install the skill need no Node. In dev, Vite serves the page and
// forwards /api to a backend started with `skills/b2b-outreach/scripts/outreach serve` (port 8765).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: "http://127.0.0.1:8765", changeOrigin: true },
    },
  },
  build: { outDir: "../skills/b2b-outreach/web", emptyOutDir: true },
});
