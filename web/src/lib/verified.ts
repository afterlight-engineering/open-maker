import type { Health } from "../api/types";

/** Keep the route in the draft itself so a restored local request stays local. */
export const localEdit = (words: string) => /^\/verify(?:\s|$)/.test(words.trimStart());

export function cannotVerify(health: Health | null, saved: boolean, extra: boolean) {
  if (!health?.verifiedEdits || health.hosted) return "Local edits are unavailable here.";
  if (!saved) return "Open a saved version first.";
  if (extra) return "Remove attachments and selections to edit locally.";
  return "";
}
