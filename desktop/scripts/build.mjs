// Puts the window's own program together in dist/.
import { cpSync, readFileSync, rmSync } from "node:fs";
import { build } from "esbuild";

// Only what goes out has a number. Everything else is a preview, and says of which day.
const preview = process.env.OPEN_MAKER_RELEASE ? "" : new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" }).format(new Date());

rmSync("dist", { recursive: true, force: true });
await build({ entryPoints: ["src/main.ts"], bundle: true, outdir: "dist", platform: "node", format: "esm", target: "node24", external: ["electron"], define: { PREVIEW: JSON.stringify(preview), WINDOW: JSON.stringify(JSON.parse(readFileSync("package.json", "utf8")).window) }, logLevel: "warning", legalComments: "none" });
cpSync("src/start.html", "dist/start.html");
