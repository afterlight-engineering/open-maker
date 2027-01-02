import type { AboutAI } from "../api/types";
import { isHosted } from "../lib/hosted";

/** The app says so in its user agent. In a browser this is undefined. */
export const APP = !/OpenMakerApp/.test(navigator.userAgent) ? undefined : /Mac/i.test(navigator.userAgent) ? "mac" : "windows";

/** The key that goes with a letter. */
export const WITH = /Mac/i.test(navigator.userAgent) ? "⌘" : "Ctrl";

/** What the program that shows files is called here. */
export const FILES = /Mac/i.test(navigator.userAgent) ? "Finder" : /Windows/i.test(navigator.userAgent) ? "Explorer" : "your files";

/** Where the system puts what is thrown away. */
export const BIN = /Windows/i.test(navigator.userAgent) ? "Recycle Bin" : "Trash";

/** The switch in the settings. An AI names it by these words when a search would help and it is off (open_maker/ai/looking_up.py). */
export const SWITCH = "Let it look things up on the web";

/** What goes where when they look something up, as it stands in "What leaves this computer". The last one is ours, on a server. */
const WEB: Record<string, string> = {
  "claude-code": "What Claude Code searches for goes to Anthropic, and on to a search service. What you wrote could be among the words. It can open pages that a search has found, and nothing else. Those websites see your internet address, as when you visit them. The chat shows each search and each page. If it may know files or notes of yours, or if a design comes from somebody else, you’re asked before it searches and before it opens a website. While you allow the programs of a plugin, you’re always asked before it searches.",
  codex: "What Codex searches for goes to OpenAI. What you wrote could be among the words. OpenAI says that it reads pages in its own copy of the web, so the websites don’t hear of it. The chat shows each search and each page. If it may know files or notes of yours, or if a design comes from somebody else, you’re asked once for that design. While you allow the programs of a plugin, it doesn’t search.",
  "api-key": "What Claude searches for goes to Anthropic, and on to a search service. What you wrote could be among the words. It opens no websites, and the chat shows each search. If it may know files or notes of yours, or if a design comes from somebody else, you’re asked once for that design. Anthropic bills you one US cent for each, and what it finds counts as text that Claude reads.",
  included: "What it searches for goes to the AI, and on to a search service. What you wrote could be among the words. It opens no websites, and the chat shows each search. If it may know files or notes of yours, or if a design comes from somebody else, you’re asked once for that design.",
};

/** The one thing about it that has to stand beside the switch. */
const ABOUT_IT: Record<string, string> = {
  "claude-code": "If it may know files or notes of yours, you’re asked before it searches.",
  codex: "If it may know files or notes of yours, you’re asked first. While you allow the programs of a plugin, it doesn’t search.",
  "api-key": "If it may know files or notes of yours, you’re asked first. Anthropic bills you one US cent for each search, and what it finds counts as text that Claude reads.",
};

/** OpenAI itself, also where it answers for one part of the world. One may save it, and reads this. The chat says the same when a model refuses (open_maker/ai/openai_api.py). */
export const AT_OPENAI = /^https?:\/\/(?:[a-z-]+\.)?api\.openai\.com(?![\w.-])/i;
export const TOO_NEW = "OpenAI’s current models need a newer API that Open Maker doesn’t support yet. Use Codex for OpenAI models.";

/** When it can't. The switch is for the three above, and changes nothing for another agent. */
const CANT: Record<string, string> = {
  "claude-code": "This Claude Code works in another way than Open Maker knows, so it looks nothing up here.",
  codex: "This Codex works in another way than Open Maker knows, so it looks nothing up here.",
  "api-key": "Anthropic doesn’t let Claude search the web with this key and this model. If that has changed, switch this off and on again.",
  included: "This model can’t search the web right now.",
  openai: "Open Maker gives an OpenAI-compatible API no way to search the web. Whether its AI looks something up by itself is up to whoever runs it.",
};
const another = (name: string) => `This switch is for Claude Code, Codex and the Anthropic API. ${name} can have web tools of its own. It asks you before it uses them, unless its own settings allow them.`;
const which = (ai: AboutAI) => (isHosted() && !ai.can_forget ? "included" : ai.id);

/** Beside the switch: short, and only what counts for the AI in use. */
export function besideTheSwitch(ais: AboutAI[]): string {
  const chosen = ais.find((ai) => ai.chosen);
  const about = chosen && !chosen.looks_up ? [CANT[which(chosen)] ?? another(chosen.name)] : [chosen && ABOUT_IT[which(chosen)], `What goes where stands under “${isHosted() ? "Storage" : "What leaves this computer"}”.`];
  return ["It can find a bulb that you can buy, or how big a phone is, and the chat shows each search.", ...about].filter(Boolean).join(" ");
}

/** `on`: the switch. */
export function onTheWeb(ais: AboutAI[], on = true): string {
  const chosen = ais.find((ai) => ai.chosen);
  if (!chosen) return "There is no AI yet that could.";
  const its = WEB[which(chosen)];
  if (!its) return CANT[which(chosen)] ?? another(chosen.name);
  if (!on) return "Nothing. It’s switched off.";
  return (chosen.looks_up ? its : CANT[which(chosen)]) ?? "";
}
