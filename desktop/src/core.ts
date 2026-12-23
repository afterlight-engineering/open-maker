import { spawn, type ChildProcess } from "node:child_process";
import { randomBytes } from "node:crypto";
import { createWriteStream, existsSync, mkdirSync, renameSync } from "node:fs";
import { createServer } from "node:net";
import { dirname } from "node:path";
import { createInterface } from "node:readline";

export interface Places {
  /** How Open Maker is started: the program, and what comes before its own options. */
  command: string;
  before: string[];
  /** Where it is started, and what else it finds in its surroundings. */
  folder?: string;
  surroundings?: Record<string, string>;
  log: string;
  /** Only for tests. A person's designs and settings are where Open Maker itself keeps them. */
  designs?: string | undefined;
  settings?: string | undefined;
}

export interface Running {
  url: string;
  secret: string;
}

export const SECRET_HEADER = "X-Afterlight-App";
/** The first start after an install takes longer: macOS looks at every file once. */
const START_MS = 90_000;
/** What this app understands. The number changes when an older app would misread a newer Open Maker. */
const API = 1;

export interface Told {
  /** It ended without being asked to. */
  gone: () => void;
  /** It has brought a newer version of itself, and wants to be started anew. */
  again: () => void;
  /** The port was taken in the last moment, which is no fault of the version that was started. */
  taken: () => void;
}

/**
 * Open Maker itself, as a program that belongs to this app. It is told a secret and answers only to whoever knows it. When its
 * input closes it ends, so it is gone also after a crash of the app.
 */
export class Core {
  #places: Places;
  #patience: number;
  #told: Told;
  #child: ChildProcess | null = null;
  #running: Promise<Running> | null = null;
  /** Set once it answers. */
  #at: Running | null = null;
  /** The address of the last time. The page keeps things by its address, so it should stay the same. */
  port: number;
  /** What its command said before it ran, for example that a version did not start and the one before it is back. */
  words: string[] = [];

  constructor(places: Places, port: number, told: Told, patience = START_MS) {
    this.#places = places;
    this.#patience = patience;
    this.port = port;
    this.#told = told;
  }

