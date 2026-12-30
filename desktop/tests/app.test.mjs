// The app with the real Open Maker behind it. OPEN_MAKER_APP=<the packed program> tries that one.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { chmodSync, copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import http from "node:http";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import { all, folder, launch, menu, PACKED, picture, python, start, until, WINDOWS } from "./stand-ins/app.mjs";

/** Another program on this computer, which writes down what it is told. */
const other = async () => {
  const heard = [];
  const server = http.createServer(({ headers }, answer) => {
    heard.push(headers);
    answer.end("other");
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  after(() => server.close());
  return { heard, port: server.address().port };
};
/** Whether Open Maker is still running for this folder. */
const left = (trial) => all().some(({ command }) => command.includes(join(trial, "designs")));
const post = (page, path, body) => page.evaluate(async ([path, body]) => (await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })).json(), [path, body]);

test("Get started opens sign-in, and skipping leaves the account button available", async () => {
  const { app, page } = await launch(folder());
  await page.getByRole("button", { name: "Get started" }).click({ timeout: PACKED ? 240_000 : 25_000 });
  await page.getByLabel("Email address").waitFor();
  await page.getByRole("button", { name: "Skip for now" }).click();
  const signIn = page.getByRole("button", { name: "Sign in for credits" });
  await signIn.click();
  await page.getByLabel("Email address").waitFor();
  await page.keyboard.press("Escape");
  await page.reload();
  await signIn.waitFor();
  assert.equal(await page.getByRole("dialog").count(), 0);
  await app.close();
});

test("the model picker follows its button and fits all seven Thinking levels", async () => {
  const { app, page } = await start();
  const health = await page.evaluate(async () => (await (await fetch("/api/health")).json()).data);
  const thinking = ["low", "medium", "high", "xhigh", "max", "ultra", "persistent"];
  const codex = { id: "codex", name: "Codex", chosen: true, state: "ready", model: "", thinking: "medium", models: [{ id: "", name: "GPT", thinking }] };
  health.ais = [codex];
  await page.route("**/api/health", (route) => route.fulfill({ json: { ok: true, data: health } }));
  await page.route("**/api/ai/look", (route) => route.fulfill({ json: { ok: true, data: { ais: [codex] } } }));
  await page.route("**/api/ai", (route) => {
    codex.thinking = route.request().postDataJSON().thinking;
    codex.state = "failed";
    codex.says = "You’ve reached your limit. ".repeat(6);
    return route.fulfill({ json: { ok: true, data: { ais: [codex] } } });
  });
  await page.reload();
  const button = page.getByRole("button", { name: "The model" });
  const picker = page.getByRole("group", { name: "The model" });
  const fits = () => picker.evaluate((list) => {
    const box = list.getBoundingClientRect();
    const by = list.previousElementSibling.getBoundingClientRect();
    return box.top >= 0 && box.bottom <= innerHeight && Math.abs(by.top - box.bottom - 8) < 1 &&
      [...list.querySelectorAll(".choice button")].every((one) => {
        const row = one.getBoundingClientRect();
        return row.left >= box.left && row.right <= box.right && one.scrollWidth <= one.clientWidth;
      });
  });
  await button.click();
  assert.equal(await picker.locator(".choice button").count(), 7);
  await until("all seven choices inside the picker above the button", fits);
  await picker.getByRole("button", { name: "Ultra" }).focus();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await page.getByText("Try it again").waitFor();
  await until("the picker follows its button", fits);
  await page.keyboard.press("Escape");
  await button.click();
  await picker.getByRole("button", { name: "Persistent", pressed: true }).waitFor();
  await until("the picker opens above the button with the message in place", fits);
  await picker.getByRole("button", { name: "Low" }).click();
  await picker.getByRole("button", { name: "Low", pressed: true }).waitFor();
  await app.close();
});

