// In place of Open Maker: it says when it is ready, answers only with the secret, and brings a new version of itself. All of it the way
// `open_maker/__main__.py`, `server.py` and `updates.py` do.
import { spawn } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import http from "node:http";
import { join } from "node:path";
import { createInterface } from "node:readline";

const here = import.meta.dirname;
const version = readFileSync(join(here, "VERSION"), "utf8");
const option = (name) => process.argv[process.argv.indexOf(name) + 1];
if (existsSync(join(here, "ends"))) {
  console.error("It ends at once.");
  process.exit(1);
}
if (existsSync(join(here, "taken")) && option("--port") !== "0") {
  console.error(`Port ${option("--port")} is taken.`);
  process.exit(1);
}
if (existsSync(join(here, "hangs"))) await new Promise((done) => setTimeout(done, 600_000));
if (existsSync(join(here, "slow"))) await new Promise((done) => setTimeout(done, 4000));

const update = { on: true, state: "", says: "" };
let [busy, again, secret] = [false, false, null];
const end = () => {
  if (again) console.log(JSON.stringify({ again: true }));
  process.exit();
};
const install = () => {
  update.state = "working";
  const running = spawn("/bin/sh", [join(here, "install.sh"), "--quiet"], { stdio: ["ignore", "pipe", "pipe"] });
  for (const from of [running.stdout, running.stderr]) from.on("data", (piece) => (update.says = piece.toString().trim().split("\n").at(-1)));
  running.on("close", (code) => {
    update.state = code === 0 ? "ready" : "failed";
    if (code !== 0) return;
    again = true;
    const wait = setInterval(() => {
      if (busy) return; // the AI may end what it is doing
      clearInterval(wait);
      end();
    }, 50);
  });
};
const server = http.createServer((asked, answer) => {
  if (secret && asked.headers["x-afterlight-app"] !== secret) return answer.writeHead(403).end();
  const does = { "/api/update": install, "/api/works": () => (busy = true), "/api/done": () => (busy = false), "/api/off": () => (update.on = false) }[asked.url];
  if (does) does();
  if (asked.url === "/") return answer.writeHead(200, { "Content-Type": "text/html" }).end(`<nav aria-label="Open Maker">Version ${version}</nav>`);
  const data = asked.url === "/api/designs" ? { designs: [] } : { version, busy, update };
  return answer.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify({ ok: true, data }));
});
createInterface(process.stdin).once("line", (line) => (secret = line)).once("close", end);
process.on("SIGTERM", end);
server.once("error", () => {
  console.error(`Port ${option("--port")} is taken.`);
  process.exit(1);
});
server.listen(Number(option("--port")), "127.0.0.1", () => {
  writeFileSync(join(process.env.OPEN_MAKER_HOME, "on-trial"), "");
  console.log(JSON.stringify({ ready: true, url: `http://127.0.0.1:${server.address().port}/`, version, api: existsSync(join(here, "too-new")) ? 2 : 1 }));
});
