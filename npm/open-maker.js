#!/usr/bin/env node
// `npx open-maker`: brings Open Maker to this computer the first time, and starts it from then on.
//
// Open Maker itself is not in this package. It comes from our releases on GitHub, with the same installer as the line in the
// README, and on Windows with the installer of the app. It is only run when our signature says that it is ours.
//
// Whatever is installed is started as it is. Open Maker brings its own updates, so this package has nothing to do with them,
// and never puts an older version over a newer one. It has the number of the Open Maker that came out with it, and brings the newest
// all the same.
//
// It has no dependencies, and nothing of it runs while it is installed.

import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { delimiter, join } from "node:path";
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
  const path = (process.env.PATH ?? "").split(delimiter).filter((folder) => !/[\\/]node_modules[\\/]\.bin$|[\\/]node-gyp-bin$/.test(folder));
  return { ...Object.fromEntries(kept.filter(([name]) => name.toUpperCase() !== "PATH")), PATH: path.join(delimiter) };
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

/** `curl` may be wget, which is what Ubuntu brings. `large`: with a line that shows how far it is, and as long as something comes. */
async function fetched(name, folder, what, curl, large = false) {
  const file = join(folder, name);
  const from = process.env.OPEN_MAKER_FROM || FROM;
  const wget = curl.endsWith("wget");
  const how = wget ? ["-q", "--tries", "3", "--read-timeout", "60", "-O"] : [...(large ? ["-fL", "--progress-bar", "--speed-limit", "1000", "--speed-time", "30"] : ["-fsSL", "--max-time", "120"]), "--retry", "2", "-o"];
  const { code, stopped } = await run(curl, [...how, file, "--connect-timeout", "20", `${from}/${name}`], { stdio: large ? ["ignore", "ignore", "inherit"] : "ignore" });
  if (stopped) throw new Stop("Stopped. Nothing was installed.");
  if (code === (wget ? 8 : 22)) throw new Stop("GitHub has no release of Open Maker right now. Nothing was installed.");
  if (code) throw new Stop(`${what} could not be fetched. Are you online? Nothing was installed.`);
  return file;
}

/** The installer of our newest release, once our signature and its checksum say that it is ours. */
async function installer(which, folder, signedBy, { curl, keygen, large }) {
  const list = readFileSync(await fetched("latest", folder, "The list of versions", curl));
  await fetched("latest.sig", folder, "The signature of the list", curl);
  writeFileSync(join(folder, "signers"), `${signedBy}\n`);
  const signed = await run(keygen, ["-Y", "verify", "-f", join(folder, "signers"), "-I", "open-maker", "-n", "open-maker-release", "-s", join(folder, "latest.sig")], { input: list, stdio: ["pipe", "ignore", "ignore"] });
  if (signed.code === 1) throw new Stop("The ssh-keygen of this system is too old to check our signature, so nothing was installed."); // it doesn't know the question. A wrong signature is 255
  if (signed.code !== 0) throw new Stop("What lies on GitHub is not signed by us, so nothing of it was run. If you used an old copy of this package, try: npx open-maker@latest");
  const [, sha256, name] = list.toString("utf8").split("\n").map((line) => line.split(" ")).find(([kind, , name]) => kind === "file" && which.test(name)) ?? [];
  if (!name) throw new Stop("The newest version has no installer for this computer. Nothing was installed.");
  const file = await fetched(name, folder, "The installer", curl, large);
  if (createHash("sha256").update(readFileSync(file)).digest("hex") !== sha256) throw new Stop("The installer is not the one that we signed, so it was not run.");
  return file;
}

/** `does` gets a folder of its own, which is gone afterwards. */
async function meanwhile(does) {
  const folder = mkdtempSync(join(tmpdir(), "open-maker-"));
  try {
    return await does(folder);
  } finally {
    rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); // the one that was made just now
  }
}