  start(): Promise<Running> {
    if (this.#running) return this.#running;
    // Asked before, because a start that ends for this reason would count as one that failed.
    const begun = isFree(this.port)
      .then((free) => this.#begin(free ? this.port : 0))
      .catch((error: unknown) => {
        if (this.port === 0 || !(error instanceof Taken)) throw error;
        this.#told.taken();
        return this.#begin(0); // somebody else has that port now
      })
      .catch((error: unknown) => {
        if (this.#running === begun) this.#running = null; // it may have been begun anew meanwhile
        throw error;
      });
    this.#running = begun;
    return begun;
  }

  async #begin(port: number): Promise<Running> {
    const { command, before, folder, surroundings, log, designs, settings } = this.#places;
    mkdirSync(dirname(log), { recursive: true });
    const secret = randomBytes(32).toString("hex");
    const options = ["--port", String(port), "--no-browser", "--ready-json", "--stop-with-parent", ...(designs ? ["--designs", designs] : []), ...(settings ? ["--settings", settings] : [])];
    this.words = [];
    const child = spawn(command, [...before, ...options], { cwd: folder, env: { ...ofThePerson(process.env), ...surroundings }, stdio: ["pipe", "pipe", "pipe"], windowsHide: true });
    this.#child = child;
    let said = "";
    child.stderr.on("data", (piece: Buffer) => (said = (said + piece.toString()).slice(-2000)));
    // without a log, for example on a full disk, everything else still works
    if (existsSync(log)) renameSync(log, log.replace(/(\.log)?$/, ".before.log")); // of a version that did not start, too
    child.stderr.pipe(createWriteStream(log, { mode: 0o600 }).on("error", () => undefined));
    child.stdin.on("error", () => undefined); // it ended before it had read the secret: "exit" says so
    child.stdin.write(`${secret}\n`);
    let [ready, again] = [false, false];
    const url = await new Promise<string>((done, fail) => {
      const late = setTimeout(() => {
        child.kill("SIGKILL");
        fail(new Error("Open Maker did not start in time."));
      }, this.#patience);
      createInterface(child.stdout).on("line", (line) => {
        if (ready) {
          if (!line.startsWith('{"again":')) return;
          again = true; // it ends now, and wants to be started anew
          setTimeout(() => child.kill("SIGKILL"), 10_000).unref();
          return;
        }
        const address = whereItIs(line);
        if (!address) return void (line.trim() && this.words.push(line.trim()));
        clearTimeout(late);
        if (address === "too new") {
          child.kill("SIGKILL");
          return fail(new TooNew());
        }
        ready = true;
        return done(address);
      });
      child.once("error", (error) => {
        clearTimeout(late);
        fail(error);
      });
      child.once("exit", () => {
        clearTimeout(late);
        fail(/Port \d+ is taken/.test(said) ? new Taken() : new Error(said.trim().split("\n").at(-1) || "Open Maker ended while it started."));
      });
    });
    child.once("exit", () => {
      if (this.#child !== child) return; // it was asked to
      this.#child = null;
      this.#running = null;
      this.#at = null;
      setTimeout(() => (again ? this.#told.again() : this.#told.gone()), 200); // its last line may still be on the way
    });
    if (this.#child !== child) throw new Error("Open Maker was asked to end while it started.");
    this.port = Number(new URL(url).port);
    this.#at = { url, secret };
    return this.#at;
  }

  /** What is being worked on: the name of a design, "" when it has none, or null for nothing. Null, too, when Open Maker doesn't answer. */
  async atWork(): Promise<string | null> {
    try {
      if (!(await this.ask<{ busy: boolean }>("health"))?.busy) return null;
      const all = await this.ask<{ designs: { title: string; busy?: boolean }[] }>("designs");
      return all?.designs.find((one) => one.busy)?.title ?? "";
    } catch {
      return null;
    }
  }

  /** One question to Open Maker, or with something to do. */
  async ask<T>(what: string, give?: object): Promise<T | null> {
    if (!this.#at) return null; // while it starts there is nothing at work
    const { url, secret } = this.#at;
    const more = give ? { method: "POST", body: JSON.stringify(give) } : {};
    const answer = await fetch(`${url}api/${what}`, { ...more, headers: { [SECRET_HEADER]: secret, ...(give ? { "Content-Type": "application/json" } : {}) }, signal: AbortSignal.timeout(2000) });
    return ((await answer.json()) as { data: T }).data;
  }

  /** Asks it to end, and makes sure of it. */
  async stop(): Promise<void> {
    const child = this.#child;
    const patience = this.#at ? 10_000 : 1000; // it gives an AI six seconds to end. While it starts, there is none
    this.#child = null;
    this.#running = null;
    this.#at = null;
    if (!child || child.exitCode !== null || child.signalCode !== null) return;
    const gone = new Promise((done) => child.once("exit", done));
    child.stdin?.end();
    const late = setTimeout(() => child.kill("SIGKILL"), patience);
    await gone;
    clearTimeout(late);
  }
}

class Taken extends Error {}

/** It speaks another language than this app. */
export class TooNew extends Error {}

const isFree = (port: number) =>
  new Promise<boolean>((done) => {
    const trying = createServer().once("error", () => done(false));
    trying.listen(port, "127.0.0.1", () => trying.close(() => done(true)));
  });

/** The one line that Open Maker says when it is ready. */
export function whereItIs(line: string): string | "too new" | null {
  try {
    const { ready, url, api } = JSON.parse(line) as { ready?: unknown; url?: unknown; api?: unknown };
    if (ready === true && typeof api === "number" && api > API) return "too new";
    return ready === true && api === API && typeof url === "string" && /^http:\/\/127\.0\.0\.1:\d+\/$/.test(url) ? url : null;
  } catch {
    return null;
  }
}

/** As the person has it, because their AI may need it, but without what is only there for this app. */
export const ofThePerson = (all: NodeJS.ProcessEnv) => Object.fromEntries(Object.entries(all).filter(([name]) => !/^(ELECTRON_|CHROME_|NODE_|PYTHON)/.test(name)));
