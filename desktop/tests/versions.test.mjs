// One Open Maker for the app and the Terminal: how it comes, how it is brought up to date, and what happens when a version is no good. With the
// real installer, small stand-ins for the versions, and no internet.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import http from "node:http";
import { join } from "node:path";
import { test } from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import { folder, launch, menu, PACKED, picture, until, WINDOWS } from "./stand-ins/app.mjs";
import { Ours, Person, UV } from "./stand-ins/release.mjs";

const NOWHERE = "http://127.0.0.1:9";
const MAC = process.platform === "darwin";
const skip = PACKED !== undefined || WINDOWS; // there Open Maker lies in the app itself, and tests/test_update_windows.py tries what is new
const here = MAC ? "Mac" : "computer";

/** Somebody who opens an app that brings `release`. `from`: what lies on GitHub by now. */
async function open(trial, inside, from = NOWHERE, more = {}) {
  const { app, page } = await launch(trial, { OPEN_MAKER_BRINGS: inside, OPEN_MAKER_FROM: from.url ?? from, ...more });
  return { app, page };
}
const shows = (page, version) => page.getByText(`Version ${version}`, { exact: true }).waitFor();
const asked = (app) => app.evaluate(() => globalThis.asked);
const post = (page, path) => page.evaluate(async (path) => void (await fetch(path, { method: "POST" })), path);
const setup = () => {
  const trial = folder();
  return { trial, home: join(trial, "home"), ours: new Ours(join(trial, "ours")) };
};

test("the first start needs no internet, and the Terminal has it from then on, too", { skip }, async () => {
  const { trial, home, ours } = setup();
  const first = ours.release("0.1.0");
  const inside = ours.app(first);
  // the way a downloaded app has it: macOS would start nothing that keeps this mark
  if (MAC) execFileSync("/usr/bin/xattr", ["-r", "-w", "com.apple.quarantine", "0081;65000000;Safari;11111111-2222-3333-4444-555555555555", inside]);
  const { app, page } = await open(trial, inside);
  await page.getByText("Getting Open Maker ready").waitFor({ timeout: 5000 }).catch(() => undefined);
  await shows(page, "0.1.0");
  const person = new Person(home);
  assert.equal(person.uses, "0.1.0");
  assert.equal(person.trial, ""); // it runs
  assert.equal(person.prepared, "1"); // `uv` was told to ask nobody: days after the app was made it would want to
  if (MAC) assert.doesNotMatch(execFileSync("/usr/bin/xattr", ["-r", person.folder], { encoding: "utf8" }), /quarantine/);
  await app.close();
  assert.match(execFileSync("/bin/sh", [join(first.folder, "install.sh")], { env: { HOME: home, PATH: "/usr/bin:/bin", OPEN_MAKER_FROM: first.url }, encoding: "utf8" }), /You have the newest version, 0\.1\.0/);
  const again = await open(trial, inside);
  await shows(again.page, "0.1.0");
  assert.equal(readdirSync(join(person.folder, "versions")).length, 1);
  await again.app.close();
});

test("the app for Linux needs no signature inside, and what comes later does", { skip: process.platform !== "linux" }, async () => {
  const { trial, home, ours } = setup();
  const inside = ours.app(ours.release("0.1.0"));
  rmSync(join(inside, "latest.sig")); // GitHub makes the app, and doesn't have our key
  const later = ours.release("0.2.0");
  const { app, page } = await open(trial, inside, later);
  await shows(page, "0.1.0");
  await post(page, "/api/update");
  await shows(page, "0.2.0");
  assert.equal(new Person(home).uses, "0.2.0");
  await app.close();
});

test("what the app doesn't bring may come from the internet", { skip }, async () => {
  const { trial, home, ours } = setup();
  const { app, page } = await open(trial, ours.app(ours.release("0.1.0", { is: "missing" })));
  await shows(page, "0.1.0");
  assert.equal(new Person(home).prepared, "1\n0");
  await app.close();
});