test("one window shows Open Maker's own page, and everything opens in it", async () => {
  const { app, page, trial } = await start();
  await menu(app, "Settings…");
  await page.getByRole("dialog", { name: "Settings" }).waitFor();
  await page.keyboard.press("Escape");
  await menu(app, "My projects");
  await page.getByRole("region", { name: "My projects" }).waitFor();
  await menu(app, "Show or fold the list");
  await page.getByRole("button", { name: "Show the list" }).waitFor();
  await page.getByRole("button", { name: "Show the list" }).click();
  assert.equal(app.windows().length, 1);
  await picture(page, "1-window");

  await page.getByRole("link", { name: "Shop" }).click();
  await until("the shop, in the browser", () => app.evaluate(() => globalThis.opened.includes("https://afterlight.engineering/") || globalThis.opened.includes("https://afterlight.engineering")));
  assert.match(page.url(), /^http:\/\/127\.0\.0\.1:\d+\/$/);
  const { port, heard } = await other();
  await page.evaluate((port) => void (window.location.href = `http://127.0.0.1:${port}/`), port).catch(() => undefined);
  await wait(300);
  assert.match(page.url(), /^http:\/\/127\.0\.0\.1:\d+\/$/);
  assert.equal(app.windows().length, 1);
  assert.deepEqual(heard, []);
  await app.close();
  await until("Open Maker's end", () => !left(trial));
});

test("the page can show something in 3D, also without a graphics card", { skip: process.platform !== "linux" }, async () => {
  const { app, page } = await start(); // GitHub's computers have none
  assert.ok(await page.evaluate(() => Boolean(document.createElement("canvas").getContext("webgl2"))));
  await app.close();
});

test("Open Maker answers this app and nobody else, and the page finds what it kept", async () => {
  const { app, page, trial } = await start();
  const address = page.url();
  assert.equal((await fetch(address)).status, 403);
  assert.equal((await fetch(`${address}api/health`)).status, 403);
  assert.equal(await page.evaluate(() => typeof window.require), "undefined");
  assert.match(await page.evaluate(() => navigator.userAgent), /OpenMakerApp\/\d+\.\d+\.\d+ OpenMakerWindow\/\d+$/);
  const { port: strange, heard } = await other();
  await app.evaluate(({ session }, port) => session.defaultSession.fetch(`http://127.0.0.1:${port}/`), strange);
  assert.equal(heard.length, 1);
  assert.equal(heard[0]["x-afterlight-app"], undefined, "the secret went to another program");
  await page.evaluate(() => window.localStorage.setItem("kept", "yes"));
  await app.close();
  const again = await start(trial);
  assert.equal(again.page.url(), address);
  assert.equal(await again.page.evaluate(() => window.localStorage.getItem("kept")), "yes");
  const { port } = JSON.parse(readFileSync(join(trial, "window", "settings.json"), "utf8"));
  assert.equal(new URL(address).port, String(port));
  await again.app.close();
});

test("when Open Maker stops, the window says so and starts it again", async () => {
  const { app, page, trial } = await start();
  const ids = all().filter(({ command }) => command.includes(join(trial, "designs"))).map(({ id }) => Number(id));
  assert.ok(ids.length >= 1);
  for (const id of ids) {
    try {
      process.kill(id, "SIGKILL");
    } catch {
      // on Windows a small program stands before Python, and the two end together
    }
  }
  await page.getByText("Open Maker stopped.").waitFor();
  await picture(page, "2-stopped");
  await page.getByRole("link", { name: "Start it again" }).click();
  await page.getByRole("navigation", { name: "Open Maker" }).waitFor();
  await app.close();
});

test("another folder is chosen with the app's own window", async () => {
  const { app, page, trial } = await start();
  drawnBefore(trial, "Tray");
  mkdirSync(join(trial, "elsewhere"));
  await app.evaluate(({ dialog }, folder) => {
    const answers = [{ canceled: true, filePaths: [] }, { canceled: false, filePaths: [folder] }];
    dialog.showOpenDialog = async () => answers.shift();
  }, join(trial, "elsewhere"));
  await menu(app, "Settings…");
  await page.getByRole("dialog", { name: "Settings" }).getByRole("button", { name: "Folder", exact: true }).click();
  const choose = page.getByRole("button", { name: "Change folder" });
  await choose.click(); // and closed again
  await choose.click();
  await page.getByRole("button", { name: "Leave it where it is" }).click();
  await page.getByText(/New designs are kept in/).waitFor();
  const { designs } = await page.evaluate(async () => (await (await fetch("/api/health")).json()).data);
  assert.ok(/[\\/]elsewhere$/.test(designs.folder) && designs.count === 0);
  await app.close();
});

