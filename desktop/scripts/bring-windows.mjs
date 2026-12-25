// The same as bring.mjs, for Windows: what the app brings along, in build.noindex/open-maker. There is no installer of Open Maker's own on
// Windows yet, so this is Open Maker ready to run, and a new version comes with a new app:
//
//     python/   the Python that `uv` brings, with the libraries inside, each compared with its checksum in uv.lock
//     app/      Open Maker itself: the files of this folder that git knows
//
// With `--release <folder>`, or OPEN_MAKER_RELEASE for `npm run win`, it is a release instead, as somebody fetched it from GitHub into that folder: `latest`, `latest.sig` and the version
// that they name. Only an app with a release inside looks for new versions, because only a release has a number.
//
// Python and the libraries lie apart from Open Maker, because the locked box may read those and nothing else (engine/box_windows.py).
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

const DESKTOP = join(import.meta.dirname, "..");
const ROOT = join(DESKTOP, "..");
const BUILD = join(DESKTOP, "build.noindex");
const OUT = join(BUILD, "open-maker");
const run = (command, options, more = {}) => execFileSync(command, options, { cwd: ROOT, stdio: ["ignore", "pipe", "inherit"], encoding: "utf8", maxBuffer: 1e8, ...more });

if (process.platform !== "win32" || process.arch !== "x64") throw new Error("This is only for Windows on an ordinary (x64) processor.");
const { version } = JSON.parse(readFileSync(join(DESKTOP, "package.json"), "utf8"));
const says = /^__version__ = "([^"]+)"$/m.exec(readFileSync(join(ROOT, "open_maker", "__init__.py"), "utf8"))?.[1];
if (says !== version) throw new Error(`Open Maker is ${says}, and the app says ${version}. They have one number.`);

/** A release, unpacked. Its libraries have to be those of this folder, which the app is made from. */
function signed(folder) {
  const [list, held] = [readFileSync(join(folder, "latest"), "utf8"), join(BUILD, "release")];
  const signer = /^ {2}signed_by='([^']+)'$/m.exec(readFileSync(join(ROOT, "install.sh"), "utf8"))?.[1];
  rmSync(held, { recursive: true, force: true });
  mkdirSync(held, { recursive: true });
  writeFileSync(join(BUILD, "signers"), `${signer}\n`);
  // One that GitHub has just made isn't signed yet. Whoever could change its list could change the app around it as well.
  if (existsSync(join(folder, "latest.sig"))) run(join(process.env.SystemRoot, "System32", "OpenSSH", "ssh-keygen.exe"), ["-Y", "verify", "-f", join(BUILD, "signers"), "-I", "open-maker", "-n", "open-maker-release", "-s", join(folder, "latest.sig")], { input: list, stdio: ["pipe", "pipe", "inherit"] });
  const [version, checksum] = ["version", "sha256"].map((name) => new RegExp(`^${name} (\\S+)$`, "m").exec(list)?.[1]);
  const packed = readFileSync(join(folder, `open-maker-${version}.tar.gz`));
  if (createHash("sha256").update(packed).digest("hex") !== checksum) throw new Error(`This is not the version ${version} that its list names.`);
  run(join(process.env.SystemRoot, "System32", "tar.exe"), ["-xzf", "-", "-C", held, "--strip-components", "1"], { input: packed, stdio: ["pipe", "pipe", "inherit"] });
  for (const one of ["uv.lock", ".python-version"]) if (readFileSync(join(held, one), "utf8") !== readFileSync(join(ROOT, one), "utf8")) throw new Error(`Version ${version} has other libraries than this folder.`);
  return { list, from: held, version };
}

const at = process.argv.indexOf("--release");
const where = at > 0 ? process.argv[at + 1] : process.env.OPEN_MAKER_RELEASE;
const release = where ? signed(resolve(where)) : null;
if (!release && process.env.OPEN_MAKER_PREVIEW !== "1") throw new Error("Without a release inside, the app would never look for a new version. Name one in OPEN_MAKER_RELEASE (`python tools/release.py --code <folder>` makes it), or say OPEN_MAKER_PREVIEW=1 for an app that is only for you.");
if (release && release.version !== version) throw new Error(`The release is ${release.version}, and the app says ${version}. They have one number.`);

