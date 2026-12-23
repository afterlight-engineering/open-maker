// The disk image that people download: the app, and the folder it is dragged into. From there it can bring itself up to date later, and not from
// the folder of the downloads. The app itself fetches the same image for that.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, symlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const DESKTOP = join(import.meta.dirname, "..");
const { version } = JSON.parse(readFileSync(join(DESKTOP, "package.json"), "utf8"));
const out = resolve(process.env.OPEN_MAKER_IMAGE_IN ?? join(DESKTOP, "release.noindex"));
const file = join(out, `Open-Maker-${version}-mac-${process.arch}.dmg`);
const held = mkdtempSync(join(tmpdir(), "open-maker-image-"));
try {
  mkdirSync(out, { recursive: true });
  execFileSync("/bin/cp", ["-Rc", join(DESKTOP, "release.noindex", `mac-${process.arch}`, "Open Maker.app"), held]);
  symlinkSync("/Applications", join(held, "Applications"));
  execFileSync("/usr/bin/hdiutil", ["create", "-quiet", "-ov", "-srcfolder", held, "-volname", "Open Maker", "-format", "ULFO", file], { stdio: ["ignore", "inherit", "inherit"] });
} finally {
  rmSync(held, { recursive: true, force: true });
}
console.log(`Ready: ${file}, ${Math.round(statSync(file).size / 1e6)} MB`);
