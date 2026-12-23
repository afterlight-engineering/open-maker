import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { whereItIs } from "../src/core.ts";
import { Kept, read } from "../src/kept.ts";
import { whereTo } from "../src/links.ts";

test("only Open Maker's own address stays in the window", () => {
  const home = "http://127.0.0.1:8123/";
  assert.equal(whereTo("http://127.0.0.1:8123/api/health", home), "here");
  for (const web of ["https://afterlight.engineering/custom", "https://127.0.0.1:8123/", "mailto:hello@example.com"]) assert.equal(whereTo(web, home), "browser", web);
  for (const no of ["http://127.0.0.1:8124/", "http://localhost:8123/", "http://example.com/", "file:///etc/hosts", "javascript:alert(1)", "x-apple.systempreferences:", "nonsense", ""]) assert.equal(whereTo(no, home), "nowhere", no);
  assert.equal(whereTo("http://127.0.0.1:8123/", null), "nowhere");
});

test("the ready line has to be Open Maker's, on this computer, and one that this app understands", () => {
  const line = { ready: true, url: "http://127.0.0.1:8123/", version: "0.1.0", api: 1 };
  assert.equal(whereItIs(JSON.stringify(line)), line.url);
  assert.equal(whereItIs(JSON.stringify({ ...line, api: 2 })), "too new");
  for (const wrong of [{ ...line, api: 0 }, { ...line, ready: false }, { ...line, url: "http://example.com:80/" }, { ...line, url: "http://127.0.0.1:8123/x" }, null, 7]) assert.equal(whereItIs(JSON.stringify(wrong)), null);
  assert.equal(whereItIs("Traceback (most recent call last):"), null);
});

test("what the window remembers is kept, and nonsense in its file does no harm", () => {
  const folder = mkdtempSync(join(tmpdir(), "open-maker-kept-"));
  const file = join(folder, "settings.json");
  const kept = new Kept(file);
  const usual = { window: { width: 1440, height: 900 }, port: 0, asked: 0, refused: 0, unfit: 0 };
  assert.deepEqual(kept.now, usual);
  kept.set({ port: 50_123 });
  assert.equal(new Kept(file).now.port, 50_123);
  if (process.platform !== "win32") assert.equal(statSync(file).mode & 0o777, 0o600);
  for (const bad of ["", "null", "[]", "7", '{"window":7,"port":80}', '{"window":{"width":"wide"},"port":70000,"asked":"3","refused":true,"unfit":1.5}']) assert.deepEqual(read(bad), usual, bad);
  // the file of the app before this one had more in it
  writeFileSync(file, '{"ai":"claude-code","site":"auto","window":{"width":1200,"height":800,"x":5,"y":6}}');
  assert.deepEqual(new Kept(file).now, { ...usual, window: { width: 1200, height: 800, x: 5, y: 6 } });
  assert.ok(readFileSync(file, "utf8"));
  rmSync(folder, { recursive: true });
});
