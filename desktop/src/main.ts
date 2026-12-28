import { mkdirSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as wait } from "node:timers/promises";
import { app, BrowserWindow, dialog, nativeTheme, net, screen, session, shell } from "electron";
import { Core, ofThePerson, SECRET_HEADER, TooNew, type Places, type Running } from "./core.ts";
import { Inside } from "./inside.ts";
import { Installed } from "./installed.ts";
import { Kept } from "./kept.ts";
import { whereTo } from "./links.ts";
import { setMenu, type Asked, type News } from "./menu.ts";
import { afterSwap, bring, hindered, itself, look, ours, PAGE, REFUSED, swapWhenEnded, type NewApp } from "./new-app.ts";

// The app is a window and nothing else. It installs Open Maker the way everybody does, starts it, and shows its page. Everything one
// sees and does in there is Open Maker's own, the same as in a browser. So are its new versions.

/** The day it was built, unless it is a release. A preview has no number of its own. Set by scripts/build.mjs. */
declare const PREVIEW: string;
/** The number of this window. It goes up when people with an older one need the new one: see package.json. */
declare const WINDOW: number;

const MAC = process.platform === "darwin";
const WINDOWS = process.platform === "win32";
const HERE = import.meta.dirname;
/** With no window open and nothing at work, Open Maker rests after this long. */
const REST = Number(process.env["OPEN_MAKER_REST"]) || 10 * 60_000;
/** For tests on a computer that somebody is working on: no window is shown, and none takes the keyboard from them. */
const UNSEEN = process.env["OPEN_MAKER_UNSEEN"] === "1";
/** Nor does a question wait for somebody there: this is the answer to all of them. */
const ANSWER = UNSEEN ? process.env["OPEN_MAKER_ANSWER"] : undefined;
/** For tests: a folder of their own for everything. */
const TRIAL = process.env["OPEN_MAKER_TRIAL"];

/** For the app before this one, which asks whether this one starts here at all. */
const ONLY_TRY = process.env["OPEN_MAKER_ONLY_TRY"] === "1";

if ((UNSEEN || ONLY_TRY) && MAC) app.setActivationPolicy("accessory");
// Without a graphics card that Chromium trusts, as in many a virtual machine, Linux would show nothing in 3D, and the page would break off. With
// this the processor draws it. Chromium calls it unsafe because of strange pages, and this window shows none but ours.
if (process.platform === "linux") app.commandLine.appendSwitch("enable-unsafe-swiftshader");
const folder = ONLY_TRY ? mkdtempSync(join(tmpdir(), "open-maker-try-")) : TRIAL ? join(TRIAL, "window") : join(app.getPath("appData"), "Open Maker", "window");
mkdirSync(folder, { recursive: true, mode: 0o700 });
app.setPath("userData", folder);
if (WINDOWS) app.setAppUserModelId("engineering.afterlight.openmaker"); // as in electron-builder.yml: its button in the taskbar, and its notices
if (!app.requestSingleInstanceLock()) process.exit(); // `app.exit()` would let the rest run

const kept = new Kept(join(folder, "settings.json"));
const log = join(TRIAL ?? app.getPath("logs"), "open-maker.log");
const home = TRIAL ? join(TRIAL, "home") : homedir();
/** On Windows the app has Open Maker inside, ready to run (scripts/bring-windows.mjs). `OPEN_MAKER_INSIDE` is for tests, where nothing is packed. */
const within = !WINDOWS ? undefined : app.isPackaged ? join(process.resourcesPath, "open-maker") : process.env["OPEN_MAKER_INSIDE"];
const inside = within ? new Inside(within, join(TRIAL ? home : process.env["LOCALAPPDATA"] || join(home, "AppData", "Local"), "Open Maker", "program")) : null;
/** Open Maker as the installer puts it on this computer. Without it, while one works on it, it is the one of this folder. */
const brings = inside ? undefined : app.isPackaged ? join(process.resourcesPath, "open-maker") : process.env["OPEN_MAKER_BRINGS"];
const installed = brings ? new Installed(home, brings, ofThePerson(process.env), log) : null;
const core = new Core(places(), kept.now.port, { gone: () => show("ended"), again: () => void begin(), taken: () => (installed ?? inside)?.notItsFault() }, Number(process.env["OPEN_MAKER_PATIENCE"]) || undefined);
if (installed) installed.unfit = kept.now.unfit;