// The same libraries give the same Python, so it is made once for each `uv.lock`.
const wanted = [".python-version", "uv.lock", "pyproject.toml"].map((name) => readFileSync(join(ROOT, name), "utf8")).join("\n");
const ready = join(BUILD, `python-${createHash("sha256").update(wanted + readFileSync(import.meta.filename, "utf8") + readFileSync(join(import.meta.dirname, "one-file.py"), "utf8")).digest("hex").slice(0, 12)}`);
if (!existsSync(ready)) {
  const [making, fetched] = [`${ready}.new`, join(BUILD, "fetched")];
  for (const one of [making, fetched]) rmSync(one, { recursive: true, force: true });
  mkdirSync(BUILD, { recursive: true });
  console.log("Fetching Python and the libraries, about 170 MB");
  const env = { ...process.env, UV_PYTHON_INSTALL_DIR: fetched, UV_LINK_MODE: "copy" };
  run("uv", ["python", "install", "--no-bin", "--no-registry", readFileSync(join(ROOT, ".python-version"), "utf8").trim()], { env });
  const python = readdirSync(fetched, { withFileTypes: true }).find((one) => one.isDirectory() && existsSync(join(fetched, one.name, "python.exe")) && /^cpython-\d+\.\d+\.\d+/.test(one.name));
  if (!python) throw new Error("uv brought no Python.");
  renameSync(join(fetched, python.name), making);
  rmSync(join(making, "Lib", "EXTERNALLY-MANAGED"), { force: true });
  const list = join(BUILD, "libraries.txt");
  writeFileSync(list, run("uv", ["export", "--frozen", "--no-emit-project", "--no-default-groups", "--quiet"]));
  run("uv", ["pip", "install", "--quiet", "--python", join(making, "python.exe"), "--require-hashes", "--no-deps", "-r", list], { env, stdio: "inherit" });
  // Nobody needs these to draw: pip itself, windows of Python's own, and what is only there to build other programs.
  for (const one of ["include", "libs", "tcl", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/ensurepip", "Lib/site-packages/pip", "Scripts"]) rmSync(join(making, one), { recursive: true, force: true });
  // Windows looks through every file that is installed, so 25,000 of them took eight minutes. The tests of the libraries and what only an
  // editor reads stay here, and the large ones that are nothing but Python go into one file, which Python reads as it is.
  const libraries = join(making, "Lib", "site-packages");
  for (const one of readdirSync(libraries, { withFileTypes: true, recursive: true })) {
    const path = join(one.parentPath, one.name);
    if (one.isDirectory() ? one.name === "tests" && /[\\/](numpy|scipy|sympy|mpmath|fontTools)[\\/]/.test(path) : /\.(pyi|a|lib|f90)$/.test(one.name)) rmSync(path, { recursive: true, force: true });
  }
  run(join(making, "python.exe"), ["-I", join(import.meta.dirname, "one-file.py"), libraries, "IPython", "anthropic", "jedi", "mpmath", "parso", "prompt_toolkit", "pygments", "sympy"], { stdio: "inherit" });
  // Where that file and Open Maker lie, seen from there. Python reads this at each start, wherever somebody has installed it.
  writeFileSync(join(libraries, "open-maker.pth"), "libraries.zip\nimport open_maker_where; open_maker_where.choose()\n");
  rmSync(fetched, { recursive: true, force: true });
  renameSync(making, ready);
}

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
cpSync(ready, join(OUT, "python"), { recursive: true });
cpSync(join(DESKTOP, "windows", "open_maker_where.py"), join(OUT, "python", "Lib", "site-packages", "open_maker_where.py"));
const from = release?.from ?? ROOT;
if (release) cpSync(join(from, "open_maker"), join(OUT, "app", "open_maker"), { recursive: true });
else
  for (const file of run("git", ["ls-files", "-z", "open_maker"]).split("\0").filter(Boolean)) {
    mkdirSync(dirname(join(OUT, "app", file)), { recursive: true });
    cpSync(join(ROOT, file), join(OUT, "app", file));
  }
for (const one of ["LICENSE", "PERMISSIONS.md", "THIRD_PARTY.md", "third_party"]) cpSync(join(from, one), join(OUT, one), { recursive: true });

if (release) {
  writeFileSync(join(OUT, "app", ".release"), release.list);
  for (const one of ["install.sh", "uv.lock", ".python-version"]) cpSync(join(release.from, one), join(OUT, "app", one));
}

const python = join(OUT, "python", "python.exe");
// The box may not store what Python compiles, so it is compiled here, once. By what is in a file and not by its time, which an installer changes.
run(python, ["-I", "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", join(OUT, "python", "Lib"), join(OUT, "app")]);
if (run(python, ["-I", "-m", "open_maker", "--version"], { cwd: BUILD }).trim() !== version) throw new Error("What was put together is not this Open Maker.");
console.log(`Open Maker ${version} is in build.noindex/open-maker`);