test("whoever has it from the Terminal keeps that one, and the app brings only what it can't see", { skip }, async () => {
  const { trial, home, ours } = setup();
  const release = ours.release("0.1.0");
  const person = new Person(home, release);
  assert.ok(!existsSync(join(person.folder, "shared", `uv-${UV}`)));
  const { app, page } = await open(trial, ours.app(release));
  await shows(page, "0.1.0");
  assert.ok(existsSync(join(person.folder, "shared", `uv-${UV}`, "uv")));
  assert.equal(readdirSync(join(person.folder, "versions")).length, 1);
  await app.close();
});

test("the newest one is started, whether it is in the app or on the computer already", { skip }, async () => {
  const { trial, home, ours } = setup();
  const [old, middle, newest] = ["0.1.0", "0.2.0", "0.3.0"].map((version) => ours.release(version));
  const person = new Person(home, middle);
  const older = await open(trial, ours.app(old)); // an app from before, and Open Maker has had an update since
  await shows(older.page, "0.2.0");
  await older.app.close();
  const newer = await open(trial, ours.app(newest)); // a new app, and Open Maker is still as it was
  await shows(newer.page, "0.3.0");
  await newer.app.close();
  person.types("back"); // and somebody who went back stays there
  const back = await open(trial, ours.app(newest));
  await shows(back.page, "0.2.0");
  await back.app.close();
});

test("the button in the page brings a new version, and waits until the AI is done", { skip }, async () => {
  const { trial, home, ours } = setup();
  const [first, second] = [ours.release("0.1.0"), ours.release("0.2.0")];
  const { app, page } = await open(trial, ours.app(first), second);
  await shows(page, "0.1.0");
  await post(page, "/api/works");
  await post(page, "/api/update");
  const person = new Person(home);
  await until("the new version, in place", () => person.uses === "0.2.0");
  await wait(1000);
  await shows(page, "0.1.0"); // it goes on until the AI has finished
  await post(page, "/api/done");
  await shows(page, "0.2.0");
  assert.equal(person.trial, "");
  assert.equal((await fetch(page.url())).status, 403, "the new version answers anybody");
  assert.deepEqual(await asked(app), []);
  await app.close();
});

test("a new version that passes its trial and doesn't start gives way to the one before, and one hears of it", { skip }, async () => {
  const { trial, home, ours } = setup();
  const [first, second] = [ours.release("0.1.0"), ours.release("0.2.0", { is: "ends" })];
  const inside = ours.app(first);
  const { app, page } = await open(trial, inside, second);
  await shows(page, "0.1.0");
  await post(page, "/api/update");
  await until("the news", async () => (await asked(app)).length === 1);
  assert.deepEqual(await asked(app), [`Version 0.2.0 did not start on this ${here}`]);
  assert.equal(await app.evaluate(() => globalThis.told.detail), "Open Maker is back at version 0.1.0. Your designs are as they were.");
  await shows(page, "0.1.0");
  assert.equal(new Person(home).uses, "0.1.0");
  await app.close();
});

test("a version that can't draw, or that we did not sign, changes nothing", { skip }, async () => {
  const { trial, home, ours } = setup();
  const first = ours.release("0.1.0");
  const { app, page } = await open(trial, ours.app(first), ours.release("0.2.0", { is: "broken" }));
  await shows(page, "0.1.0");
  const says = () => page.evaluate(async () => (await (await fetch("/api/health")).json()).data.update);
  await post(page, "/api/update");
  await until("the refusal", async () => (await says()).state === "failed");
  assert.ok((await says()).says.includes(`did not work on this ${here}. Nothing was changed`));
  await app.close();
  const strange = await open(trial, ours.app(first), ours.release("6.6.6", { key: ours.newKey("somebody") }));
  await shows(strange.page, "0.1.0");
  await post(strange.page, "/api/update");
  await until("the refusal", () => strange.page.evaluate(async () => (await (await fetch("/api/health")).json()).data.update.says.includes("not signed by us")));
  assert.equal(new Person(home).uses, "0.1.0");
  await strange.app.close();
});