let win: BrowserWindow | null = null;
let at: Running | null = null;
/** What a menu asked for before the page was there. */
let waiting: Asked | null = null;

function places(): Places {
  const own = TRIAL ? { designs: join(TRIAL, "designs"), settings: join(TRIAL, "settings") } : {};
  if (installed) return { command: "/bin/sh", before: [installed.command], surroundings: { HOME: home }, log, ...own };
  if (inside) return { command: inside.command, before: inside.before, surroundings: inside.surroundings, log, ...own };
  const root = join(HERE, "..", "..");
  return { command: join(process.env["OPEN_MAKER_VENV"] ?? join(root, ".venv"), ...(WINDOWS ? ["Scripts", "python.exe"] : ["bin", "python"])), before: ["-m", "open_maker"], folder: root, surroundings: { PYTHONPATH: root }, log, ...own };
}

// What the window shows ------------------------------------------------------------------------------------------------

/** The page while Open Maker isn't there: it comes for the "first" time, it "failed" to start, it "ended", or it is too new for this app. */
async function show(why?: "first" | "failed" | "ended" | "too-new", because = "") {
  at = null;
  await win?.loadFile(join(HERE, "start.html"), why ? { hash: why } : {}).catch(() => undefined);
  if (because) await win?.webContents.executeJavaScript(`document.getElementById("because").textContent = ${JSON.stringify(because)}`).catch(() => undefined);
}

let turn = 0;

async function begin() {
  const mine = ++turn;
  void show(installed && !installed.now ? "first" : undefined);
  let found: Running;
  try {
    await installed?.ready();
    if (installed && installed.unfit !== kept.now.unfit) kept.set({ unfit: installed.unfit });
    if (mine !== turn || ending) return;
    found = await start();
  } catch (error) {
    if (mine !== turn || ending) return;
    console.error(String(error));
    if (!(error instanceof TooNew)) return void show("failed", error instanceof Error ? error.message : "");
    await show("too-new");
    return lookForApp(true);
  }
  if (mine !== turn || ending) return;
  at = found;
  if (core.port !== kept.now.port) kept.set({ port: core.port });
  await win?.loadURL(at.url).catch(() => undefined);
  if (waiting) await tell(waiting);
  const back = core.words.find((line) => / did not start on this (Mac|computer)\./.test(line));
  if (back) void say({ message: back.split(". ")[0]!, detail: `${core.words.find((line) => line.startsWith("Back at"))?.replace("Back at", "Open Maker is back at") ?? ""} Your designs are as they were.`.trim(), buttons: ["OK"] });
}

/** A version that came as an update and doesn't start gives way to the one before it, at once. */
async function start(): Promise<Running> {
  try {
    return await core.start();
  } catch (error) {
    if (error instanceof TooNew || ending || !(installed ?? inside)?.failed) throw error;
    return core.start();
  }
}

/** A question, or something to know, at the window if there is one. */
async function say(what: { message: string; detail: string; buttons: string[] }): Promise<number> {
  if (ANSWER !== undefined) return Number(ANSWER);
  const box = { type: "none" as const, defaultId: 0, cancelId: what.buttons.length - 1, ...what };
  return (await (win ? dialog.showMessageBox(win, box) : dialog.showMessageBox(box))).response;
}

// A new app --------------------------------------------------------------------------------------------------------------

/** Where a new one lies until it takes the place of this one. */
const coming = join(folder, "new-app");
const LOOK = Number(process.env["OPEN_MAKER_LOOK"]) || 6 * 60 * 60_000;
const LATER = 3 * 24 * 60 * 60_000;
let looking = false;
/** The app that this program is in, and that a new one replaces. `OPEN_MAKER_PLACE` is for tests, where nothing is packed. */
const me = app.isPackaged ? itself(app.getPath("exe")) : UNSEEN ? (process.env["OPEN_MAKER_PLACE"] ?? null) : null;
/** A new one that was tried and takes this one's place at the end, and whether it is started then. */
let next: { place: string; start: boolean } | null = null;

