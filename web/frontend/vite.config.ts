import path from "path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const BACKEND = "http://127.0.0.1:7860";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    proxy: {
      "/api": { target: BACKEND, changeOrigin: true },
      "/files": { target: BACKEND, changeOrigin: true },
      "/classic": { target: BACKEND, changeOrigin: true, ws: true },
      "/static": { target: BACKEND, changeOrigin: true },
    },
  },
});
