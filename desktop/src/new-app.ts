import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { accessSync, constants, createWriteStream, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { Readable, Transform } from "node:stream";
import { pipeline } from "node:stream/promises";
import { setTimeout as wait } from "node:timers/promises";

// Open Maker brings its own new versions (`Installed`). This here is only about the window around it, which changes seldom. Then the app
// fetches a new app, looks whether it is ours and whether it starts here, and lets it take its own place when it ends.
//
// Electron has an updater of its own. It takes only apps with Apple's signature, which ours doesn't have.

export const NAME = "Open Maker.app";
const ID = "engineering.afterlight.openmaker";
/** Where one gets it by hand. */
export const PAGE = "https://github.com/afterlight-engineering/open-maker/releases/latest";

export interface NewApp {
  version: string;
  /** The number of the window. It goes up when the window changes, and not with each version of Open Maker. */
  window: number;
  file: string;
  sha256: string;
}

export type Get = (url: string) => Promise<Response>;

/** Who signs, and where the list lies: both stand in the installer that the app brings along. */
export function ours(installer: string): { signer: string; from: string } | null {
  const signer = /^ {2}signed_by='([^']+)'$/m.exec(installer)?.[1];
  const from = /^ {2}from="\$\{OPEN_MAKER_FROM:-([^}]+)\}"$/m.exec(installer)?.[1];
  return signer && from ? { signer, from } : null;
}

/** The app that the list names for this kind of Mac, or null when it names none. */
export function newestApp(list: string, arch: string): NewApp | null {
  const version = /^version ([0-9][0-9a-z.]{0,30})$/m.exec(list)?.[1];
  const window = Number(/^window (\d{1,6})$/m.exec(list)?.[1]);
  const file = `Open-Maker-${version}-mac-${arch}.dmg`;
  const sha256 = list.split("\n").map((line) => /^file ([0-9a-f]{64}) (\S+)$/.exec(line)).find((found) => found?.[2] === file)?.[1];
  return version && window && sha256 ? { version, window, file, sha256 } : null;
}

/** Fetches the list and believes it only when we signed it. */
export async function look(get: Get, from: string, signer: string, arch: string): Promise<NewApp | null> {
  const [list, signature] = await Promise.all(["latest", "latest.sig"].map(async (name) => Buffer.from(await (await fetched(get, `${from}/${name}`)).arrayBuffer())));
  const held = mkdtempSync(join(tmpdir(), "open-maker-"));
  try {
    writeFileSync(join(held, "signers"), `${signer}\n`);
    writeFileSync(join(held, "latest.sig"), signature!);
    await run("/usr/bin/ssh-keygen", ["-Y", "verify", "-f", join(held, "signers"), "-I", "open-maker", "-n", "open-maker-release", "-s", join(held, "latest.sig")], { input: list! }).catch(() => {
      throw new Error("What lies there is not a list that we signed.");
    });
  } finally {
    rmSync(held, { recursive: true, force: true });
  }
  return newestApp(list!.toString("utf8"), arch);
}