/** Now and then by itself, unless they switched that off in the settings, and whenever they ask: `asked`. */
async function lookForApp(asked = false): Promise<void> {
  if (!MAC) return void (asked && (await shell.openExternal(PAGE))); // elsewhere the installer is fetched by hand, for now
  const from = brings ? ours(readFileSync(join(brings, "install.sh"), "utf8")) : null;
  if (!from) return;
  if (looking || next) return void (asked && (await sayWhereItIs()));
  looking = true;
  try {
    if (!asked && (await core.ask<{ update?: { on?: boolean } }>("health").catch(() => null))?.update?.on === false) return;
    const where = process.env["OPEN_MAKER_FROM"] ?? from.from;
    const get = (url: string) => net.fetch(url, { cache: "no-store" });
    const found = await look(get, where, from.signer, process.arch);
    if (!found || found.window <= WINDOW) return void (asked && (await say({ message: "You have the newest app.", detail: "New versions of Open Maker itself come in its settings, under Updates.", buttons: ["OK"] })));
    if (!asked && Math.abs(Date.now() - kept.now.asked) < LATER) return;
    kept.set({ asked: Date.now() });
    await offer(found, where, get, asked);
  } catch (error) {
    console.error(String(error));
    if (asked) await say({ message: "It could not be found out whether there is a new app.", detail: error instanceof Error ? error.message : "", buttons: ["OK"] });
  } finally {
    looking = false;
    menus({ app: null });
    win?.setProgressBar(-1);
  }
}

async function offer(found: NewApp, from: string, get: Parameters<typeof bring>[0], asked: boolean) {
  const message = `There is a new app, with Open Maker ${found.version}.`;
  const same = "Your designs and settings stay as they are.";
  const why = !me ? "This one was not packed." : kept.now.refused === WINDOW && !asked ? REFUSED : hindered(me, folder);
  if (!me || why) {
    if ((await say({ message, detail: `${why} ${same}`, buttons: ["Open the page", "Later"] })) === 0) void shell.openExternal(PAGE);
    return;
  }
  if ((await say({ message, detail: `It’s a few hundred megabytes. You can keep working while it downloads, and the Help menu shows how far it is. It is checked and tried before it takes the place of this one. ${same}`, buttons: ["Get it", "Later"] })) !== 0) return;
  try {
    const place = await bring(get, from, found, coming, (part) => {
      win?.setProgressBar(part);
      menus({ app: part < 1 ? Math.floor(part * 10) * 10 : 100 }); // a menu that somebody has open is not drawn anew all the time
    });
    next = { place, start: false }; // also if they quit without an answer
    menus({ app: null });
    await restart();
  } catch (error) {
    menus({ app: null });
    rmSync(coming, { recursive: true, force: true });
    if ((await say({ message: "The new app could not be brought.", detail: `${error instanceof Error ? error.message : ""} You still have the one before.`, buttons: ["Open the page", "OK"] })) === 0) void shell.openExternal(PAGE);
  }
}

/** The new app is there. It takes the place of this one now, or whenever they quit. */
async function restart() {
  if ((await say({ message: "The new app is ready.", detail: "It starts here. It takes the place of this one when you quit.", buttons: ["Restart now", "When I quit"] })) !== 0 || !next) return;
  next.start = true;
  await end();
}

/** Somebody asks for the new app while it is on its way, or already there. */
async function sayWhereItIs() {
  if (next) return void (looking || (await restart())); // while it looks, the same question stands there already
  if (news.app === null) return;
  const detail = "You can keep working. We’ll tell you when it’s ready.";
  await say({ message: news.app < 100 ? `The new app is being downloaded: ${news.app}% so far.` : "The new app is here, and is being tried.", detail, buttons: ["OK"] });
}

