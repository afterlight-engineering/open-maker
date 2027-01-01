import { useEffect, useRef, useState } from "react";
import type { Plugin } from "../api/types";
import { Icon } from "../components/Icon";
import "./plugins/plugins.css";
import { Page } from "./Page";
import { Details } from "./plugins/Details";
import { FromGitHub } from "./plugins/FromGitHub";
import { Rows, keyOf } from "./plugins/Rows";
import { usePlugins } from "./plugins/usePlugins";
import { Sign } from "./signs";
import { useHosted } from "../lib/hosted";

/** With fewer than these one sees them all at once, and there is nothing to search. */
const MANY = 10;

/** The kinds in our list, in the words that people look for. Anything without one stays in All plugins. */
const CATEGORIES = [
  { kind: "make", label: "CAD & modeling" },
  { kind: "check", label: "3D printing & slicing" },
  { kind: "electronics", label: "Electronics" },
] as const;

/** One calm list: what one has, and under it what one can add. Everything else about a plugin stands in its sheet. */
export function PluginsPage({ onChanged, onClose }: { onChanged: () => void; onClose: () => void }) {
  const { plugins: all, wrong, read, ...does } = usePlugins(onChanged);
  const hosted = useHosted();
  const plugins = hosted ? (all?.filter((one) => one.installed || one.needs_a_computer) ?? null) : all; // there nothing is fetched. What isn't there is shown only when the app has it
  const [words, setWords] = useState("");
  const [category, setCategory] = useState("");
  const [opened, setOpened] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  /** What one had when one came. What is added now stays in its place until one looks away, so that nothing moves under the pointer. */
  const [had, setHad] = useState<ReadonlySet<string> | null>(null);
  if (!hosted && plugins && !had) setHad(new Set(plugins.filter((one) => one.installed).map(keyOf)));
  const field = useRef<HTMLInputElement>(null);
  /** One from an address comes at the end of the list, so the page goes there. */
  const end = useRef<HTMLDivElement>(null);
  const [brought, setBrought] = useState(0);
  useEffect(() => { if (brought) end.current?.scrollIntoView({ block: "nearest" }); }, [brought]);

  const open = plugins?.find((one) => keyOf(one) === opened);
  const sheet = open !== undefined || asking;
  useEffect(() => {
    if (sheet) return; // what one types there is not for the search behind it
    const press = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLInputElement && event.target.type !== "checkbox";
      if (!field.current || (!((event.metaKey || event.ctrlKey) && event.key === "f") && !(event.key === "/" && !typing))) return;
      event.preventDefault();
      field.current.focus();
      field.current.select();
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  }, [sheet]);

  const categories = [{ kind: "", label: "All plugins" }, ...CATEGORIES.filter(({ kind }) => plugins?.some((one) => one.kind === kind))];
  const showing = categories.some(({ kind }) => kind === category) ? category : "";
  const inCategory = plugins?.filter((one) => !showing || one.kind === showing);
  const looked = words.trim().toLowerCase();
  const found = inCategory?.filter((one) => looked.split(/\s+/).every((word) => [one.title, one.name, one.description, one.teaches, one.by].join(" ").toLowerCase().includes(word))) ?? [];
  const added = found.filter((one) => hosted ? one.installed : had?.has(keyOf(one)));
  const others = found.filter((one) => !added.includes(one));
  const more = others.filter((one) => one.listed); // as in our list: what most people know comes first
  const strange = others.filter((one) => !one.listed);
  const list = { does, onOpen: (plugin: Plugin) => setOpened(keyOf(plugin)) };

  return (
    <>
      <Page
        title="Plugins"
        name="plugins"
        onClose={onClose}
        below={
          plugins ? (
            <div className="plugin-categories">
              <div className="choice" role="group" aria-label="Plugin categories">
                {categories.map((one) => <button key={one.kind || "all"} type="button" aria-pressed={showing === one.kind} onClick={() => setCategory(one.kind)}>{one.label}</button>)}
              </div>
            </div>
          ) : null
        }
        action={
          plugins && plugins.length >= MANY ? (
            <label className="search">
              <Sign name="search" />
              <input ref={field} type="search" value={words} placeholder="Search" aria-label="Search the plugins" spellCheck={false} onChange={(event) => setWords(event.target.value)} onKeyDown={(event) => { if (event.key === "Escape" && words) { event.stopPropagation(); setWords(""); } }} />
              <span className="unseen" role="status">{looked ? `${found.length} found` : ""}</span>
            </label>
          ) : null
        }
      >
        {wrong ? <p className="red" role="alert">{wrong}{plugins ? null : <> <button type="button" className="link" onClick={() => void read()}>Try again</button></>}</p> : null}
        {plugins || wrong ? null : <div className="plugin-list" aria-busy="true" aria-label="Loading">{Array.from({ length: 6 }, (_, at) => <article key={at}><span className="its-picture" /></article>)}</div>}
        {added.length ? <Rows name="Added" plugins={added} {...list} /> : null}
        {more.length ? <Rows name={hosted ? "In the app" : "More to add"} says={hosted ? "They work with programs on your computer." : "They teach your AI new things, or connect it to a program that you have."} plugins={more} {...list} /> : null}
        {strange.length ? <Rows name="From GitHub" says="Nobody of us has looked at these." plugins={strange} {...list} /> : null}
        {looked && plugins && !found.length ? <p className="nothing">Nothing here has “{words.trim()}” in it. <button type="button" className="link" onClick={() => setWords("")}>Show all again</button></p> : null}
        {plugins && !hosted ? <div ref={end}><button type="button" className="text-button another" onClick={() => setAsking(true)}><Icon name="plus" /> Add one from GitHub</button></div> : null}
      </Page>
      {open ? <Details plugin={open} does={does} onClose={() => setOpened(null)} /> : null}
      {asking ? <FromGitHub onAdd={async (repo) => { setCategory(""); const says = await does.install({ repo }); if (!says) setBrought((so) => so + 1); return says; }} onClose={() => setAsking(false)} /> : null}
    </>
  );
}
