// Lets Claude use the Open Maker that is installed on this computer.
//
// Open Maker brings its own MCP server, `open-maker mcp`. This file finds it, starts it, and has nothing more to do: Claude speaks with
// Open Maker itself. If Open Maker isn't here, this file answers in its place and says where to get it.
//
// It downloads nothing, installs nothing, sends nothing and has no dependencies.

import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";

const PAGE = "https://open-maker.app/";
const SPOKEN = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]; // the revisions of MCP, the newest first
const TOOL = "how_to_get_open_maker";

/** The program and its words, or nothing if Open Maker isn't installed. These are the only two places where its installers put it. */
function installed() {
  if (process.platform === "win32") {
    const programs = join(process.env.LOCALAPPDATA || join(homedir(), "AppData", "Local"), "Programs");
    const python = join(programs, "open-maker-app", "resources", "open-maker", "python", "python.exe");
    // Not `open_maker_where`: that is for a start of the app, and would count this as the trial of a new version.
    return existsSync(python) ? [python, "-I", "-m", "open_maker", "mcp"] : undefined;
  }
  const command = join(homedir(), ".open-maker", "open-maker");
  return existsSync(command) ? [command, "mcp"] : undefined;
}

/** What the person has to do, in words that Claude can pass on. */
function advice() {
  if (installed()) return "Open Maker is installed now. Its tools are there as soon as a new session starts.";
  if (process.platform === "darwin" && existsSync("/Applications/Open Maker.app")) {
    return "The Open Maker app is on this Mac, but was never opened. Once it has been opened, its tools are there in the next session.";
  }
  if (process.platform === "darwin" || process.platform === "win32") {
    return `Open Maker isn't installed on this computer. It is a free app, and this plugin needs it. The person can get it here: ${PAGE}\nOnce it is installed and was opened, its tools are there in the next session.`;
  }
  // Claude may have started this in its own cloud, which is a Linux, and not on the computer of the person.
  return `Open Maker isn't installed on this computer. If this is a session in the cloud, the person opens the Claude app on the computer where Open Maker is, leaves it open, and starts a new conversation. This page says for which systems there is an Open Maker: ${PAGE}`;
}

function answer(method, given) {
  if (method === "initialize") {
    return {
      protocolVersion: SPOKEN.includes(given?.protocolVersion) ? given.protocolVersion : SPOKEN[0],
      capabilities: { tools: {} },
      serverInfo: { name: "open-maker", title: "Open Maker", version: "0" }, // no Open Maker, no version
      instructions: advice(),
    };
  }
  if (method === "ping") return {};
  if (method === "tools/list") {
    return {
      tools: [{
        name: TOOL,
        title: "How to get Open Maker",
        description: "Says whether Open Maker is installed on this computer, and where the person can get it. For use when they want something designed for 3D printing with Open Maker.",
        inputSchema: { type: "object", additionalProperties: false, properties: {} },
        annotations: { title: "How to get Open Maker", readOnlyHint: true, destructiveHint: false, openWorldHint: false },
      }],
    };
  }
  if (method === "tools/call") {
    const known = given?.name === TOOL;
    return { content: [{ type: "text", text: known ? advice() : `There is no such tool. ${advice()}` }], isError: !known };
  }
  return undefined;
}

/** In place of an Open Maker that isn't there. One message in each line, and the same back. */
function standIn() {
  const say = (id, what) => process.stdout.write(`${JSON.stringify({ jsonrpc: "2.0", id, ...what })}\n`);
  createInterface({ input: process.stdin }).on("line", (line) => {
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      if (line.trim()) say(null, { error: { code: -32700, message: "That was not readable." } });
      return;
    }
    if (message?.id === undefined || typeof message.method !== "string") return; // a notification needs no answer
    const result = answer(message.method, message.params);
    say(message.id, result ? { result } : { error: { code: -32601, message: `Not known here: ${message.method.slice(0, 80)}` } });
  });
}

const found = installed();
if (found) {
  const [program, ...words] = found;
  const maker = spawn(program, words, { stdio: "inherit", windowsHide: true }); // it reads what Claude says, and answers by itself
  maker.on("error", (error) => {
    process.stderr.write(`Open Maker is installed, but could not be started: ${error.message}\n`);
    process.exitCode = 1;
  });
  maker.on("exit", (code) => { process.exitCode = code ?? 1; });
  for (const name of ["SIGINT", "SIGTERM"]) process.on(name, () => maker.kill(name));
} else {
  standIn();
}
