import type { Plugin } from "../../api/types";

const plain = (words: string) => words.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
/** Whole words only: "gear" isn't in "gearbox". Between two of them may stand a dash, and "# kg" is 5 kg, 5kg and 2.5 kg. */
const pattern = (when: string) => when.split("#").map((part, at) => (at ? "\\d+(?:[.,]\\d+)?" + plain(part).replace(/^ +/, "[\\s-]*") : plain(part)).replace(/ +/g, "[\\s-]+")).join("");
const says = (words: string, when: string) => new RegExp(`(?:^|[^\\p{L}\\p{N}])${pattern(when)}(?![\\p{L}\\p{N}])`, "iu").test(words);

/** Does anything on our list answer to these words? That much the page knows without asking for the cards. */
export const isCalled = (when: Record<string, string[]> | undefined, words: string) => Object.values(when ?? {}).some((all) => all.some((one) => says(words, one)));

/**
 * The one plugin that somebody's words call for and that isn't on yet. Our list says which words those are. The longest ones decide, because
 * they say the most, and after that the place in the list. `own` says whether the chosen AI can work with programs on this computer.
 */
export function fitting(plugins: Plugin[], words: string, own: boolean, hushed: readonly string[] = []): Plugin | null {
  let [found, most]: [Plugin | null, number] = [null, 0];
  for (const plugin of plugins) {
    if (!plugin.listed || plugin.on || (plugin.needs_a_computer && !own) || hushed.includes(plugin.name)) continue;
    for (const when of plugin.when) if (when.length > most && says(words, when)) [found, most] = [plugin, when.length];
  }
  return found;
}
