import { useEffect, useRef, useState } from "react";
import type { Plugin } from "../api/types";
import { fullRows, useRoom } from "../lib/rows";
import "./plugins/plugins.css";
import { Page } from "./Page";
import { Cards, Rows, keyOf } from "./plugins/Cards";
import { Details } from "./plugins/Details";
import { More } from "./plugins/More";
import { usePlugins } from "./plugins/usePlugins";
import { KINDS, SOON, kindOf } from "./places";
import { Sign, Soon } from "./signs";

type Tab = "mine" | "listed" | "community";
const TABS: [Tab, string][] = [["mine", "Mine"], ["listed", "Listed by Open Maker"], ["community", "Community"]];
const AS_LIST = "open-maker.plugins-as-list";

interface PluginsPageProps {
  onChanged: () => void;
  onClose: () => void;
}

const isLook = (one: Plugin) => kindOf(one) === "look";
/** What we list, in the order of what one gets from it today: its name, a word about it, and which belong to it. */
const LISTED: [string, string, (one: Plugin) => boolean][] = [
  ["Good to begin with", "", (one) => !one.built_in && !isLook(one) && one.tried !== ""],
  ["Knowledge only", "Your AI reads it. Programs that belong to it don’t run here.", (one) => !one.built_in && !isLook(one) && one.tried === ""],
  ["Themes", "", (one) => !one.built_in && isLook(one)],
  ["A part of Open Maker", "", (one) => one.built_in], // last: what stands above them says that other people made them
];

/** One that isn't here can't be off. */
const switchedOff = (plugins: Plugin[]) => new Set(plugins.filter((one) => one.installed && !one.on).map(keyOf));

const belongs = (plugin: Plugin, tab: Tab) => (tab === "mine" ? plugin.installed : tab === "listed" ? plugin.listed : !plugin.listed);

