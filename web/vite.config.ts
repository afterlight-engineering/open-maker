import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const HOST = "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  // For work on the page: start Open Maker, then `npm run dev`. Open Maker only answers requests that come from itself.
  // Some tests read our list of plugins, which lies beside the page.
  server: { port: 5173, strictPort: true, fs: { allow: [".", "../open_maker/marketplace"] }, proxy: { "/api": { target: HOST, changeOrigin: true, headers: { origin: HOST, "sec-fetch-site": "same-origin" } } } },
  // What a script or a stylesheet of ours loads lies beside it, whatever address the page stands below (src/lib/below.ts).
  experimental: { renderBuiltUrl: (_, { hostType }) => (hostType === "html" ? undefined : { relative: true }) },
  build: {
    outDir: "../open_maker/page",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1400,
    rolldownOptions: { output: { manualChunks: (id: string) => (/node_modules\/(three|@react-three|three-stdlib)/.test(id) ? "three" : undefined) } },
  },
  test: { environment: "jsdom", globals: true, setupFiles: ["src/test/setup.ts"], include: ["src/**/*.test.{ts,tsx}"], css: { include: [/sizes\.css/, /\?raw/] } }, // some tests read our stylesheets
});
