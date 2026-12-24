// A new app: found in the signed list, fetched, checked, tried, and put in the place of the old one. With small stand-ins for the apps, in real
// disk images that are never shown in Finder.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import http from "node:http";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { bring, hindered, itself, look, NAME, newestApp, ours as who } from "../src/new-app.ts";
import { launch, menu, PACKED, until as soon } from "./stand-ins/app.mjs";
import { Ours } from "./stand-ins/release.mjs";

const skip = process.platform !== "darwin";
const folders = [];
after(() => folders.forEach((one) => rmSync(one, { recursive: true, force: true })));
const folder = () => (folders.push(mkdtempSync(join(tmpdir(), "open-maker-new-"))), folders.at(-1));
const get = async (url) => new Response(readFileSync(fileURLToPath(url)));
const until = async (what, look, ms = 15_000) => {
  const seen = () => { try { return look(); } catch { return false; } }; // while one app takes the place of the other there is none for a moment
  for (const end = Date.now() + ms; !seen(); await wait(50)) if (Date.now() > end) throw new Error(`Waited too long for: ${what}`);
};

/** An app that says which one it is. `is`: "bad" doesn't start, "dies" starts for a trial and not afterwards,
 * "misplaced" starts for a trial only where it was fetched to. */
function app(at, version, { is = "", id = "engineering.afterlight.openmaker" } = {}) {
  const place = join(at, NAME);
  mkdirSync(join(place, "Contents", "MacOS"), { recursive: true });
  writeFileSync(join(place, "Contents", "Info.plist"), `<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleIdentifier</key><string>${id}</string><key>CFBundleShortVersionString</key><string>${version}</string><key>CFBundleExecutable</key><string>Open Maker</string><key>CFBundlePackageType</key><string>APPL</string></dict></plist>`);
  const program = join(place, "Contents", "MacOS", "Open Maker");
  writeFileSync(program, `#!/bin/sh
[ "$OPEN_MAKER_ONLY_TRY" = 1 ] && ${is === "misplaced" ? 'case "$0" in */new/*) exit 0 ;; *) exit 1 ;; esac' : `exit ${is === "bad" ? 1 : 0}`}
echo ${version} >> "$OPEN_MAKER_STARTED"
${is === "dies" ? "exit 1" : `echo yes > "$OPEN_MAKER_RUNS"`}
`);
  chmodSync(program, 0o755);
  execFileSync("/usr/bin/codesign", ["--force", "--sign", "-", place], { stdio: "ignore" });
  return place;
}
function image(at, version, more) {
  const held = join(at, `image-${version}`);
  app(held, version, more);
  const file = join(at, `Open-Maker-${version}-mac-${process.arch}.dmg`);
  execFileSync("/usr/bin/hdiutil", ["create", "-quiet", "-ov", "-srcfolder", held, "-volname", "Open Maker", "-format", "UDZO", file]);
  return file;
}
const version = (place) => execFileSync("/usr/bin/plutil", ["-extract", "CFBundleShortVersionString", "raw", "-o", "-", join(place, "Contents", "Info.plist")], { encoding: "utf8" }).trim();

