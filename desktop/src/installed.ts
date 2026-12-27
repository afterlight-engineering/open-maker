import { spawn, type ChildProcess } from "node:child_process";
import { appendFileSync, createReadStream, existsSync, mkdirSync, readFileSync, rmdirSync, statfsSync, statSync, writeFileSync } from "node:fs";
import { uptime } from "node:os";
import { dirname, join } from "node:path";
import { setTimeout as wait } from "node:timers/promises";
import { pathToFileURL } from "node:url";

/** What Open Maker takes with its libraries. */
const ROOM = 2_000_000_000;
/** Somebody may be installing it in the Terminal at the same moment. */
const PATIENCE = 10 * 60_000;
/** Without what the person has added: with a `uv` of their own the installer would not look at what the app brings along. */
const PATH = "/usr/bin:/bin:/usr/sbin:/sbin";

/** A version, as the signed list names it. Of two, the one with the higher number is newer. */
export interface Release {
  version: string;
  number: number;
}

export function release(list: string): Release | null {
  const [version, number] = ["version", "number"].map((name) => new RegExp(`^${name} (\\S+)$`, "m").exec(list)?.[1] ?? "");
  return version && /^\d{1,15}$/.test(number!) ? { version, number: Number(number) } : null;
}

/**
 * Open Maker as its installer puts it into `~/.open-maker`, for the app and for the command in the Terminal alike.
 *
 * The app brings a whole signed release along, and what the installer would fetch from the internet beside it. So the first start needs no
 * internet, and there is one way to install, to update and to go back: `install.sh`.
 */
export class Installed {
  #home: string;
  #brings: string;
  #surroundings: NodeJS.ProcessEnv;
  #log: string;
  #running: ChildProcess | null = null;
  #stopped = false;
  #readying: Promise<void> | null = null;
  #lock: string | null = null;
  /** The number of one that this app brings and that did not work here. It isn't tried again at every start. */
  unfit = 0;

  /** `brings`: the folder with the release that the app has inside. */
  constructor(home: string, brings: string, surroundings: NodeJS.ProcessEnv, log: string) {
    this.#home = home;
    this.#brings = brings;
    this.#surroundings = surroundings;
    this.#log = log;
  }

