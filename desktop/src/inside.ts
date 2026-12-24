import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

/**
 * Open Maker in the app for Windows. It lies inside, ready to run, and its small updates lie beside it in `home`. Which of them runs says
 * `windows/open_maker_where.py`, which starts it. This here only knows whether a new one failed, as `Installed` does on a Mac.
 */
export class Inside {
  #home: string;
  readonly command: string;
  readonly before = ["-I", "-m", "open_maker_where"];

  /** `folder`: what the app brings along (scripts/bring-windows.mjs). */
  constructor(folder: string, home: string) {
    this.#home = home;
    this.command = join(folder, "python", "python.exe");
  }

  get surroundings() {
    return { OPEN_MAKER_HOME: this.#home };
  }

  /** The newest one began and never ran. The next start takes the one before it. */
  get failed(): boolean {
    return this.#begun && existsSync(join(this.#home, "current"));
  }

  /** It was ended while it started, by the person and not by a fault of its own. */
  notItsFault() {
    if (!this.#begun) return;
    try {
      writeFileSync(join(this.#home, "on-trial"), "new\n");
    } catch {
      // then the next start takes the one before it, which works as well
    }
  }

  get #begun(): boolean {
    try {
      return readFileSync(join(this.#home, "on-trial"), "utf8").trim() === "begun";
    } catch {
      return false;
    }
  }
}