test("an app that is damaged says why it can't begin, and one that is there already goes on", { skip }, async () => {
  const { trial, home, ours } = setup();
  const [first, second] = [ours.release("0.1.0"), ours.release("0.2.0")];
  const damaged = ours.app(second);
  writeFileSync(join(damaged, "open-maker-0.2.0.tar.gz"), "nonsense");
  const { app, page } = await open(trial, damaged);
  await page.getByText("What was fetched is not version 0.2.0. Nothing was changed.").waitFor();
  await picture(page, "4-damaged");
  assert.match(readFileSync(join(trial, "open-maker.log"), "utf8"), /install\.sh --quiet\nFetching version 0\.2\.0\nWhat was fetched is not version 0\.2\.0/);
  await app.close();
  new Person(home, first);
  const going = await open(trial, damaged);
  await shows(going.page, "0.1.0");
  await going.app.close();
});

test("whoever quits while it is installed finds it begun anew the next time", { skip }, async () => {
  const { trial, home, ours } = setup();
  const inside = ours.app(ours.release("0.1.0", { is: "long" }));
  const { app } = await open(trial, inside);
  const versions = join(home, ".open-maker", "versions");
  const tries = () => readdirSync(versions).map((one) => readFileSync(join(versions, one, "prepared"), "utf8"));
  await until("the installer", () => tries()[0] === "1\n");
  const ended = new Promise((done) => app.process().once("exit", done));
  await app.evaluate(({ app }) => app.quit()).catch(() => undefined);
  await ended;
  await until("its lock is gone", () => !existsSync(join(home, ".open-maker", ".installing")));
  await wait(500);
  assert.deepEqual(tries(), ["1\n"]); // and not once more behind their back
  const again = await open(trial, inside);
  await shows(again.page, "0.1.0");
  await again.app.close();
});

test("however often the page is loaded again meanwhile, it is installed once", { skip }, async () => {
  const { trial, home, ours } = setup();
  const { app, page } = await open(trial, ours.app(ours.release("0.1.0", { is: "long" })));
  const versions = join(home, ".open-maker", "versions");
  await until("the installer", () => readdirSync(versions).length === 1);
  for (let time = 0; time < 3; time += 1) await menu(app, "Load the page again");
  await shows(page, "0.1.0");
  assert.equal(new Person(home).prepared, "1");
  await app.close();
});

test("a lock that was left behind doesn't stand in the way", { skip }, async () => {
  const { trial, home, ours } = setup();
  const lock = join(home, ".open-maker", ".installing");
  mkdirSync(lock, { recursive: true });
  utimesSync(lock, 0, 0); // of a Mac that went off in the middle
  const { app, page } = await open(trial, ours.app(ours.release("0.1.0")));
  await shows(page, "0.1.0");
  await app.close();
  mkdirSync(lock);
  const before = Date.now();
  const busy = await open(trial, ours.app(ours.release("0.2.0"))); // somebody is at it right now, and there is one to start
  await shows(busy.page, "0.1.0");
  assert.ok(Date.now() - before < 15_000);
  await busy.app.close();
  writeFileSync(join(home, ".open-maker", "shared", "unpacking"), "999999"); // an app that broke off
  const later = await open(trial, ours.app(ours.release("0.3.0")));
  await shows(later.page, "0.3.0");
  await later.app.close();
});

test("a version in the app that doesn't work here is not tried at every start", { skip }, async () => {
  const { trial, home, ours } = setup();
  const person = new Person(home, ours.release("0.1.0"));
  const inside = ours.app(ours.release("0.2.0", { is: "broken" }));
  const tries = () => readdirSync(join(person.folder, "versions")).filter((one) => one.startsWith("0.2.0")).map((one) => readFileSync(join(person.folder, "versions", one, "prepared"), "utf8"));
  for (const _ of [1, 2]) {
    const { app, page } = await open(trial, inside);
    await shows(page, "0.1.0");
    await app.close();
    assert.deepEqual(tries(), ["1\n0\n"]);
  }
});

test("a new version that hangs gives way as well", { skip }, async () => {
  const { trial, ours } = setup();
  const [first, second] = [ours.release("0.1.0"), ours.release("0.2.0", { is: "hangs" })];
  const { app, page } = await open(trial, ours.app(first), second, { OPEN_MAKER_PATIENCE: "4000" });
  await shows(page, "0.1.0");
  await post(page, "/api/update");
  await until("the news", async () => (await asked(app)).length === 1, 40_000);
  assert.deepEqual(await asked(app), [`Version 0.2.0 did not start on this ${here}`]);
  await shows(page, "0.1.0");
  await app.close();
});

