import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

/**
 * The window as plain files, for a website: `npm run build:try -- --base=/open-maker/try/`. The shapes that `tools/try_out.py`
 * draws come beside it, into `shapes/`. SOURCE says where the source code of this very version lies.
 */
const SOURCE = process.env.SOURCE ?? "https://github.com/afterlight-engineering/open-maker";
const here = (file) => fileURLToPath(new URL(file, import.meta.url));
/** What asks the server in the app, and what stands here instead. */
const INSTEAD = new Map([
  ["src/api/client.ts", "src/try/client.ts"],
  ["src/parts/about.ts", "src/try/about.ts"],
  ["src/steps/said.ts", "src/try/about.ts"],
  ["src/state.ts", "src/try/client.ts"],
  ["src/tryit/Card.tsx", "src/try/Card.tsx"],
].map(([app, web]) => [here(app), here(web)]));

/** What stands there when the page doesn't come or has stopped: here nobody has a folder, and the page has another address. */
const elsewhere = (words, base) => {
  const its = words.replace('<a href="/">', `<a href="${base.replace(/(.)\/$/, "$1")}">`).replace(/Your designs are safe in their folder\.<br ?\/?>/, "");
  if (its.includes("folder.<") || (base !== "/" && its.includes('<a href="/">'))) throw new Error("The words for a page that has stopped are others now.");
  return its;
};

const withoutServer = (base = "/") => ({
  name: "without-a-server",
  enforce: "pre",
  configResolved: (config) => void (base = config.base),
  async resolveId(source, importer, options) {
    if (!importer || importer.startsWith(here("src/try/"))) return null;
    const found = await this.resolve(source, importer, { ...options, skipSelf: true });
    return found && (INSTEAD.get(found.id) ?? found);
  },
  transformIndexHtml: { order: "pre", handler: (html) => elsewhere(html.replace("/src/main.tsx", "/src/try/main.tsx").replace('<script src="/first.js"></script>', `$&<script vite-ignore src="${base}old.js"></script>`), base) },
  transform: (code, id) => (id === here("src/Guard.tsx") ? elsewhere(code, base) : null),
  generateBundle() {
    for (const file of readdirSync(here("try"))) this.emitFile({ type: "asset", fileName: file, source: readFileSync(here(`try/${file}`)) });
  },
});

export default defineConfig({
  plugins: [withoutServer(), react()],
  define: { "import.meta.env.VITE_SOURCE": JSON.stringify(SOURCE) },
  build: {
    outDir: "dist/try",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1400,
    rolldownOptions: { output: { manualChunks: (id) => (/node_modules\/(three|@react-three|three-stdlib)/.test(id) ? "three" : undefined) } },
  },
});