/** It was swapped at the last end. If that didn't work, they hear it, and get the download from now on. */
async function sayHowItWent() {
  const went = afterSwap(coming);
  if (!went) return;
  await wait(5000); // whoever swapped them still looks whether this one runs
  rmSync(coming, { recursive: true, force: true });
  if (went === "swapped") return kept.set({ asked: 0 });
  if (went === "refused") kept.set({ refused: WINDOW });
  const detail = went === "back" ? "It did not start after all, so the one before it is back." : REFUSED;
  if ((await say({ message: "You still have the old app.", detail, buttons: ["Open the page", "OK"] })) === 0) void shell.openExternal(PAGE);
}

/** The page hears it as an event (`web/src/shell/Window.tsx`). */
async function tell(asked: Asked) {
  waiting = null;
  await win?.webContents.executeJavaScript(`window.dispatchEvent(new CustomEvent("open-maker", { detail: ${JSON.stringify(asked)} }))`).catch(() => undefined);
}

/** A menu was used: the page does it. */
async function ask(asked: Asked) {
  if (!win) openWindow();
  if (win?.isMinimized()) win.restore();
  if (at && !win?.webContents.isLoading()) return tell(asked);
  waiting = asked;
}

/** The page asks for a folder: another one for the designs (`web/src/shell/FolderChoice.tsx`), or one more in My projects (`DesignsPage.tsx`), so the window can't say what for. It hears the answer as an event, and `null` when nobody chose one. */
async function chooseFolder() {
  if (!win || !at) return;
  const { canceled, filePaths } = await dialog.showOpenDialog(win, { title: "Choose a folder", buttonLabel: "Choose", properties: ["openDirectory", "createDirectory"] });
  await win?.webContents.executeJavaScript(`window.dispatchEvent(new CustomEvent("open-maker-folder", { detail: ${JSON.stringify(canceled ? null : (filePaths[0] ?? null))} }))`).catch(() => undefined);
}

function follow(link: string) {
  if (link === "open-maker:again") void begin();
  else if (link === "open-maker:folder") void chooseFolder();
  else if (link === "open-maker:log") shell.showItemInFolder(log);
  else if (link === "open-maker:new-app") void lookForApp(true);
  else if (whereTo(link, at?.url ?? null) === "browser") void shell.openExternal(link);
}

/** What the menus say about new versions: the same as the card in the page. */
let news: News = { ready: null, coming: false, app: null };
let drawn = false;

function menus(more: Partial<News> = {}) {
  const now = { ...news, ...more };
  if (drawn && JSON.stringify(now) === JSON.stringify(news)) return;
  [news, drawn] = [now, true];
  setMenu(
    {
      page: (asked) => {
        void ask(asked);
        if (asked === "updates") setTimeout(() => void lookAtUpdate(), 1500);
      },
      reload: () => (at ? win?.webContents.reload() : void begin()),
      folder: () => void core.ask("folder", {}),
      log: () => shell.showItemInFolder(log),
      newApp: () => void lookForApp(true),
      zoom,
    },
    MAC,
    now,
  );
}

let looks: NodeJS.Timeout | undefined;

/** Every ten seconds, and more often while a new version is being fetched. Without a window nobody sees a menu, and Open Maker may rest. */
async function lookAtUpdate() {
  clearTimeout(looks);
  const health = at && win ? await core.ask<{ update?: { state?: string; version?: string | null } }>("health").catch(() => null) : null;
  const { state, version } = health?.update ?? {};
  if (health) menus({ ready: state === "ready" ? (version ?? null) : null, coming: state === "working" });
  else if (!win) menus({ coming: false });
  clearTimeout(looks); // of another one, in the meantime
  looks = setTimeout(() => void lookAtUpdate(), news.coming ? 1500 : 10_000);
}

// The window -------------------------------------------------------------------------------------------------------------

