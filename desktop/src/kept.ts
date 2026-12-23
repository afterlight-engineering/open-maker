import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";

/** What the window remembers. Designs, the chosen AI and every other setting are Open Maker's own. */
export interface Remembered {
  window: { width: number; height: number; x?: number; y?: number };
  /** Where Open Maker's page was the last time: what the page keeps belongs to its address. */
  port: number;
  /** When they were asked about a new app the last time. "Later" means in a few days, and not never. */
  asked: number;
  /** The number of the window that macOS did not let a new one take the place of. While it is this one, only the menu tries it again. */
  refused: number;
  /** The Open Maker that this app brings and that did not work here: see `Installed`. */
  unfit: number;
}

const whole = (value: unknown): value is number => Number.isInteger(value);

/** Reads whatever is in the file, and keeps only what makes sense. */
export function read(text: string): Remembered {
  let raw: Record<string, unknown> = {};
  try {
    const found: unknown = JSON.parse(text);
    if (typeof found === "object" && found !== null) raw = found as Record<string, unknown>;
  } catch {
    // a broken file is as good as none
  }
  const { width, height, x, y } = (raw["window"] ?? {}) as Record<string, unknown>;
  const port = raw["port"];
  return {
    window: { width: whole(width) ? width : 1440, height: whole(height) ? height : 900, ...(whole(x) && whole(y) ? { x, y } : {}) },
    port: whole(port) && port > 1023 && port < 65_536 ? port : 0,
    asked: whole(raw["asked"]) ? raw["asked"] : 0,
    refused: whole(raw["refused"]) ? raw["refused"] : 0,
    unfit: whole(raw["unfit"]) ? raw["unfit"] : 0,
  };
}

export class Kept {
  #file: string;
  now: Remembered;

  constructor(file: string) {
    this.#file = file;
    let text = "";
    try {
      text = readFileSync(file, "utf8");
    } catch {
      // the first start
    }
    this.now = read(text);
  }

  set(change: Partial<Remembered>) {
    this.now = { ...this.now, ...change };
    try {
      mkdirSync(dirname(this.#file), { recursive: true });
      writeFileSync(`${this.#file}.new`, JSON.stringify(this.now, null, 2), { mode: 0o600 });
      renameSync(`${this.#file}.new`, this.#file);
    } catch {
      // a full disk: then the window opens in its usual place next time, and nothing else is lost
    }
  }
}