test("two that install at the same moment do it one after the other", { skip }, async () => {
  const { trial, home, ours } = setup();
  const release = ours.release("0.1.0");
  mkdirSync(join(home, ".open-maker", ".installing"), { recursive: true }); // somebody typed it in the Terminal a moment ago
  const { app, page } = await open(trial, ours.app(release));
  await wait(2500);
  assert.ok(!existsSync(join(home, ".open-maker", "current")));
  rmSync(join(home, ".open-maker", ".installing"), { recursive: true });
  await shows(page, "0.1.0");
  await app.close();
});

test("what isn't the new version's fault doesn't count against it", { skip }, async () => {
  const { trial, home, ours } = setup();
  const [first, second] = [ours.release("0.1.0"), ours.release("0.2.0", { is: "slow" })];
  const person = new Person(home, first);
  writeFileSync(join(person.folder, "on-trial"), ""); // it has run
  person.installs(second);
  assert.equal(person.trial, "new");
  const inside = ours.app(first);
  const { app } = await open(trial, inside);
  await until("its start", () => person.trial === "begun");
  const ended = new Promise((done) => app.process().once("exit", done));
  await app.evaluate(({ app }) => app.quit()).catch(() => undefined); // they changed their mind
  await ended;
  assert.equal(person.trial, "new");
  const server = http.createServer((_asked, answer) => answer.end("other"));
  await new Promise((done) => server.listen(0, "127.0.0.1", done)); // and now somebody else has its port
  writeFileSync(join(trial, "window", "settings.json"), JSON.stringify({ port: server.address().port }));
  const again = await open(trial, inside);
  await shows(again.page, "0.2.0");
  server.close();
  await again.app.close();
  person.installs(ours.release("0.3.0", { is: "taken" })); // and here somebody takes it in the last moment
  const taken = await open(trial, inside);
  await shows(taken.page, "0.3.0");
  await taken.app.close();
});

test("an Open Maker that is too new for this app says so, and offers the new app", { skip }, async () => {
  const { trial, home, ours } = setup();
  const first = ours.release("0.1.0");
  new Person(home, ours.release("0.9.0", { is: "too-new" }));
  const { app, page } = await open(trial, ours.app(first), ours.release("0.9.1"));
  await page.getByText("This Open Maker needs a newer app.").waitFor();
  await page.getByRole("link", { name: "Get the new app" }).waitFor();
  await app.close();
});

test("the app can be moved, and two at once are one", { skip }, async () => {
  const { trial, home, ours } = setup();
  const release = ours.release("0.1.0");
  const inside = ours.app(release);
  const { app, page } = await open(trial, inside);
  await shows(page, "0.1.0");
  const second = await launch(trial, { OPEN_MAKER_BRINGS: inside }).then(() => "a second one", () => "ended");
  assert.equal(second, "ended");
  await shows(page, "0.1.0");
  await app.close();
  const moved = join(trial, "another folder");
  cpSync(inside, moved, { recursive: true });
  rmSync(inside, { recursive: true });
  const again = await open(trial, moved);
  await shows(again.page, "0.1.0");
  assert.equal(readFileSync(join(home, ".open-maker", "current", "VERSION"), "utf8"), "0.1.0");
  await again.app.close();
});

test("the menu asks whether there is a new app", { skip: skip || !MAC }, async () => {
  const { trial, ours } = setup();
  const first = ours.release("0.1.0");
  const { app, page } = await open(trial, ours.app(first), ours.release("0.2.0", { window: 1 }));
  await shows(page, "0.1.0");
  await menu(app, "Look for a new app…");
  await until("the answer", async () => (await asked(app)).length === 1);
  assert.deepEqual(await asked(app), ["You have the newest app."]);
  await app.close();
  const offline = await open(trial, ours.app(first));
  await shows(offline.page, "0.1.0");
  await menu(offline.app, "Look for a new app…");
  await until("the answer", async () => (await asked(offline.app)).length === 1);
  assert.deepEqual(await asked(offline.app), ["It could not be found out whether there is a new app."]);
  await offline.app.close();
});