test("the list names the new app for this kind of Mac", () => {
  const [one, two] = ["a".repeat(64), "b".repeat(64)];
  const list = `version 0.2.0\nnumber 5\nwindow 3\nfile ${one} Open-Maker-0.2.0-mac-x64.dmg\nfile ${two} Open-Maker-0.2.0-mac-arm64.dmg\n`;
  assert.deepEqual(newestApp(list, "arm64"), { version: "0.2.0", window: 3, file: "Open-Maker-0.2.0-mac-arm64.dmg", sha256: two });
  assert.equal(newestApp(list, "riscv"), null);
  for (const less of [/^window.*\n/m, /^version.*\n/m]) assert.equal(newestApp(list.replace(less, ""), "arm64"), null); // like the list of 0.1.0
  const installer = readFileSync(join(import.meta.dirname, "../../install.sh"), "utf8");
  assert.match(who(installer).signer, /^open-maker ssh-ed25519 /);
  assert.match(who(installer).from, /^https:\/\/github\.com\/afterlight-engineering\/open-maker\//);
});

test("only a list that we signed counts, and only the app that it names", { skip }, async () => {
  const at = folder();
  const ours = new Ours(join(at, "ours"));
  const dmg = image(at, "0.2.0");
  const release = ours.release("0.2.0", { window: 2, apps: [dmg] });
  const found = await look(get, release.url, ours.signer, process.arch);
  assert.equal(found.window, 2);
  const parts = [];
  mkdirSync(join(at, "coming", "image"), { recursive: true }); // an attempt that broke off, and its image is still open
  execFileSync("/usr/bin/hdiutil", ["attach", "-quiet", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", join(at, "coming", "image"), dmg]);
  const place = await bring(get, release.url, found, join(at, "coming"), (part) => parts.push(part));
  assert.equal(version(place), "0.2.0");
  assert.ok(!existsSync(join(at, "coming", found.file)), "the image is still there");

  const strange = ours.release("0.3.0", { window: 9, apps: [dmg], key: ours.newKey("somebody") });
  await assert.rejects(look(get, strange.url, ours.signer, process.arch), /not a list that we signed/);
  writeFileSync(join(release.folder, found.file), "nonsense");
  await assert.rejects(bring(get, release.url, found, join(at, "coming"), () => {}), /not the app that our list names/);
  await assert.rejects(look(async () => new Response("", { status: 404 }), release.url, ours.signer, process.arch), /Are you online/);
});

test("an app that is another one, was changed, or doesn't start here is not taken", { skip }, async () => {
  const at = folder();
  const ours = new Ours(join(at, "ours"));
  for (const [number, more, says] of [["0.2.0", { id: "com.example.other" }, /another app/], ["0.3.0", { is: "bad" }, /does not start on this Mac/]]) {
    const release = ours.release(number, { window: 2, apps: [image(at, number, more)] });
    const found = await look(get, release.url, ours.signer, process.arch);
    await assert.rejects(bring(get, release.url, found, join(at, "coming"), () => {}), says);
  }
  assert.doesNotMatch(execFileSync("/usr/bin/hdiutil", ["info"], { encoding: "utf8" }), new RegExp(at.split("/").at(-1)), "an image is still open");
});

test("the new one takes its place when the old one has ended, and the old one comes back when that was wrong", { skip }, async () => {
  const at = folder();
  /** The old app ends in the moment after it asked for this. */
  const swap = (name, then, more) => {
    const here = join(at, name);
    const [old, place, coming, started] = [app(join(here, "Applications"), "0.1.0"), app(join(here, "coming", "new"), "0.2.0", more), join(here, "coming"), join(here, "started")];
    const code = `import { swapWhenEnded } from ${JSON.stringify(join(import.meta.dirname, "../src/new-app.ts"))}; swapWhenEnded(...${JSON.stringify([old, place, coming, then])});`;
    execFileSync(process.execPath, ["--input-type=module", "-e", code], { env: { ...process.env, OPEN_MAKER_STARTED: started, OPEN_MAKER_RUNS: join(coming, "runs"), OPEN_MAKER_WAITS: "8" } });
    const says = () => (existsSync(join(coming, "says")) ? readFileSync(join(coming, "says"), "utf8").trim() : "");
    return { old, says, started: () => (existsSync(started) ? readFileSync(started, "utf8").trim().split("\n") : []) };
  };
  const later = swap("later", "");
  await until("the swap", () => later.says() === "swapped");
  assert.equal(version(later.old), "0.2.0");
  const now = swap("now", "run");
  await until("the start", () => now.started().length === 1);
  assert.deepEqual([version(now.old), now.started()], ["0.2.0", ["0.2.0"]]);
  const wrong = swap("wrong", "run", { is: "dies" });
  await until("the old one", () => wrong.says() === "back" && wrong.started().length === 2, 90_000);
  assert.deepEqual([version(wrong.old), wrong.started()], ["0.1.0", ["0.2.0", "0.1.0"]]);
  const nobody = swap("nobody", "", { is: "misplaced" }); // and nobody is there who would start it
  await until("the old one", () => nobody.says() === "back");
  assert.deepEqual([version(nobody.old), nobody.started()], ["0.1.0", []]);
  chmodSync(join(at, "later", "Applications"), 0o555);
  try {
    assert.match(hindered(later.old, at), /only an administrator/);
  } finally {
    chmodSync(join(at, "later", "Applications"), 0o755);
  }
  assert.equal(hindered(now.old, at), "");
  assert.match(hindered("/private/var/folders/x/AppTranslocation/1/d/Open Maker.app", at), /never moved/);
  const [stick, disk] = [join(at, "stick"), join(at, "stick.dmg")];
  mkdirSync(stick);
  execFileSync("/usr/bin/hdiutil", ["create", "-quiet", "-size", "5m", "-fs", "HFS+", "-volname", "stick", disk]);
  execFileSync("/usr/bin/hdiutil", ["attach", "-quiet", "-nobrowse", "-noautoopen", "-mountpoint", stick, disk]);
  try {
    assert.match(hindered(app(stick, "0.1.0"), at), /another disk/);
  } finally {
    execFileSync("/usr/bin/hdiutil", ["detach", "-quiet", "-force", stick]);
  }
  assert.equal(itself(join(now.old, "Contents", "MacOS", "Open Maker")), now.old);
  assert.equal(itself("/usr/local/bin/electron"), null);
  assert.ok(statSync(now.old).isDirectory());
});

test("while something new is fetched the menu says so, and whoever asks hears how far it is", { skip: skip || PACKED !== undefined }, async () => {
  const at = folder();
  const ours = new Ours(join(at, "ours"));
  const inside = ours.app(ours.release("0.1.0", { is: "long" }));
  const { window: number } = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8"));
  const next = ours.release("0.2.0", { is: "long", window: number + 1, apps: [image(at, "0.2.0")] });
  let go;
  const whole = new Promise((done) => (go = done));
  const files = new Map(readdirSync(next.folder).map((name) => [`/${name}`, join(next.folder, name)])); // and nothing else, whatever is asked for
  const github = http.createServer(async (asked, answer) => {
    const what = readFileSync(files.get(asked.url));
    answer.writeHead(200, { "Content-Length": what.length });
    if (!asked.url.endsWith(".dmg")) return answer.end(what);
    const half = Math.ceil(what.length / 2);
    answer.write(what.subarray(0, half));
    await whole;
    return answer.end(what.subarray(half));
  });
  await new Promise((done) => github.listen(0, "127.0.0.1", done));
  after(() => github.closeAllConnections());
  after(() => github.close());
  const old = app(join(at, "Applications"), "0.1.0");
  const { app: window, page } = await launch(join(at, "trial"), { OPEN_MAKER_BRINGS: inside, OPEN_MAKER_FROM: `http://127.0.0.1:${github.address().port}`, OPEN_MAKER_PLACE: old });
  await page.getByText("Version 0.1.0", { exact: true }).waitFor();
  const says = (label) => window.evaluate(({ Menu }, label) => Menu.getApplicationMenu().items.flatMap((one) => one.submenu?.items ?? []).find((one) => one.label === label)?.enabled ?? "not there", label);
  const asked = () => window.evaluate(() => globalThis.asked);

  await window.evaluate(() => void (globalThis.answers = [0, 0, 1, 1])); // Get it, OK, and two times: When I quit
  await menu(window, "Look for a new app…");
  await soon("half of it", async () => (await says("Downloading the new app… 50%")) === false);
  assert.equal(await says("Look for a new app…"), "not there");
  await page.evaluate(() => void (window.location.href = "open-maker:new-app")); // the button in the settings
  await soon("the answer", async () => (await asked()).length === 2);
  assert.equal((await asked())[1], "The new app is being downloaded: 50% so far.");
  go();
  await soon("the new app", async () => (await asked()).length === 3);
  assert.equal(await says("Look for a new app…"), true);
  await menu(window, "Look for a new app…");
  await soon("the same question once more", async () => (await asked()).length === 4);
  assert.deepEqual((await asked()).slice(2), ["The new app is ready.", "The new app is ready."]);

  await page.evaluate(() => void fetch("/api/update", { method: "POST" })); // now Open Maker itself
  await menu(window, "Check for updates…");
  await soon("the word for it", async () => (await says("Downloading a new version…")) === false);
  assert.equal(await says("Check for updates…"), "not there");
  await page.getByText("Version 0.2.0", { exact: true }).waitFor();
  await soon("the menu as it was", async () => (await says("Check for updates…")) === true);
  await window.close();
  await until("the swap", () => version(old) === "0.2.0");
});