test("a port that somebody else has now is no trouble", async () => {
  const { port } = await other();
  const trial = folder();
  mkdirSync(join(trial, "window"));
  writeFileSync(join(trial, "window", "settings.json"), JSON.stringify({ port }));
  const { app, page } = await start(trial);
  assert.notEqual(new URL(page.url()).port, String(port));
  await app.close();
});

test("it can be quit while Open Maker is still starting", { skip: PACKED !== undefined }, async () => {
  const never = folder();
  mkdirSync(dirname(python(never)));
  if (WINDOWS) copyFileSync(process.env.ComSpec, python(never)); // it waits for commands, and never says that it is ready
  else {
    writeFileSync(python(never), "#!/bin/sh\nexec sleep 60\n");
    chmodSync(python(never), 0o755);
  }
  const { app } = await launch(folder(), { OPEN_MAKER_VENV: never });
  const ended = new Promise((done) => app.process().once("exit", done));
  await app.evaluate(({ app }) => app.quit()).catch(() => undefined);
  assert.ok(await Promise.race([ended.then(() => true), wait(15_000)]), "it did not end");
});

/** A design from the last time, as an AI would have left it. */
function drawnBefore(trial, title, program = "") {
  const root = join(import.meta.dirname, "..", "..");
  const code = "import sys; from pathlib import Path; from open_maker.__main__ import TRIAL; from open_maker.server import Maker; maker = Maker(Path(sys.argv[1]), Path(sys.argv[2])); one = maker.designs.new(sys.argv[3]); maker.designs.add(one, maker.engine.draw(sys.argv[4] or TRIAL), 'First'); maker.engine.close(); print(one.id)";
  return execFileSync(python(process.env.OPEN_MAKER_VENV ?? join(root, ".venv")), ["-c", code, join(trial, "designs"), join(trial, "settings"), title, program], { cwd: root, encoding: "utf8" }).trim();
}

test("a design is drawn, and quitting meanwhile asks first", { skip: PACKED !== undefined }, async () => {
  const trial = folder();
  // A warm drawing process can finish a plain box between the busy check and the quit request.
  // Cut a pattern of holes so both checks happen while the design is still being drawn.
  const design = drawnBefore(trial, "Name tag for a bag", `from build123d import *

PARAMS = {"side": {"value": 20, "min": 20, "max": 40, "step": 1, "label": "Side"}}

def build(p):
    tag = Box(p["side"], 20, 3)
    for x in range(-8, 9, 2):
        for y in range(-6, 7, 3):
            tag -= Pos(x, y) * Cylinder(0.6, 5)
    return tag
`);
  const { app, page } = await start(trial);
  const draw = (side) => post(page, "/api/resize", { design, number: 1, sizes: { side } }).catch(() => undefined);
  const drawing = draw(30);
  await until("the drawing", () => page.evaluate(async () => (await (await fetch("/api/health")).json()).data.busy));
  await app.evaluate(({ app }) => app.quit());
  await until("the question", () => app.evaluate(() => globalThis.asked.length === 1));
  assert.equal(await drawing.then((answer) => answer?.ok), true); // "Keep going"
  await page.reload();
  await page.getByRole("list", { name: "Recent" }).getByRole("button", { name: /^Name tag for a bag/ }).click();
  await page.getByRole("button", { name: "Version 2" }).first().waitFor();
  await page.getByRole("button", { name: "Show the list" }).waitFor();
  await wait(1200);
  await picture(page, "3-design");

  const cores = all().filter(({ command }) => command.includes(join(trial, "designs"))).map(({ id }) => id); // before it draws: on Windows this takes seconds
  const health = () => page.evaluate(async () => (await (await fetch("/api/health")).json()).data);
  let [said, side, underway] = ["nothing yet", 35, false];
  const again = () => {
    [side, underway] = [side === 35 ? 34 : 35, true];
    void draw(side).then((answer) => ([said, underway] = [JSON.stringify(answer ?? "no answer").slice(0, 300), false]));
  };
  await until("the second drawing", async () => (underway || again(), (await health()).busy), 20_000, async () => { // in a box that was opened ahead one can be over between two looks, and then the next one begins
    const { busy, draws, why_not } = await health();
    return `The drawing said ${said}. Open Maker says ${JSON.stringify({ busy, draws, why_not })}. Its programs: ${JSON.stringify(all().filter(({ id, parent }) => cores.includes(id) || cores.includes(parent)))}`;
  });
  const boxes = await until("the box it is drawn in", () => { const found = all().filter(({ id, parent }) => cores.includes(parent) && !cores.includes(id)).map(({ id }) => id); return found.length ? found : null; });
  await app.evaluate(() => void (globalThis.answer = 1)); // "Stop and quit"
  const ended = new Promise((done) => app.process().once("exit", done));
  await app.evaluate(({ app }) => app.quit()).catch(() => undefined);
  await ended;
  await until("the end of everything it started", () => !left(trial) && !all().some(({ id }) => boxes.includes(id)), 5000);
});

