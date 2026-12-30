// The app itself, started and pressed, without showing a window.
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after } from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import { _electron } from "playwright-core";

const HERE = join(import.meta.dirname, "..", "..");
const PICTURES = join(HERE, "test-pictures");
export const PACKED = process.env["OPEN_MAKER_APP"];
mkdirSync(PICTURES, { recursive: true });
/** A packed app puts Open Maker in place at its first start, and in these tests every start is a first one: 40 seconds, on a busy Mac more. */
const FIRST = PACKED ? 240_000 : 25_000;

/** Only for somebody to look at. A busy Mac can't always take one, and then the test goes on without it. */
export const picture = (page, name) => page.screenshot({ path: join(PICTURES, `${name}.png`), timeout: 10_000 }).catch((error) => console.log(`No picture of ${name}: ${error.message.split("\n")[0]}`));

export const WINDOWS = process.platform === "win32";
/** The Python of a folder that `uv sync` made. */
export const python = (venv) => (WINDOWS ? join(venv, "Scripts", "python.exe") : join(venv, "bin", "python"));
/** Every program that runs on this computer. */
export const all = () => {
  if (!WINDOWS) return execFileSync("/bin/ps", ["-axo", "pid=,ppid=,command="], { encoding: "utf8" }).split("\n").map((one) => one.trim().split(/\s+/)).map(([id, parent, ...command]) => ({ id, parent, command: command.join(" ") }));
  const listed = execFileSync("powershell.exe", ["-NoProfile", "-Command", "Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, CommandLine | ConvertTo-Json -Compress"], { encoding: "utf8", maxBuffer: 1e8 });
  return JSON.parse(listed).map((one) => ({ id: String(one.ProcessId), parent: String(one.ParentProcessId), command: one.CommandLine ?? "" })).filter(({ command }) => !command.startsWith("powershell.exe"));
};

/** `more` is asked when it gives up, for whoever reads that on another computer. */
export const until = async (what, look, ms = 20_000, more = null) => {
  for (const end = Date.now() + ms; ; await wait(100)) {
    const found = await Promise.resolve().then(look).catch(() => null);
    if (found) return found;
    if (Date.now() > end) throw new Error(`Waited too long for: ${what}${more ? `. ${await Promise.resolve().then(more).catch(String)}` : ""}`);
  }
};
const started = [];
const folders = [];
/** With all that it started. Ending only the app leaves the others on Windows, and those hold their folders and keep the next tests waiting. */
const end = (one) => (WINDOWS && one.exitCode === null ? spawnSync("taskkill.exe", ["/PID", String(one.pid), "/T", "/F"], { stdio: "ignore" }) : one.kill("SIGKILL"));
after(() => started.forEach(end));
after(() => folders.forEach((one) => rmSync(one, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })));
export const folder = () => {
  folders.push(mkdtempSync(join(tmpdir(), "open-maker-app-")));
  return folders.at(-1);
};

export async function start(trial = folder(), more = {}) {
  const { app, page } = await launch(trial, more);
  await page.getByRole("button", { name: "Skip for now" }).click({ timeout: FIRST });
  await page.getByRole("navigation", { name: "Open Maker" }).waitFor({ timeout: FIRST });
  return { app, page, trial };
}
export async function launch(trial, more = {}) {
  const app = await _electron.launch({
    ...(PACKED ? { executablePath: PACKED, args: [] } : { args: [HERE] }),
    env: { ...process.env, OPEN_MAKER_TRIAL: trial, OPEN_MAKER_UNSEEN: "1", ...more },
  });
  // Nothing is opened in this computer's own browser, and no question waits for an answer: it's only noted.
  await app.evaluate(({ shell, dialog }) => {
    globalThis.opened = [];
    globalThis.asked = [];
    globalThis.answer = 0;
    shell.openExternal = async (url) => void globalThis.opened.push(url);
    dialog.showMessageBox = async (...given) => {
      globalThis.asked.push(given.at(-1).message);
      globalThis.told = given.at(-1);
      return { response: globalThis.answers?.shift() ?? globalThis.answer };
    };
  });
  started.push(app.process());
  const page = await app.firstWindow();
  // The same for every Mac: on a small screen, like that of GitHub's, the window is narrow and the list folds away, as it should.
  await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0]?.setSize(1440, 900));
  return { app, page };
}

export const menu = (app, label) => app.evaluate(({ Menu }, label) => Menu.getApplicationMenu().items.flatMap((one) => one.submenu?.items ?? []).find((one) => one.label === label).click(), label);
