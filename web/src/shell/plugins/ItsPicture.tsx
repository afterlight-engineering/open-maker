import type { Plugin } from "../../api/types";
import { PLUGIN_SIGNS, Sign, type PluginSign } from "../signs";

/** One plain part for each plugin on our list, drawn by us: it shows what the plugin is about, and wasn't made with it. All of it is in the middle square. */
const PICTURES = import.meta.glob<string>("./pictures/*.webp", { eager: true, query: "?url", import: "default" });
export const pictureOf = (plugin: Pick<Plugin, "name" | "listed">) => (plugin.listed ? PICTURES[`./pictures/${plugin.name}.webp`] : undefined);

/** One from elsewhere has the plug, or the drop when it brings colours. */
const signOf = (plugin: Plugin): PluginSign => PLUGIN_SIGNS.find((sign) => sign === plugin.sign) ?? (plugin.theme || plugin.kind === "theme" || plugin.kind === "look" ? "drop" : "plugins");

/** Square in the list, and wide at the top of its sheet. */
export function ItsPicture({ plugin, wide = false }: { plugin: Plugin; wide?: boolean }) {
  const [picture, sign] = [pictureOf(plugin), signOf(plugin)];
  if (!picture && wide) return null;
  return <span className={wide ? "its-picture wide" : "its-picture"} data-sign={sign}>{picture ? <img src={picture} alt="" draggable={false} /> : <Sign name={sign} />}</span>;
}

/** Never more than there are: 41,588 are 41k. */
const known = (stars: number) => (stars < 1000 ? String(stars) : `${Math.floor(stars / (stars < 10_000 ? 100 : 1000)) / (stars < 10_000 ? 10 : 1)}k`);
/** Who made it, and how many know it already. A handful of stars says nothing, so they stay away. */
export const madeBy = ({ by, stars }: Plugin) => [by ? `by ${by}` : "", stars && stars >= 100 ? `${known(stars)} stars on GitHub` : ""].filter(Boolean).join(" · ");
