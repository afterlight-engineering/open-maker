#!/usr/bin/env node
// `npx open-maker`: brings Open Maker to this computer the first time, a Mac or one with Linux, and starts it from then on.
//
// Open Maker itself is not in this package. It comes from our releases on GitHub, with the same installer as the line in the
// README. That installer is only run when our signature says that it is ours, and then checks for itself what it fetches.
//
// Whatever is installed is started as it is. Open Maker brings its own updates, so this package has nothing to do with them,
// never puts an older version over a newer one, and hardly ever changes. Its number is its own.
//
// It has no dependencies, and nothing of it runs while it is installed.

import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const FROM = "https://github.com/afterlight-engineering/open-maker/releases/latest/download";
/** Who signs our releases. The same key stands in install.sh, and a test compares the two. */
export const SIGNED_BY = "open-maker ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOnI+Ycu+5qiyi0is+69PuuVOXrZBGmRjp3PnmLp4NP0";

const HELP = `Open Maker: design real things with your own AI, on your own computer.

  npx open-maker            brings it the first time, and starts it
  npx open-maker connect    lets Codex, Cursor and other agents use it
  npx open-maker update     brings the newest version
  npx open-maker back       goes back to the version before
  npx open-maker remove     puts the program into the Trash. Your designs stay

It lives in the folder .open-maker in your home folder. https://github.com/afterlight-engineering/open-maker`;

/** These say something to people. Not to standard output: with `mcp` an agent reads that. */
const say = (words) => process.stderr.write(`${words}\n`);

class Stop extends Error {}

/** Without what npm and npx add for their own programs. What Open Maker starts, such as your AI, finds your settings. */
function surroundings() {
  const kept = Object.entries(process.env).filter(([name]) => !/^npm_/i.test(name) && name !== "INIT_CWD");
  const path = (process.env.PATH ?? "").split(":").filter((folder) => !/\/node_modules\/\.bin$|\/node-gyp-bin$/.test(folder));
  return { ...Object.fromEntries(kept), PATH: path.join(":") };
}

/** Runs a program to its end. Ctrl+C reaches it by itself, and this one waits until it has ended properly. `stopped`: somebody told it to end. */
function run(program, words, { input, ...options } = {}) {
  return new Promise((done) => {
    const child = spawn(program, words, { env: surroundings(), ...options });
    let stopped = false;
    const tells = ["SIGTERM", "SIGHUP"].map((name) => [name, () => { stopped = true; child.kill(name); }]);
    const waits = () => { stopped = true; };
    process.on("SIGINT", waits);
    for (const [name, tell] of tells) process.on(name, tell);
    const over = (code, signal) => {
      process.off("SIGINT", waits);
      for (const [name, tell] of tells) process.off(name, tell);
      done({ code, signal, stopped: stopped || signal !== null });
    };
    child.on("error", () => over(127, null));
    child.on("exit", over);
    child.stdin?.on("error", () => {}); // it ended before it had read everything
    child.stdin?.end(input);
  });
}

async function fetched(name, folder, what) {
  const file = join(folder, name);
  const from = process.env.OPEN_MAKER_FROM || FROM;
  const curl = existsSync("/usr/bin/curl"); // Ubuntu brings wget instead
  const { code, stopped } = curl
    ? await run("/usr/bin/curl", ["-fsSL", "--retry", "2", "--connect-timeout", "20", "--max-time", "120", `${from}/${name}`, "-o", file], { stdio: "ignore" })
    : await run("/usr/bin/wget", ["-q", "--tries", "3", "--connect-timeout", "20", "--read-timeout", "60", "-O", file, `${from}/${name}`], { stdio: "ignore" });
  if (stopped) throw new Stop("Stopped. Nothing was installed.");
  if (code === (curl ? 22 : 8)) throw new Stop("GitHub has no release of Open Maker right now. Nothing was installed.");
  if (code) throw new Stop(`${what} could not be fetched. Are you online? Nothing was installed.`);
  return readFileSync(file);
}

async function install(signedBy) {
  say("Open Maker isn't on this computer yet. It comes now, into the folder .open-maker in your home folder. This takes a minute or two.");
  const folder = mkdtempSync(join(tmpdir(), "open-maker-"));
  try {
    const list = await fetched("latest", folder, "The list of versions");
    await fetched("latest.sig", folder, "The signature of the list");
    writeFileSync(join(folder, "signers"), `${signedBy}\n`);
    const signed = await run("/usr/bin/ssh-keygen", ["-Y", "verify", "-f", join(folder, "signers"), "-I", "open-maker", "-n", "open-maker-release", "-s", join(folder, "latest.sig")], { input: list, stdio: ["pipe", "ignore", "ignore"] });
    if (signed.code !== 0) throw new Stop("What lies on GitHub is not signed by us, so nothing of it was run. If you used an old copy of this package, try: npx open-maker@latest");
    const installer = await fetched("install.sh", folder, "The installer");
    const named = list.toString("utf8").split("\n").map((line) => line.split(" ")).find(([kind, , name]) => kind === "file" && name === "install.sh");
    if (createHash("sha256").update(installer).digest("hex") !== named?.[1]) throw new Stop("The installer is not the one that we signed, so it was not run.");
    const { code, stopped } = await run("/bin/sh", [join(folder, "install.sh"), "--quiet"], { stdio: ["ignore", 2, 2] });
    if (stopped && code !== 0) throw new Stop("Stopped. Start it again when you like: what was fetched already is kept.");
    if (code) throw new Stop("Open Maker was not installed. What stands above says why.");
  } finally {
    rmSync(folder, { recursive: true, force: true }); // the one that was made a few lines above
  }
  say("Next time, start it the same way: npx open-maker");
}

const FOR_WINDOWS = "https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.exe";

export async function main(words, { platform = process.platform, user = process.getuid?.(), signedBy = SIGNED_BY } = {}) {
  if (platform !== "darwin" && platform !== "linux") {
    say(platform === "win32" ? `This command is for Macs and for Linux. For Windows, Open Maker is an app, in its first version. Download it here:\n${FOR_WINDOWS}` : "Open Maker works on Macs, on Windows and on Linux.\nIt runs programs that an AI wrote, and only does that inside a locked box. For this system it has none yet.");
    return 1;
  }
  if (user === 0) {
    say("Please start it without sudo. Open Maker needs no administrator, and lives in your own home folder.");
    return 1;
  }
  const home = join(process.env.HOME || homedir(), ".open-maker");
  const maker = join(home, "open-maker");
  if (!existsSync(maker) || !existsSync(join(home, "current", "start"))) {
    if (["--help", "-h"].includes(words[0])) {
      say(HELP);
      return 0;
    }
    if (["remove", "back", "update", "disconnect", "--version"].includes(words[0])) {
      say("Open Maker isn't on this computer yet. This brings it: npx open-maker");
      return 1;
    }
    try {
      await install(signedBy);
    } catch (error) {
      if (!(error instanceof Stop)) throw error;
      say(error.message);
      return 1;
    }
  }
  const { code, signal } = await run(maker, words, { stdio: "inherit" });
  if (signal) process.kill(process.pid, signal); // ends the way it ended, so that a shell knows
  return code ?? 1;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) process.exitCode = await main(process.argv.slice(2));
