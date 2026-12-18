/// <reference types="vitest/config" />
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Production assets are served by the Python application (`ctf-phantom studio`).
const outDir = fileURLToPath(new URL("../src/ctf_phantom/studio/web", import.meta.url));
const apiTarget = process.env.STUDIO_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  // assetsInlineLimit 0: no data: URIs, so the strict CSP (font-src 'self') holds.
  build: { outDir, emptyOutDir: true, sourcemap: false, chunkSizeWarningLimit: 900, assetsInlineLimit: 0 },
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy: { "/api": { target: apiTarget, changeOrigin: false } } },
  preview: { host: "127.0.0.1" },
  test: {
    environment: "jsdom",
    globals: false,
    setupFiles: ["./tests/unit/setup.ts"],
    include: ["tests/unit/**/*.test.{ts,tsx}"],
    css: false,
  },
});
