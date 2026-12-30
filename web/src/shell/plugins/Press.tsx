import { IconButton } from "../../components/Icon";
import type { Plugin, PluginJob } from "../../api/types";
import { goesOn, type Does } from "./usePlugins";
import { useHosted } from "../../lib/hosted";
import { OUR_APP } from "../places";

/** What the server is doing with it, in words. */
export function inWords({ state, done, of }: PluginJob): string {
  if (state === "waiting") return "Waiting";
  if (state === "comparing") return "Comparing";
  if (state === "removing") return "Removing";
  return of ? `Fetching page ${done} of ${of}` : "Asking GitHub";
}

const far = ({ state, done, of }: PluginJob) => (state === "comparing" || state === "removing" ? 0.95 : of ? (done - 0.5) / of : 0.04);

/** The one thing to press, always at the same place: add it, see how far it is, or switch it. On a server one that needs a computer leads to the app. */
export function Press({ plugin, does }: { plugin: Plugin; does: Does }) {
  const { name, title, job } = plugin;
  const hosted = useHosted();
  if (hosted && plugin.needs_a_computer) return <div className="press"><a className="done" href={OUR_APP} target="_blank" rel="noopener noreferrer" aria-label={`Get the app for ${title}`}>Get the app</a></div>;
  const again = () => void does.install(plugin.listed ? { name } : { repo: plugin.from.replace("https://github.com/", "") });
  if (job && goesOn(plugin))
    return (
      <div className="press going" role="status">
        <span>{inWords(job)}</span>
        {job.kind === "remove" ? null : <IconButton icon="close" label={`Stop ${title}`} onClick={() => void does.stop(name)} />}
        <progress aria-label={title} aria-valuetext={inWords(job)} value={far(job)} />
      </div>
    );
  if (job)
    return (
      <div className="press">
        <button type="button" className="done" onClick={again} aria-label={`Try again: ${title}`}>Try again</button>
        {plugin.listed || plugin.installed ? null : <IconButton icon="close" label={`Take ${title} away`} onClick={() => void does.stop(name)} />}
      </div>
    );
  if (!plugin.installed) return <div className="press"><button type="button" className="done" onClick={again} aria-label={`Add ${title}`}>Add</button></div>;
  return (
    <div className="press">
      {plugin.newer && !hosted ? <button type="button" className="done" onClick={again} aria-label={`Update ${title}`}>Update</button> : does.ended.has(name) ? <em className="state-word">Added</em> : null}
      <input type="checkbox" role="switch" className="toggle" checked={plugin.on} aria-label={title} data-hint={plugin.on ? "Switch it off" : "Switch it on"} onChange={(event) => void does.turn(name, event.target.checked)} />
    </div>
  );
}
