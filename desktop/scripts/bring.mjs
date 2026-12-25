// Puts together what the app brings along, in build.noindex/open-maker: a signed release, exactly as it lies on GitHub, and what its installer would
// fetch from the internet beside it: `uv`, Python and the libraries. These come out of the installer itself, which is run here once, in an empty
// home folder.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const DESKTOP = join(import.meta.dirname, "..");
const BUILD = join(DESKTOP, "build.noindex"); // a name that Spotlight leaves alone
const OUT = join(BUILD, "open-maker");
const { version } = JSON.parse(readFileSync(join(DESKTOP, "package.json"), "utf8"));
const SIGNED = resolve(process.env.OPEN_MAKER_SIGNED ?? join(DESKTOP, "..", "dist", version));
const run = (command, options, more = {}) => execFileSync(command, options, { stdio: ["ignore", "pipe", "inherit"], encoding: "utf8", ...more });

const LINUX = process.platform === "linux";
if (LINUX ? process.arch !== "x64" : process.platform !== "darwin" || process.arch !== "arm64") throw new Error("This is only for Macs with Apple silicon, and not under Rosetta, and for Linux on an ordinary (x64) processor. Windows has bring-windows.mjs.");
// What GitHub makes for Linux isn't signed yet, because our key isn't there: see brings_itself in install.sh.
if (!existsSync(join(SIGNED, LINUX ? "latest" : "latest.sig"))) throw new Error(`There is no signed release in ${SIGNED}. tools/release.py makes one, and OPEN_MAKER_SIGNED names another folder.`);
const says = /^version (\S+)$/m.exec(readFileSync(join(SIGNED, "latest"), "utf8"))?.[1];
if (says !== version) throw new Error(`The release is ${says}, and the app says ${version}. They have one number: tools/release.py sets both.`);

const archive = `open-maker-${version}.tar.gz`;
const inside = (name) => run("/usr/bin/tar", ["-xzOf", join(SIGNED, archive), `open-maker-${version}/${name}`], { maxBuffer: 1e8 });
const [start, lock] = [inside("start"), inside("uv.lock")];
const uv = /^UV_VERSION=(\S+)$/m.exec(start)[1];

// The same libraries give the same package, so it is made once for each `uv.lock`.
const shared = join(BUILD, `shared-${createHash("sha256").update(uv + lock).digest("hex").slice(0, 12)}.tgz`);
if (!existsSync(shared)) {
  mkdirSync(BUILD, { recursive: true });
  const home = mkdtempSync(join(tmpdir(), "open-maker-bring-"));
  try {
    console.log("Fetching Python and the libraries, about 170 MB");
    // Without the tools of whoever works here: what an ordinary computer has not, has to be in the package.
    const env = { HOME: home, PATH: "/usr/bin:/bin:/usr/sbin:/sbin", TMPDIR: tmpdir(), OPEN_MAKER_FROM: pathToFileURL(SIGNED).href };
    run("/bin/sh", [join(SIGNED, "install.sh"), "--quiet"], { env, stdio: ["ignore", "inherit", "inherit"] });
    const from = join(home, ".open-maker", "shared");
    // Nobody's name goes along: tar would write down whose files these are.
    const nobody = LINUX ? ["--owner", "0", "--group", "0", "--numeric-owner"] : ["--uid", "0", "--gid", "0", "--uname", "", "--gname", ""];
    run("/usr/bin/tar", ["-czf", `${shared}.new`, ...nobody, "--exclude", "builds-v0", "--exclude", "interpreter-v4", "-C", from, `uv-${uv}`, "python", "cache"]);
    renameSync(`${shared}.new`, shared);
  } finally {
    rmSync(home, { recursive: true, force: true });
  }
}

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
for (const one of ["install.sh", "latest", "latest.sig", archive]) if (one !== "latest.sig" || existsSync(join(SIGNED, one))) copyFileSync(join(SIGNED, one), join(OUT, one));
copyFileSync(shared, join(OUT, "shared.tgz"));
writeFileSync(join(OUT, "uv"), `${uv}\n`);
for (const one of ["LICENSE", "PERMISSIONS.md", "THIRD_PARTY.md"]) writeFileSync(join(OUT, one), inside(one));
run("/usr/bin/tar", ["-xzf", join(SIGNED, archive), "-C", OUT, "--strip-components", "1", `open-maker-${version}/third_party`]); // the licences of everything that is in here
const size = readdirSync(OUT).reduce((all, one) => all + statSync(join(OUT, one)).size, 0);
console.log(`Open Maker ${version} is in build.noindex/open-maker: ${Math.round(size / 1e6)} MB`);