async function install(signedBy) {
  say("Open Maker isn't on this computer yet. It comes now, into the folder .open-maker in your home folder. This takes a minute or two.");
  await meanwhile(async (folder) => {
    const file = await installer(/^install\.sh$/, folder, signedBy, { curl: existsSync("/usr/bin/curl") ? "/usr/bin/curl" : "/usr/bin/wget", keygen: "/usr/bin/ssh-keygen" });
    const { code, stopped } = await run("/bin/sh", [file, "--quiet"], { stdio: ["ignore", 2, 2] });
    if (stopped && code !== 0) throw new Stop("Stopped. Start it again when you like: what was fetched already is kept.");
    if (code) throw new Stop("Open Maker was not installed. What stands above says why.");
  });
  say("Next time, start it the same way: npx open-maker");
}

const FOR_WINDOWS = "https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.exe";
const ofWindows = (...names) => join(process.env.SystemRoot || "C:\\Windows", "System32", ...names);

/** On Windows, Open Maker is an app with an installer of its own. This brings it, looks at it the way it does on a Mac, and starts it. */
async function onWindows(words, arch, signedBy) {
  if (words.length) {
    say("On Windows this command brings Open Maker and starts it, and nothing else: npx open-maker\nNew versions come by themselves. To remove it, use Installed apps in the settings of Windows.");
    return ["--help", "-h"].includes(words[0]) ? 0 : 1;
  }
  const app = join(process.env.LOCALAPPDATA || join(homedir(), "AppData", "Local"), "Programs", "open-maker-app", "Open Maker.exe");
  if (existsSync(app)) {
    const starts = await new Promise((done) => {
      const child = spawn(app, [], { env: surroundings(), detached: true, stdio: "ignore" }); // it goes on when this window is closed
      child.on("error", () => done(false));
      child.on("spawn", () => { child.unref(); done(true); });
    });
    say(starts ? "Open Maker is starting." : "Open Maker is installed, but Windows didn't start it. Try it from the Start menu.");
    return starts ? 0 : 1;
  }
  if (arch !== "x64") throw new Stop("Open Maker needs Windows on an ordinary (x64) processor. Nothing was installed.");
  const [curl, keygen] = [ofWindows("curl.exe"), ofWindows("OpenSSH", "ssh-keygen.exe")];
  if (!existsSync(keygen)) throw new Stop("Windows has no ssh-keygen here, and this command needs it to check our signature. So nothing was installed. It belongs to “OpenSSH Client”, one of the optional features in the settings of Windows.");
  say("Open Maker isn't on this PC yet. It comes now, as an app, about 220 MB. It has no signature that Microsoft knows, so this command compares our own.");
  await meanwhile(async (folder) => {
    const file = await installer(/^Open-Maker-[0-9a-z.]+-windows-x64\.exe$/, folder, signedBy, { curl, keygen, large: true });
    say("It is the one that we signed. Installing it.");
    const { code } = await run(file, [], { stdio: "ignore" });
    if (code !== 0) throw new Stop(`Open Maker was not installed. If Windows stopped it, this command doesn't go around that. The app is also here:\n${FOR_WINDOWS}`);
  });
  say("Open Maker is installed and opens now. Next time you find it in the Start menu, or start it with: npx open-maker");
  return 0;
}

export async function main(words, options) {
  try {
    return await does(words, options);
  } catch (error) {
    if (!(error instanceof Stop)) throw error;
    say(error.message);
    return 1;
  }
}

async function does(words, { platform = process.platform, arch = process.arch, user = process.getuid?.(), signedBy = SIGNED_BY } = {}) {
  if (platform === "win32") return onWindows(words, arch, signedBy);
  if (platform !== "darwin" && platform !== "linux") {
    say("Open Maker works on Macs, on Windows and on Linux.\nIt runs programs that an AI wrote, and only does that inside a locked box. For this system it has none yet.");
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
    await install(signedBy);
  }
  const { code, signal } = await run(maker, words, { stdio: "inherit" });
  if (signal) process.kill(process.pid, signal); // ends the way it ended, so that a shell knows
  return code ?? 1;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) process.exitCode = await main(process.argv.slice(2));
