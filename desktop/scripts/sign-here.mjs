// Signs the app "ad hoc", without Apple: macOS starts no program on Apple silicon without a signature that fits. It says that nothing in the app
// was changed since, but not who made it. So a Mac that has downloaded it asks its owner first. That it is ours says our signed list.
import { execFileSync } from "node:child_process";
import { readdirSync } from "node:fs";
import { join } from "node:path";

const app = join(import.meta.dirname, "..", "release.noindex", "mac-arm64", "Open Maker.app");
const inside = join(app, "Contents", "Frameworks");
const sign = (path) => execFileSync("/usr/bin/codesign", ["--force", "--sign", "-", path], { stdio: ["ignore", "inherit", "pipe"] });
for (const one of readdirSync(inside)) sign(join(inside, one));
sign(app);
execFileSync("/usr/bin/codesign", ["--verify", "--deep", "--strict", app], { stdio: "inherit" });
console.log(`Ready: ${app}`);