  get folder() {
    return join(this.#home, ".open-maker");
  }

  /** The command that starts whichever version is in use, and goes back to the one before if that did not start the last time. */
  get command() {
    return join(this.folder, "open-maker");
  }

  get now(): Release | null {
    return existsSync(this.command) ? release(read(join(this.folder, "current", ".release"))) : null;
  }

  get brought(): Release | null {
    return release(read(join(this.#brings, "latest")));
  }

  /** The app brings a newer one, and not one that they went back from. */
  get wants(): boolean {
    const [now, brought] = [this.now, this.brought];
    if (!now || !brought) return !now;
    return brought.number > now.number && brought.number !== this.unfit && brought.number > (Number(read(join(this.folder, "passed-over")).trim()) || 0);
  }

  /** Makes sure that there is one to start. When a newer one can't be put in place, the one that is there goes on. Asked twice, it is done once. */
  ready(): Promise<void> {
    return (this.#readying ??= this.#makeReady().finally(() => (this.#readying = null)));
  }

  async #makeReady() {
    if (this.wants) {
      try {
        await this.#install();
      } catch (error) {
        if (!this.now) throw error;
        console.error(String(error));
        if (/ did not work on this (Mac|computer)/.test(String(error))) this.unfit = this.brought?.number ?? 0;
      }
    }
    await this.#uv().catch((error: unknown) => console.error(String(error)));
  }

  /** The newest one began and never ran. The next start takes the one before it. */
  get failed(): boolean {
    return read(join(this.folder, "on-trial")).trim() === "begun" && existsSync(join(this.folder, "previous"));
  }

  /** It was ended while it started, by the person and not by a fault of its own. */
  notItsFault() {
    if (read(join(this.folder, "on-trial")).trim() !== "begun") return;
    try {
      writeFileSync(join(this.folder, "on-trial"), "new\n");
    } catch {
      // then the next start takes the one before it, which works as well
    }
  }

  /** The app ends. What was begun is begun anew the next time. */
  stop() {
    this.#stopped = true;
    this.#running?.kill();
    this.#giveBack(); // there may be no time left for it afterwards
  }

  async #install() {
    for (const end = Date.now() + PATIENCE; ; await wait(2000)) {
      mkdirSync(join(this.folder, "shared"), { recursive: true });
      const { bavail, bsize } = statfsSync(this.folder);
      if (bavail * bsize < ROOM) throw new Error("There is not enough room on this disk. Open Maker needs 2 GB.");
      try {
        await this.#alone(() => this.#unpack());
        // With what is there and nothing else: `uv` would ask again whether its list of packages still holds, ten minutes after it was fetched.
        return await this.#runInstaller({ UV_OFFLINE: "1" }).catch((error: unknown) => {
          if (isBusy(error) || this.#stopped) throw error;
          console.error(String(error));
          return this.#runInstaller({}); // something is missing in there, and may be had from the internet
        });
      } catch (error) {
        if (!isBusy(error) || this.#stopped || this.now || Date.now() > end) throw error; // with one to start, nobody waits for a newer one
      }
      if (!this.wants) return; // the other one was at it, and has brought it
    }
  }

  /** Under the installer's own lock: nobody may put libraries in place while they are being unpacked. */
  async #alone(does: () => Promise<unknown>) {
    const [lock, mine] = [join(this.folder, ".installing"), join(this.folder, "shared", "unpacking")];
    if (this.#isLeft(lock, read(mine))) free(lock);
    try {
      mkdirSync(lock);
    } catch {
      throw new Error("Open Maker is being installed already.");
    }
    this.#lock = lock;
    try {
      writeFileSync(mine, String(process.pid));
      await does();
    } finally {
      this.#giveBack();
    }
  }

  /** A lock from before the Mac was started belongs to nobody any more. Neither does one of an hour ago, as install.sh has it, nor one of an app
   * that broke off while it unpacked. */
  #isLeft(lock: string, app: string): boolean {
    const since = statSync(lock, { throwIfNoEntry: false })?.mtimeMs;
    if (since === undefined) return false;
    return since < Date.now() - Math.min(uptime(), 3600) * 1000 || (Number(app) > 1 && !runs(Number(app)));
  }

  #giveBack() {
    if (!this.#lock) return;
    try {
      writeFileSync(join(this.folder, "shared", "unpacking"), "");
    } catch {
      // a full disk: the lock itself goes in any case
    }
    free(this.#lock);
    this.#lock = null;
  }

  async #runInstaller(more: NodeJS.ProcessEnv) {
    const surroundings = { ...this.#surroundings, HOME: this.#home, PATH, OPEN_MAKER_FROM: pathToFileURL(this.#brings).href, ...more };
    await this.#run("/bin/sh", [join(this.#brings, "install.sh"), "--quiet"], surroundings);
  }

  /** What the installer shares between versions: Python, the libraries, and `uv`, which puts them in place. */
  #unpack(...only: string[]) {
    // Through a pipe: macOS gives everything that `tar` takes out of a downloaded file the mark of a download, and then starts none of it.
    // The person has allowed this app, and with the installer from the Terminal there is no such mark either.
    const file = createReadStream(join(this.#brings, "shared.tgz"));
    const done = this.#run("/usr/bin/tar", ["-xzf", "-", "-C", join(this.folder, "shared"), ...only], this.#surroundings);
    const into = this.#running!.stdin!;
    into.on("error", () => file.destroy()); // it has what it wants, or has failed and says so itself
    file.on("error", () => into.end());
    file.pipe(into);
    return done;
  }

  /** Whoever installed it in the Terminal may have used a `uv` of their own, which an app doesn't see. Then it would be fetched. */
  async #uv() {
    const version = /^UV_VERSION=(\S+)$/m.exec(read(join(this.folder, "current", "start")))?.[1];
    if (!version || existsSync(join(this.folder, "shared", `uv-${version}`, "uv"))) return;
    if (read(join(this.#brings, "uv")).trim() === version) await this.#alone(() => this.#unpack(`uv-${version}`));
  }

  #run(command: string, options: string[], env: NodeJS.ProcessEnv): Promise<string> {
    const running = spawn(command, options, { env, stdio: ["pipe", "pipe", "pipe"] });
    this.#running = running;
    return new Promise((done, fail) => {
      const lines: string[] = [];
      for (const from of [running.stdout, running.stderr]) from.on("data", (piece: Buffer) => lines.push(...piece.toString().split("\n").filter((line) => line.trim())));
      running.once("error", fail);
      running.once("close", (code) => {
        if (this.#running === running) this.#running = null;
        if (code === 0) return done(lines.join("\n"));
        try {
          mkdirSync(dirname(this.#log), { recursive: true });
          appendFileSync(this.#log, `${command} ${options.join(" ")}\n${lines.join("\n")}\n`);
        } catch {
          // a full disk: the last line is shown in any case
        }
        fail(new Error(lines.at(-1) ?? `${command} ended without a word.`));
      });
    });
  }
}

function free(lock: string) {
  try {
    rmdirSync(lock);
  } catch {
    // it is gone already
  }
}

function runs(program: number): boolean {
  try {
    return process.kill(program, 0);
  } catch (error) {
    return (error as NodeJS.ErrnoException).code === "EPERM";
  }
}

const isBusy = (error: unknown) => String(error).includes("being installed already");

function read(file: string): string {
  try {
    return readFileSync(file, "utf8");
  } catch {
    return "";
  }
}