function openWindow() {
  const size = kept.now.window;
  const { width, height } = screen.getPrimaryDisplay().workAreaSize;
  const seen = screen.getAllDisplays().some(({ workArea: on }) => {
    const { x = on.x, y = on.y } = size;
    return x >= on.x - 20 && y >= on.y - 20 && x < on.x + on.width - 200 && y < on.y + on.height - 200;
  });
  win = new BrowserWindow({
    width: Math.min(size.width, width),
    height: Math.min(size.height, height),
    ...(seen && size.x !== undefined && size.y !== undefined ? { x: size.x, y: size.y } : {}),
    minWidth: 1000,
    minHeight: 640,
    show: !UNSEEN,
    title: "Open Maker",
    backgroundColor: nativeTheme.shouldUseDarkColors ? "#060b18" : "#f3f1ea", // as start.html
    // The page's own bar is the title bar, and leaves room for the window's buttons (`data-app` in web/src/shell/shell.css).
    titleBarStyle: MAC ? "hiddenInset" : "hidden",
    ...(MAC ? { trafficLightPosition: { x: LIGHTS.x, y: 15 } } : { titleBarOverlay: { color: "#00000000", symbolColor: nativeTheme.shouldUseDarkColors ? "#f7f8fc" : "#232321", height: 44 }, autoHideMenuBar: true }),
    // An ordinary web page: it reaches nothing of this computer but what Open Maker gives it.
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false },
  });
  const { webContents } = win;
  // The number, too: a page that is newer than this window can tell that there is a new app, should this one ever fail to find it.
  webContents.setUserAgent(`${webContents.getUserAgent()} OpenMakerApp/${app.getVersion()} OpenMakerWindow/${WINDOW}`);
  webContents.on("will-navigate", (event) => {
    if (whereTo(event.url, at?.url ?? null) === "here") return;
    event.preventDefault();
    follow(event.url);
  });
  webContents.setWindowOpenHandler(({ url }) => {
    follow(url);
    return { action: "deny" };
  });
  webContents.on("did-finish-load", () => void lineUp());
  win.on("resize", () => lineUpSoon());
  let crashed = 0;
  webContents.on("render-process-gone", () => {
    crashed += 1;
    if (crashed > 3) void show("failed"); // a page that can't live is not loaded for ever
    else webContents.reload();
  });
  win.on("close", (event) => {
    kept.set({ window: win!.getNormalBounds() });
    if (MAC || ending) return;
    // on Windows the app ends with its window, so it asks while the window is still there
    event.preventDefault();
    void end();
  });
  win.on("closed", () => {
    win = null;
    restLater();
  });
  void begin();
}

/** The Mac's three buttons: how far they stand from the left, and how high they are. */
const LIGHTS = { x: 14, high: 14 };

/** The window's own buttons stand in the middle of the page's bar. How high that is says the page: it depends on the window (web/src/sizes.css), and on
 * how large somebody has made everything. On a slow computer the page hears of both later than the window: as long as it isn't as wide as the window,
 * its answer is an old one, and it is asked again. */
async function lineUp(again = 50) {
  const says: unknown = await win?.webContents.executeJavaScript('[parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--bar")), innerWidth]').catch(() => undefined);
  if (!win || !Array.isArray(says)) return;
  const [high, wide] = says as [number, number];
  if (!(high > 0)) return; // start.html has no bar
  const larger = win.webContents.getZoomFactor();
  const bar = Math.round(high * larger);
  if (MAC) win.setWindowButtonPosition({ x: LIGHTS.x, y: Math.round((bar - LIGHTS.high) / 2) });
  else win.setTitleBarOverlay({ height: bar });
  if (again > 0 && Math.abs(wide * larger - win.getContentSize()[0]!) > 2 * larger) lineUpSoon(again - 1); // the page counts in whole points of its own
}

let sizing: NodeJS.Timeout | undefined;

function lineUpSoon(again?: number) {
  clearTimeout(sizing);
  sizing = setTimeout(() => void lineUp(again), 80);
}

/** Larger, smaller, or with 0 as it was. Electron's own menu items do the same, but tell nobody. */
function zoom(by: number) {
  const page = win?.webContents;
  if (!page) return;
  page.setZoomLevel(by === 0 ? 0 : Math.min(4, Math.max(-3, page.getZoomLevel() + by)));
  lineUpSoon();
}

