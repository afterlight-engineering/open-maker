import type { MouseEvent } from "react";
import type { Plugin } from "../../api/types";
import { useHosted } from "../../lib/hosted";
import { ItsPicture, madeBy } from "./ItsPicture";
import { Press } from "./Press";
import type { Does } from "./usePlugins";

export const keyOf = (plugin: Plugin) => `${plugin.name} ${plugin.listed}`;

interface RowsProps {
  name: string;
  /** What there is to know about all of them. */
  says?: string;
  plugins: Plugin[];
  does: Does;
  onOpen: (plugin: Plugin) => void;
}

/** One line each and no box: its picture, its own name, one sentence and who made it, and at the right the one thing to press. The whole line opens its sheet, where everything else stands. */
export function Rows({ name, says, plugins, does, onOpen }: RowsProps) {
  const hosted = useHosted();
  // The button gets the focus first (Safari doesn't give it), so that the sheet can give it back to this line.
  const open = (plugin: Plugin) => (event: MouseEvent<HTMLButtonElement>) => { event.currentTarget.focus({ preventScroll: true }); onOpen(plugin); };
  return (
    <section aria-label={name}>
      <h2>{name}</h2>
      {says ? <p className="hint">{says}</p> : null}
      <div className="plugin-list">
        {plugins.map((plugin) => (
          <article key={keyOf(plugin)} aria-label={plugin.title}>
            <ItsPicture plugin={plugin} />
            <div>
              <h3><button type="button" className="opens" onClick={open(plugin)}>{plugin.title}</button></h3>
              {plugin.job?.state === "failed" ? <p className="red" role="alert">{plugin.job.says}</p> : <p>{plugin.description || `From ${plugin.from.replace("https://github.com/", "")}`}</p>}
              {hosted && plugin.needs_a_computer ? <small>Works in the app{plugin.by ? <span> · by {plugin.by}</span> : null}</small> : madeBy(plugin) ? <small>{madeBy(plugin)}</small> : null}
            </div>
            <Press plugin={plugin} does={does} />
          </article>
        ))}
      </div>
    </section>
  );
}