test("without a window it rests, and comes back with one", { skip: process.platform !== "darwin" }, async () => {
  const { app, page, trial } = await start(folder(), { OPEN_MAKER_REST: "5000" });
  await page.close();
  await wait(700);
  assert.ok(left(trial), "it ended with its window");
  await until("its rest", () => !left(trial));
  await menu(app, "My projects");
  const next = await until("the new window", () => app.windows()[0]);
  await next.getByRole("region", { name: "My projects" }).waitFor({ timeout: 25_000 });
  await app.close();
});

test("the window's buttons stand in the middle of the page's bar, in every window and at every size of the words", { skip: process.platform !== "darwin" }, async () => {
  const { app, page } = await start();
  const size = (width, height) => app.evaluate(({ BrowserWindow }, [width, height]) => BrowserWindow.getAllWindows()[0].setSize(width, height), [width, height]);
  /** Waits until the page is as wide as its window, which on a slow Mac takes a while, and the buttons stand in the middle of its bar. Says what it saw last if they don't. */
  const stand = async (what, more = () => true) => {
    let seen;
    await until(what, async () => {
      const window = await app.evaluate(({ BrowserWindow }) => {
        const [one] = BrowserWindow.getAllWindows();
        return { wide: one.getContentSize()[0], larger: one.webContents.getZoomFactor(), middle: one.getWindowButtonPosition().y + 7 };
      });
      const inside = await page.evaluate(() => ({ wide: window.innerWidth, bar: document.querySelector(".strip").offsetHeight, points: window.devicePixelRatio }));
      seen = { window, page: inside };
      return Math.abs(inside.wide * window.larger - window.wide) <= 2 * window.larger && Math.abs(window.middle - (inside.bar * window.larger) / 2) < 1 && more(window);
    }).catch((error) => { throw new Error(`${error.message}. Last seen: ${JSON.stringify(seen)}`); });
    return seen.window.middle;
  };
  for (const [width, height] of [[1000, 640], [1440, 900], [1920, 1080], [2560, 1300]]) {
    await size(width, height);
    await stand(`the buttons in the middle at ${width}`, ({ wide }) => wide === width);
  }
  const before = await stand("the buttons in the middle");
  for (let time = 0; time < 4; time += 1) await menu(app, "Zoom in");
  await stand("the buttons in the middle of a larger bar", ({ larger, middle }) => larger > 1.4 && middle > before + 5);
  await menu(app, "Actual size");
  await stand("the buttons where they were", ({ larger, middle }) => Math.abs(larger - 1) < 0.01 && Math.abs(middle - before) < 1);

  // a page that hears of its new size late, as on a slow Mac: a small window has a lower bar
  await size(1000, 640);
  const low = await stand("the buttons in a small window");
  const slow = await page.context().newCDPSession(page);
  await slow.send("Emulation.setDeviceMetricsOverride", { width: 1000, height: 640, deviceScaleFactor: 0, mobile: false });
  await size(1440, 900);
  await wait(500);
  await slow.send("Emulation.clearDeviceMetricsOverride");
  await stand("the buttons in the middle once the page has followed", ({ middle }) => middle > low);
  await app.close();
});
