import { realpathSync } from "node:fs";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The build goes straight into the Python package, so running Zubda never needs Node.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../backend/zubda/static", emptyOutDir: true, assetsInlineLimit: 0 },
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
    fs: { allow: [".", realpathSync(new URL("./node_modules", import.meta.url))] },
  },
});
