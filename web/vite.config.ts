import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev me /api/* ko FastAPI (port 8000) pe proxy karte hain — CORS ki tension nahi
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.VITE_API_TARGET || "http://localhost:8000", changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") } },
  },
});
