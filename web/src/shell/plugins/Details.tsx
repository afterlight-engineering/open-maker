import { Panel } from "../../components/Panel";
import type { Plugin } from "../../api/types";
import { Press } from "./Press";
import { ItsSign } from "./Rows";
import { goesOn, type Does } from "./usePlugins";
import { useHosted } from "../../lib/hosted";

const TREE = /\/tree\/[0-9a-f]{40}.*$/;
const count = (many: number, one: string) => (many === 1 ? `one ${one}` : `${many.toLocaleString("en")} ${one}s`);

const comesFrom = (plugin: Plugin) => (plugin.built_in ? "A part of Open Maker" : plugin.from_the_start ? "On from the start" : plugin.listed ? "Listed by Open Maker" : "From GitHub. None of us has looked at it");

/** What it may do here, in a sentence. */
function mayDo(plugin: Plugin, hosted: boolean): string {
  if (plugin.built_in) return "It belongs to Open Maker and has nothing to install.";
  const reads = `Your AI may read ${plugin.pages.length ? count(plugin.pages.length, "page") : "its pages"} of text, when it needs them.`;
  if (hosted && plugin.programs.length) return `${reads} It also has programs of its own, and those don’t run here.`;
  return plugin.programs.length ? `${reads} It also wants to start ${plugin.programs.length === 1 ? "a program" : "programs"}, see below.` : `${reads} It starts no programs.`;
}

/** Everything about one plugin, with nothing cut off. It opens over the page, in this window, and only it scrolls. */
export function Details({ plugin, does, onClose }: { plugin: Plugin; does: Does; onClose: () => void }) {
  const hosted = useHosted();
  const removes = !hosted && plugin.installed && !plugin.comes_along && !plugin.built_in;
  return (
    <Panel title={plugin.title} onClose={onClose}>
      <div className="details">
        <div className="who">
          <ItsSign plugin={plugin} />
          <p><b>{plugin.by ? `by ${plugin.by}` : "It doesn’t say who made it"}</b><small>{comesFrom(plugin)}</small></p>
          <Press plugin={plugin} does={does} />
        </div>
        {plugin.job?.state === "failed" ? <p className="told-so red" role="alert">{plugin.job.says}</p> : null}
        <p className="for">{plugin.description}</p>
        {plugin.tried ? <><h3>What it changes</h3><p>{plugin.tried}</p></> : null}
        {plugin.teaches ? <><h3>What it teaches your AI</h3><p>{plugin.teaches}</p></> : null}
        {plugin.note ? <><h3>Good to know</h3><p>{plugin.note}</p></> : null}
        <h3>{hosted ? "What it may do" : "What it may do on this computer"}</h3>
        <p>{mayDo(plugin, hosted)}</p>
        {plugin.programs.length && !hosted ? (
          <div className="programs">
            <p>With your rights, and outside Open Maker’s locked box:</p>
            {plugin.programs.map((program) => <code key={program.name}>{program.starts}</code>)}
            <button type="button" className={plugin.programs_allowed ? "strong" : "done"} onClick={() => void does.allow(plugin.name, !plugin.programs_allowed)}>{plugin.programs_allowed ? "Allowed. Take it back" : "Allow it"}</button>
            <p className="hint">Works with Claude Code and other agents, not with an API key.</p>
          </div>
        ) : null}
        <dl>
          {plugin.name === plugin.title || plugin.built_in ? null : <><dt>Its own name</dt><dd>{plugin.name}</dd></>}
          {plugin.license ? <><dt>Licence</dt><dd>{plugin.license}</dd></> : null}
          {plugin.version ? <><dt>Version</dt><dd>{plugin.version}</dd></> : null}
          {plugin.commit ? <><dt>Commit</dt><dd><a className="link" href={plugin.link.replace(TREE, `/commit/${plugin.commit}`)} target="_blank" rel="noopener noreferrer">{plugin.commit.slice(0, 10)}</a></dd></> : null}
          {plugin.words ? <><dt>Size</dt><dd>{count(plugin.words, "word")}</dd></> : null}
          {plugin.pages.length ? <><dt>Pages</dt><dd><ul>{plugin.pages.map((page) => <li key={page}>{page}</li>)}</ul></dd></> : null}
        </dl>
        <div className="last-line">
          <a className="link" href={plugin.link} target="_blank" rel="noopener noreferrer">{plugin.built_in ? "Its code on GitHub" : "Its pages on GitHub"}</a>
          {removes ? <button type="button" className="done" disabled={goesOn(plugin)} onClick={() => void does.remove(plugin.name)}>Remove</button> : null}
        </div>
      </div>
    </Panel>
  );
}