/** See, find, install, switch and remove plugins: what one has, what we list, and what comes from anywhere else. */
export function PluginsPage({ onChanged, onClose }: PluginsPageProps) {
  const { plugins, wrong, read, ...does } = usePlugins(onChanged);
  const [chosen, setChosen] = useState<Tab | null>(null);
  const [words, setWords] = useState("");
  const [asList, setAsList] = useState(() => window.localStorage?.getItem(AS_LIST) === "yes");
  const [opened, setOpened] = useState<string | null>(null);
  /** Which were off when one came: a card that is switched off stays where it is until one looks away. */
  const [off, setOff] = useState<ReadonlySet<string> | null>(null);
  const field = useRef<HTMLInputElement>(null);
  const tabs = useRef<HTMLDivElement>(null);

  // With something of one's own one comes to look after it, and otherwise to find something.
  const [first, setFirst] = useState<Tab>("listed");
  if (plugins && off === null) {
    setOff(switchedOff(plugins));
    setFirst(plugins.some((one) => one.installed && !one.comes_along && !one.built_in) ? "mine" : "listed");
  }
  const tab = chosen ?? first;
  const go = (to: Tab) => {
    setChosen(to);
    setOff(switchedOff(plugins ?? []));
  };
  /** From a row to the whole of it. It begins at its top, and the keyboard goes along. */
  const goToAll = (to: Tab) => {
    go(to);
    const scrolls = tabs.current?.closest(".plugins")?.querySelector(".scroll");
    if (scrolls) scrolls.scrollTop = 0;
    tabs.current?.querySelectorAll("button")[TABS.findIndex(([name]) => name === to)]?.focus();
  };

  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLInputElement && event.target.type !== "checkbox";
      if (!((event.metaKey || event.ctrlKey) && event.key === "f") && !(event.key === "/" && !typing)) return;
      event.preventDefault();
      field.current?.focus();
      field.current?.select();
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  }, []);
  const show = (list: boolean) => {
    setAsList(list);
    try {
      window.localStorage.setItem(AS_LIST, list ? "yes" : "no");
    } catch {
      // Then it is cards again next time.
    }
  };

  const looked = words.trim().toLowerCase();
  const fits = (says: string) => looked.split(/\s+/).every((word) => says.toLowerCase().includes(word));
  const found = plugins?.filter((one) => fits([one.title, one.name, one.description, one.featured, one.by, KINDS.find(([kind]) => kind === kindOf(one))?.[1]].join(" "))) ?? [];
  const here = found.filter((one) => belongs(one, tab));
  /** Under one's own stands everything else as well. */
  const nothing = tab === "mine" ? !found.length : !here.length;
  const elsewhere = TABS.find(([name]) => name !== tab && found.some((one) => belongs(one, name)));
  const soon = tab === "listed" ? SOON.filter((one) => fits(`${one.name} ${one.says} soon`)) : [];
  const Shown = asList ? Rows : Cards;
  const group = (name: string, some: Plugin[], says = "", hidden = false) =>
    some.length ? (
      <section key={name} aria-label={name}>
        {hidden ? null : <h2>{name}{says ? <small>{says}</small> : null}</h2>}
        <Shown plugins={some} does={does} onOpen={(plugin) => setOpened(keyOf(plugin))} />
      </section>
    ) : null;
  const open = plugins?.find((one) => keyOf(one) === opened);
  const [measure, room] = useRoom("--plugin-least");
  const { grid, one: place } = fullRows(soon.length, room);

  const groups =
    tab === "mine"
      ? [group("Switched on", [...here.filter((one) => one.built_in), ...here.filter((one) => !one.built_in)].filter((one) => !off?.has(keyOf(one))), "", true), group("Switched off", here.filter((one) => off?.has(keyOf(one))))]
      : tab === "listed"
        ? LISTED.map(([name, says, fits]) => group(name, here.filter(fits), says))
        : [group("From GitHub", here, "", true)];

  return (
    <>
    <Page
      title="Plugins"
      name="plugins"
      onClose={onClose}
      action={
        <div className="tabs" role="tablist" aria-label="Which plugins" ref={tabs}>
          {TABS.map(([name, says]) => (
            <button key={name} type="button" role="tab" aria-selected={tab === name} onClick={() => go(name)}>{says}{plugins ? <span>{found.filter((one) => belongs(one, name)).length}</span> : null}</button>
          ))}
        </div>
      }
      below={
        <div className="find">
          <label className="search">
            <Sign name="search" />
            <input ref={field} type="search" value={words} placeholder="Search" aria-label="Search the plugins" spellCheck={false} onChange={(event) => setWords(event.target.value)} onKeyDown={(event) => { if (event.key === "Escape" && words) { event.stopPropagation(); setWords(""); } }} />
            <span role="status">{looked && plugins ? `${(tab === "mine" ? found : here).length} found` : ""}</span>
          </label>
          <div className="choice" role="group" aria-label="Shown as">
            <button type="button" aria-pressed={!asList} onClick={() => show(false)}><Sign name="cards" /> Cards</button>
            <button type="button" aria-pressed={asList} onClick={() => show(true)}><Sign name="rows" /> List</button>
          </div>
        </div>
      }
    >
      {wrong ? <p className="red" role="alert">{wrong}{plugins ? null : <> <button type="button" className="link" onClick={() => void read()}>Try again</button></>}</p> : null}
      {tab === "listed" ? <p className="lead">Made by other people. An AI of ours has read them. None of us has printed with them yet.</p> : null}
      {tab === "community" ? <FromAnywhere onInstall={(repo) => does.install({ repo })} /> : null}
      {tab === "mine" && plugins && !plugins.some((one) => one.installed) ? <p className="lead">A plugin teaches your AI something new, such as how a lid clicks shut.</p> : null}
      {plugins ? groups : wrong ? null : <div className="cards" aria-busy="true" aria-label="Loading">{Array.from({ length: 6 }, (_, at) => <article key={at} className="empty" />)}</div>}
      {plugins && tab === "mine" ? <More found={found} searching={looked !== ""} asList={asList} does={does} onOpen={(plugin) => setOpened(keyOf(plugin))} onAll={goToAll} /> : null}
      {plugins && nothing && !soon.length ? (
        looked ? (
          <div className="nothing"><p>Nothing here has “{words.trim()}” in it.</p>{elsewhere ? <button type="button" className="link" onClick={() => go(elsewhere[0])}>Look under {elsewhere[1]}</button> : <button type="button" className="link" onClick={() => setWords("")}>Show all again</button>}</div>
        ) : tab === "mine" ? null : (
          <div className="nothing"><p>You have none from there. What you install from an address stands here.</p></div>
        )
      ) : null}
      {plugins && soon.length ? (
        <section aria-label="Soon">
          <h2>Soon, by us</h2>
          <div className={asList ? "lines" : "cards"} {...(asList ? {} : { ref: measure, style: grid })}>
            {soon.map((one, at) => (
              <article key={one.name} aria-label={one.name} data-soon="" {...(asList ? {} : { style: place(at) })}>
                <span className="its-sign"><Sign name={one.kind} /></span>
                {asList ? null : <div className="press"><Soon /></div>}
                <h3>{one.name}</h3>
                <p>{one.says}</p>
                <small>{asList ? "Afterlight Engineering" : "by Afterlight Engineering"}</small>
                {asList ? <div className="press"><Soon /></div> : null}
              </article>
            ))}
          </div>
        </section>
      ) : null}
    </Page>
    {open ? <Details plugin={open} does={does} onClose={() => setOpened(null)} /> : null}
    </>
  );
}

/** Any address on GitHub. Here one is asked first, because nobody of us knows what comes. */
function FromAnywhere({ onInstall }: { onInstall: (repo: string) => Promise<string> }) {
  const [repo, setRepo] = useState("");
  const [asking, setAsking] = useState(false);
  const yes = async () => {
    setAsking(false);
    if (!(await onInstall(repo.trim()))) setRepo("");
  };
  return (
    <div className="anywhere">
      <p className="lead">From any address on GitHub. Nobody of us has looked at these.</p>
      <form onSubmit={(event) => { event.preventDefault(); if (repo.trim()) setAsking(true); }}>
        <input value={repo} placeholder="owner/name" aria-label="Address on GitHub" spellCheck={false} autoCapitalize="off" onChange={(event) => { setRepo(event.target.value); setAsking(false); }} />
        <button type="submit" className="done" disabled={!repo.trim()}>Install</button>
      </form>
      {asking ? (
        <div className="permission" role="alertdialog" aria-label="Install it?">
          <p><b>{repo.trim()}</b> comes from somebody else. Your AI will read its pages. Open Maker fetches it from GitHub now, and starts none of its programs unless you allow that later.</p>
          <div>
            <button type="button" className="strong" onClick={() => void yes()}>Install it</button>
            <button type="button" className="done" autoFocus onClick={() => setAsking(false)}>Don’t</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
