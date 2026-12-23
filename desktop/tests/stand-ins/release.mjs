// We, as in tests/test_updates.py: a key, and versions that are released one after the other, small enough to install in a moment. The installer
// is the real one, with our key for this test in it. What an app brings along is made here as well.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const ROOT = join(import.meta.dirname, "..", "..", "..");
const sum = (file) => createHash("sha256").update(readFileSync(file)).digest("hex");
export const UV = "0.0.1";

/** As the real one is: `--prepare` needs `uv`, which the app has to have brought, because there is no internet in these tests. */
const START = `#!/bin/sh
UV_VERSION=${UV}
here=$(cd "$(dirname "$0")" && pwd -P)
"$OPEN_MAKER_SHARED/uv-${UV}/uv" || { echo "Open Maker needs the internet once, and can't reach it right now." >&2; exit 1; }
case "\${1:-}" in
  --prepare)
    echo "\${UV_OFFLINE:-0}" >> "$here/prepared"
    if [ -e "$here/long" ]; then sleep 4; fi
    if [ -e "$here/missing" ] && [ "\${UV_OFFLINE:-}" = 1 ]; then echo "error: a library is not there" >&2; exit 1; fi
    exit 0 ;;
  --try) if [ -e "$here/broken" ]; then echo "It can't draw." >&2; exit 1; fi; exit 0 ;;
esac
exec "${process.execPath}" "$here/server.mjs" "$@"
`;

export class Ours {
  constructor(folder) {
    this.folder = folder;
    this.count = 0;
    mkdirSync(folder, { recursive: true });
    this.key = this.newKey("key");
  }

  newKey(name) {
    const key = join(this.folder, name);
    execFileSync("/usr/bin/ssh-keygen", ["-q", "-t", "ed25519", "-N", "", "-C", "ours", "-f", key]);
    return key;
  }

  get signer() {
    const [kind, letters] = readFileSync(`${this.key}.pub`, "utf8").split(" ");
    return `open-maker ${kind} ${letters}`;
  }

  /** `is`: "broken" fails in the trial, "ends" ends at once when it is started, "too-new" speaks another language, "slow" takes a while to start and "long" to install, "missing" needs something that the app doesn't bring, "taken" finds its port
   * taken, and "hangs" is never heard of again. */
  release(version, { is = "", key = this.key, window = 0, apps = [] } = {}) {
    this.count += 1;
    const out = join(this.folder, `release-${this.count}`);
    const code = join(this.folder, `code-${this.count}`, `open-maker-${version}`);
    mkdirSync(out, { recursive: true });
    mkdirSync(code, { recursive: true });
    const installer = readFileSync(join(ROOT, "install.sh"), "utf8").replace(/^ {2}signed_by=.*$/m, `  signed_by='${this.signer}'`);
    writeFileSync(join(code, "install.sh"), installer);
    writeFileSync(join(code, "start"), START);
    chmodSync(join(code, "start"), 0o755);
    writeFileSync(join(code, "VERSION"), version);
    if (is) writeFileSync(join(code, is), "");
    copyFileSync(join(import.meta.dirname, "server.mjs"), join(code, "server.mjs"));
    const archive = join(out, `open-maker-${version}.tar.gz`);
    execFileSync("/usr/bin/tar", ["-czf", archive, "-C", join(code, ".."), `open-maker-${version}`]);
    writeFileSync(join(out, "install.sh"), installer);
    for (const app of apps) copyFileSync(app, join(out, app.split("/").at(-1)));
    const named = [archive, join(out, "install.sh"), ...apps].map((file) => `file ${sum(file)} ${file.split("/").at(-1)}`);
    const list = [`version ${version}`, `number ${2_000_000_000 + this.count}`, `sha256 ${sum(archive)}`, ...(window ? [`window ${window}`] : []), ...named, "what Something new"];
    writeFileSync(join(out, "latest"), `${list.join("\n")}\n`);
    execFileSync("/usr/bin/ssh-keygen", ["-q", "-Y", "sign", "-f", key, "-n", "open-maker-release", join(out, "latest")], { stdio: "ignore" });
    return { version, number: 2_000_000_000 + this.count, folder: out, url: pathToFileURL(out).href };
  }

  /** What lies in an app: a release, and beside it what its installer would fetch. */
  app(release) {
    const inside = join(this.folder, `app ${this.count}`, "open-maker"); // with a space, like "Open Maker.app"
    const shared = join(this.folder, `shared-${this.count}`);
    mkdirSync(inside, { recursive: true });
    mkdirSync(join(shared, `uv-${UV}`), { recursive: true });
    writeFileSync(join(shared, `uv-${UV}`, "uv"), "#!/bin/sh\nexit 0\n");
    chmodSync(join(shared, `uv-${UV}`, "uv"), 0o755);
    for (const one of ["install.sh", "latest", "latest.sig", `open-maker-${release.version}.tar.gz`]) copyFileSync(join(release.folder, one), join(inside, one));
    writeFileSync(join(inside, "uv"), `${UV}\n`);
    execFileSync("/usr/bin/tar", ["-czf", join(inside, "shared.tgz"), "-C", shared, `uv-${UV}`]);
    return inside;
  }
}

/** Somebody with an empty home folder, who may use the Terminal, too. */
export class Person {
  constructor(home, release) {
    this.home = home;
    this.folder = join(home, ".open-maker");
    mkdirSync(home, { recursive: true });
    if (release) this.installs(release);
  }

  /** With a `uv` of their own, as many have who use the Terminal: then none lies in the shared folder. */
  installs(release) {
    const own = join(this.home, "own");
    mkdirSync(join(own, `uv-${UV}`), { recursive: true });
    writeFileSync(join(own, `uv-${UV}`, "uv"), "#!/bin/sh\nexit 0\n");
    chmodSync(join(own, `uv-${UV}`, "uv"), 0o755);
    const script = readFileSync(join(release.folder, "install.sh"), "utf8").replace('export OPEN_MAKER_SHARED="$home/shared"', `export OPEN_MAKER_SHARED="${own}"`);
    return this.#run("/bin/sh", ["-c", script, "install.sh", "--quiet"], { OPEN_MAKER_FROM: release.url });
  }

  types(...words) {
    return this.#run(join(this.folder, "open-maker"), words, {});
  }

  #run(command, words, more) {
    return execFileSync(command, words, { env: { HOME: this.home, PATH: "/usr/bin:/bin", ...more }, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], timeout: 60_000 });
  }

  /** The version that starts next. */
  get uses() {
    return readFileSync(join(this.folder, "current", "VERSION"), "utf8");
  }

  /** Whether it was put in place without the internet, once for each attempt. */
  get prepared() {
    return readFileSync(join(this.folder, "current", "prepared"), "utf8").trim();
  }

  get trial() {
    return readFileSync(join(this.folder, "on-trial"), "utf8").trim();
  }
}
