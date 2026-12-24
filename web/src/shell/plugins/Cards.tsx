import type { MouseEvent } from "react";
import type { Plugin } from "../../api/types";
import { fullRows, useRoom } from "../../lib/rows";
import { kindOf } from "../places";
import { Sign } from "../signs";
import { Press } from "./Press";
import type { Does } from "./usePlugins";

type Measured = ReturnType<typeof useRoom>;

export interface ShownProps {
  plugins: Plugin[];
  does: Does;
  onOpen: (plugin: Plugin) => void;
}

/** The button gets the focus first (Safari doesn't give it), so that the sheet can give it back to this card. */
const opener = (plugin: Plugin, onOpen: ShownProps["onOpen"]) => ({ type: "button" as const, className: "opens", onClick: (event: MouseEvent<HTMLButtonElement>) => { event.currentTarget.focus({ preventScroll: true }); onOpen(plugin); } });

export const signOf = (plugin: Plugin) => kindOf(plugin) ?? "plugins";
export const keyOf = (plugin: Plugin) => `${plugin.name} ${plugin.listed}`;
/** One that isn't here yet is known by its address alone. */
const licence = (plugin: Plugin) => (plugin.license !== "not stated" ? plugin.license : plugin.installed ? "licence not stated" : "");
const foot = (plugin: Plugin) => [plugin.by && `by ${plugin.by}`, licence(plugin), plugin.from_the_start && !plugin.built_in ? "on from the start" : ""].filter(Boolean).join(" · ");
/** What it does, or why it didn't work. Both have the same two lines, so no card grows. */
const sentence = (plugin: Plugin) => (plugin.job?.state === "failed" ? plugin.job.says : plugin.description || `From ${plugin.from.replace("https://github.com/", "")}`);
const failed = (plugin: Plugin) => (plugin.job?.state === "failed" ? { className: "red", role: "alert" } : {});

/** To choose from: sign, name, one sentence and who made it. All cards are of one height, whatever stands in them, and no row has a hole. `measured`: somebody has measured already, and gives only as many as fit. */
export function Cards({ plugins, does, onOpen, measured }: ShownProps & { measured?: Measured }) {
  const own = useRoom("--plugin-least");
  const [measure, room] = measured ?? own;
  const { grid, one } = fullRows(plugins.length, room);
  return (
    <div className="cards" ref={measure} style={grid}>
      {plugins.map((plugin, at) => (
        <article key={keyOf(plugin)} aria-label={plugin.title} style={one(at)}>
          <span className="its-sign"><Sign name={signOf(plugin)} /></span>
          <Press plugin={plugin} does={does} />
          <h3><button {...opener(plugin, onOpen)}>{plugin.title}</button></h3>
          <p {...failed(plugin)} data-hint={sentence(plugin)}>{sentence(plugin)}</p>
          <small>{foot(plugin)}</small>
        </article>
      ))}
    </div>
  );
}

/** Larger, for the few that our list marks: the sentence is what it lets one do, and it stands there as large as the name. */
export function Featured({ plugins, does, onOpen, measured: [measure, room] }: ShownProps & { measured: Measured }) {
  const { grid, one } = fullRows(plugins.length, room);
  return (
    <div className="cards large" ref={measure} style={grid}>
      {plugins.map((plugin, at) => (
        <article key={keyOf(plugin)} aria-label={plugin.title} style={one(at)}>
          <span className="its-sign"><Sign name={signOf(plugin)} size="large" /></span>
          <Press plugin={plugin} does={does} />
          <p {...failed(plugin)}>{plugin.job?.state === "failed" ? plugin.job.says : plugin.featured}</p>
          <h3><button {...opener(plugin, onOpen)}>{plugin.title}</button></h3>
          <small>{foot(plugin)}</small>
        </article>
      ))}
    </div>
  );
}

/** To read many: one line each. */
export function Rows({ plugins, does, onOpen }: ShownProps) {
  return (
    <div className="lines">
      {plugins.map((plugin) => (
        <article key={keyOf(plugin)} aria-label={plugin.title}>
          <span className="its-sign"><Sign name={signOf(plugin)} /></span>
          <h3><button {...opener(plugin, onOpen)}>{plugin.title}</button></h3>
          <p {...failed(plugin)} data-hint={sentence(plugin)}>{sentence(plugin)}</p>
          <small>{plugin.by}</small>
          <Press plugin={plugin} does={does} />
          <a className="icon-button" href={plugin.link} target="_blank" rel="noopener noreferrer" aria-label={`${plugin.title} on GitHub`} data-hint="Its pages on GitHub"><Sign name="out" /></a>
        </article>
      ))}
    </div>
  );
}