let resting: NodeJS.Timeout | undefined;

/** A Mac app stays when its window is closed. What was begun goes on; once nothing is at work, Open Maker rests. */
function restLater() {
  clearTimeout(resting);
  resting = setTimeout(async () => {
    if (win || ending) return;
    if ((await core.atWork()) !== null) return restLater();
    if (!win) await core.stop();
  }, REST);
}

function setUpPage() {
  const page = session.defaultSession;
  // Open Maker answers only to this app. The secret goes to its own address, and nowhere else.
  page.webRequest.onBeforeSendHeaders({ urls: ["http://127.0.0.1:*/*"] }, ({ url, requestHeaders }, done) =>
    done({ requestHeaders: at && whereTo(url, at.url) === "here" ? { ...requestHeaders, [SECRET_HEADER]: at.secret } : requestHeaders }),
  );
  // Notices only come when the person switched them on, under "Your AI".
  const may = new Set(["clipboard-sanitized-write", "fullscreen", "notifications"]);
  page.setPermissionRequestHandler((_page, wanted, done) => done(may.has(wanted)));
  page.setPermissionCheckHandler((_page, wanted) => may.has(wanted));
  page.on("will-download", (_event, file) => file.setSaveDialogOptions({ defaultPath: join(app.getPath("downloads"), file.getFilename()) }));
}

// The end ----------------------------------------------------------------------------------------------------------------

let ending = false;
let asking = false;

/** Ends the app, and what it started with it. Asks first when something is still being drawn. */
async function end() {
  if (asking || ending) return;
  asking = true;
  const what = await core.atWork();
  if (what !== null) {
    const question = { type: "question" as const, message: what ? `“${what}” isn’t finished.` : "Something is still being drawn.", detail: "If you quit now, it stops. Every finished version stays.", buttons: ["Keep going", "Stop and quit"], defaultId: 0, cancelId: 0 };
    const { response } = await (win ? dialog.showMessageBox(win, question) : dialog.showMessageBox(question));
    if (response === 0) {
      asking = false;
      if (next) next.start = false; // it takes its place whenever they quit
      return;
    }
  }
  ending = true;
  win?.hide(); // what is still at work gets a few seconds to end
  installed?.stop();
  if (!at) (installed ?? inside)?.notItsFault();
  await core.stop();
  try {
    if (next && me) swapWhenEnded(me, next.place, coming, next.start ? (UNSEEN ? "run" : "open") : "");
  } catch (error) {
    console.error(String(error)); // a full disk: then it stays the old one, and it is asked again
  }
  app.quit();
}

app.on("before-quit", (event) => {
  if (ending) return;
  event.preventDefault();
  void end();
});
app.on("window-all-closed", () => {
  if (!MAC) app.quit();
});
app.on("activate", () => {
  if (!win && !ending) openWindow();
});
app.on("second-instance", () => {
  if (!win) return openWindow();
  if (win.isMinimized()) win.restore();
  return win.focus();
});

/** Whether this app starts here at all, with a window and with what it brings along. */
async function onlyTry() {
  const trial = new BrowserWindow({ show: false, webPreferences: { sandbox: true } });
  const fine = await trial.loadFile(join(HERE, "start.html")).then(() => Boolean(installed?.brought), () => false);
  rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); // a part of Chromium may still write into it
  app.exit(fine ? 0 : 1);
}

void app.whenReady().then(() => {
  if (ONLY_TRY) return onlyTry();
  menus();
  void lookAtUpdate();
  app.setAboutPanelOptions({ applicationName: "Open Maker", applicationVersion: PREVIEW ? `Preview of ${PREVIEW}` : app.getVersion(), version: "", copyright: "By Afterlight Engineering. Open source, under the AGPL-3.0, without any warranty." });
  setUpPage();
  openWindow();
  void sayHowItWent();
  const now = () => void (win && at && lookForApp());
  setTimeout(now, Math.min(LOOK, 60_000)); // once the page is there and has looked for itself
  setInterval(now, LOOK);
  return undefined;
});