/** Fetches the new app into `folder`, and gives back where it lies once it has started here for a trial. */
export async function bring(get: Get, from: string, app: NewApp, folder: string, progress: (part: number) => void): Promise<string> {
  await letGo(folder); // of an attempt that broke off
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true, mode: 0o700 });
  const [image, inside, place] = [join(folder, app.file), join(folder, "image"), join(folder, "new", NAME)];
  const answer = await fetched(get, `${from}/${app.file}`);
  const [all, sum] = [Number(answer.headers.get("content-length")), createHash("sha256")];
  let came = 0;
  await pipeline(
    Readable.fromWeb(answer.body as Parameters<typeof Readable.fromWeb>[0]),
    new Transform({
      transform(piece: Buffer, _kind, next) {
        sum.update(piece);
        came += piece.length;
        if (all) progress(came / all);
        next(null, piece);
      },
    }),
    createWriteStream(image),
  );
  if (sum.digest("hex") !== app.sha256) throw new Error("What was fetched is not the app that our list names.");
  mkdirSync(inside);
  await run("/usr/bin/hdiutil", ["attach", "-quiet", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", inside, image]);
  try {
    mkdirSync(dirname(place));
    await run("/bin/cp", ["-R", join(inside, NAME), place]);
  } finally {
    await letGo(folder);
  }
  rmSync(image, { force: true });
  await run("/usr/bin/codesign", ["--verify", "--deep", "--strict", place]);
  const says = async (what: string) => (await run("/usr/bin/plutil", ["-extract", what, "raw", "-o", "-", join(place, "Contents", "Info.plist")])).trim();
  if ((await says("CFBundleIdentifier")) !== ID || (await says("CFBundleShortVersionString")) !== app.version) throw new Error("What was fetched is another app.");
  await run(program(place), [], { env: { ...process.env, OPEN_MAKER_ONLY_TRY: "1" }, patience: 90_000 }).catch((error: unknown) => {
    throw new Error("The new app does not start on this Mac.", { cause: error });
  });
  return place;
}

/** Closes the images that lie in this folder, or are open in it. While something still looks at one, such as a virus scanner, that takes more than one try. */
async function letGo(folder: string) {
  const short = (text: string) => text.replaceAll("/private/", "/");
  for (let time = 0; time < 5; time += 1) {
    if (time) await wait(1000);
    const images = (await run("/usr/bin/hdiutil", ["info"]).catch(() => "")).split(/^=+$/m);
    const open = images.filter((one) => short(one).includes(`${short(folder)}/`));
    if (!open.length) return;
    for (const one of open) {
      const disk = /^\/dev\/disk\d+/m.exec(one)?.[0];
      if (disk) await run("/usr/bin/hdiutil", ["detach", "-quiet", "-force", disk]).catch(() => undefined);
    }
  }
}

export const program = (app: string) => join(app, "Contents", "MacOS", "Open Maker");

/** The folder of the app that this program is in, or null while one works on it. */
export function itself(exe: string): string | null {
  const app = dirname(dirname(dirname(exe)));
  return app.endsWith(".app") ? app : null;
}

const BY_HAND = "Download the new one, and put it where this one is.";
const TO_APPLICATIONS = "Download the new one, and drag it into Applications. From there it brings the next ones by itself.";
export const REFUSED = `macOS doesn’t let this app put a new one in its place. You can allow it in System Settings, Privacy & Security, App Management, and then look for the new app in the menu. Or do it by hand: ${BY_HAND}`;

/** Why the app can't take its own place, and what to do then, or "" when it can. `folder`: where the new one lies until then. */
export function hindered(app: string, folder: string): string {
  if (app.includes("/AppTranslocation/")) return `This one was never moved out of the downloads. ${TO_APPLICATIONS}`;
  if (app.startsWith("/Volumes/") && !writable(dirname(app))) return `This one runs from its disk image. ${TO_APPLICATIONS}`;
  if (!writable(dirname(app)) || !writable(app)) return `This one lies in a folder that only an administrator may change. ${BY_HAND}`;
  // From one disk to another it would be copied, and a copy can break off in the middle. On the same disk it only gets another place.
  return statSync(app).dev === statSync(folder).dev ? "" : `This one lies on another disk than your home folder. ${BY_HAND}`;
}

function writable(folder: string) {
  try {
    accessSync(folder, constants.W_OK);
    return true;
  } catch {
    return false;
  }
}

/**
 * What happens once the app has ended. It moves and deletes nothing: the old one lies in `$4` until the new one has started.
 * When nobody starts the new one at once, it is tried once more at its place.
 * `$1` the app that ends, `$2` its place, `$3` the new one, `$4` where the old one goes, `$5` "open", "run" or "", `$6` where it says how it
 * went, `$7` what the new one writes when it runs.
 */
const SWAP = `
start() { case "$1" in open) /usr/bin/open "$2" ;; run) "$2/Contents/MacOS/Open Maker" >/dev/null 2>&1 & esac; }
while kill -0 "$1" 2>/dev/null; do sleep 0.2; done
if ! mv "$2" "$4"; then echo refused > "$6"; start "$5" "$2"; exit; fi
if ! mv "$3" "$2"; then mv "$4" "$2"; echo refused > "$6"; start "$5" "$2"; exit; fi
echo swapped > "$6"
if [ -z "$5" ]; then
  OPEN_MAKER_ONLY_TRY=1 "$2/Contents/MacOS/Open Maker" >/dev/null 2>&1 & trial=$!
  for _ in $(seq "\${OPEN_MAKER_WAITS:-120}"); do kill -0 "$trial" 2>/dev/null || break; sleep 0.5; done
  kill -9 "$trial" 2>/dev/null
  wait "$trial" || { mv "$2" "$3" && mv "$4" "$2" && echo back > "$6"; }
  exit
fi
start "$5" "$2"
for _ in $(seq "\${OPEN_MAKER_WAITS:-120}"); do [ -s "$7" ] && exit; sleep 0.5; done
pgrep -f "$2/Contents/MacOS/" >/dev/null && exit
mv "$2" "$3" && mv "$4" "$2" && echo back > "$6"
start "$5" "$2"
`;

export function swapWhenEnded(app: string, place: string, folder: string, then: "open" | "run" | "") {
  const [before, says, runs] = [join(folder, "before"), join(folder, "says"), join(folder, "runs")];
  mkdirSync(before, { recursive: true });
  for (const one of [says, runs]) rmSync(one, { force: true });
  spawn("/bin/sh", ["-c", SWAP, "swap", String(process.pid), app, place, join(before, NAME), then, says, runs], { detached: true, stdio: "ignore" }).unref();
}

/** After a swap: the new one says that it runs, and how it went. What is left of the swap goes. */
export function afterSwap(folder: string): "swapped" | "refused" | "back" | null {
  if (!existsSync(join(folder, "says"))) return null;
  const said = readFileSync(join(folder, "says"), "utf8").trim();
  writeFileSync(join(folder, "runs"), "yes\n");
  return said === "swapped" || said === "back" ? said : "refused";
}

async function fetched(get: Get, url: string) {
  const answer = await get(url);
  if (!answer.ok || !answer.body) throw new Error("It could not be fetched. Are you online?");
  return answer;
}

function run(command: string, options: string[], { input, env, patience = 10 * 60_000 }: { input?: Buffer; env?: NodeJS.ProcessEnv; patience?: number } = {}): Promise<string> {
  return new Promise((done, fail) => {
    const running = spawn(command, options, { env: env ?? process.env, stdio: ["pipe", "pipe", "pipe"], timeout: patience, killSignal: "SIGKILL" });
    let [out, wrong] = ["", ""];
    running.stdout.on("data", (piece: Buffer) => (out += piece.toString()));
    running.stderr.on("data", (piece: Buffer) => (wrong += piece.toString()));
    running.stdin.on("error", () => undefined).end(input);
    running.once("error", fail);
    running.once("close", (code) => (code === 0 ? done(out) : fail(new Error(wrong.trim() || `${command} did not work.`))));
  });
}
