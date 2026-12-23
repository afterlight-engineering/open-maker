import { useEffect, useState, type DragEvent, type MouseEvent, type ReactNode } from "react";
import { api } from "../api/client";
import type { AllDesigns } from "../api/types";
import { IconButton } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { ago } from "../lib/words";
import { said } from "../state";
import { Deleted } from "./Deleted";
import { DesignMenu, MoveMenu, Rename } from "./DesignMenu";
import { byRightButton, More } from "./More";
import { Page } from "./Page";
import { State } from "./Sidebar";
import { Sign } from "./signs";
import { Thumb } from "./Thumb";
import type { Actions } from "./useActions";
import { shownOf, type Listed } from "./useShell";
import { FILES } from "./words";

/** What is dragged from here says so, and nothing else can be dropped. */
const DRAGGED = "application/x-open-maker-design";
/** With more than this, one searches and sorts. */
const MANY = 12;

const longest = (one: Listed) => Math.max(0, ...(one.size_mm ?? []));
const ORDERS = {
  changed: ["Last changed", () => 0], // as they come
  name: ["Name", (a: Listed, b: Listed) => a.title.localeCompare(b.title, undefined, { numeric: true, sensitivity: "base" })],
  size: ["Largest first", (a: Listed, b: Listed) => longest(b) - longest(a)],
} as const satisfies Record<string, readonly [string, (a: Listed, b: Listed) => number]>;
type Order = keyof typeof ORDERS;

interface DesignsPageProps {
  designs: Listed[] | null;
  /** The folders inside. They are real ones: made here or in Finder. */
  groups: string[];
  /** How many deleted ones there are to bring back. */
  deleted: number;
  /** Why the list could not be read. */
  wrong: string;
  folder: string;
  open: string | null;
  does: Actions;
  onAll: (all: AllDesigns) => void;
  /** A deleted one is here again, so there is nothing to undo any more. */
  onBack?: () => void;
  onNew: () => void;
  /** To choose another folder. */
  onFolder: () => void;
  onClose: () => void;
}

/** All designs, with a picture of each, in the folders that somebody made for them. At the end what is archived and what is deleted. */
export function DesignsPage({ designs, groups, deleted, wrong, folder, open, does, onAll, onBack, onNew, onFolder, onClose }: DesignsPageProps) {
  const [trouble, setTrouble] = useState("");
  /** A name is being typed: of a folder, or of a new one. */
  const [naming, setNaming] = useState<{ group: string | null } | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [order, setOrder] = useState<Order>("changed");
  const [picked, setPicked] = useState<string[]>([]);

  const live = designs?.filter((one) => !one.archived) ?? [];
  const archived = designs?.filter((one) => one.archived) ?? [];
  const wanted = search.trim().toLowerCase();
  const seen = live.filter((one) => one.title.toLowerCase().includes(wanted)).sort(ORDERS[order][1]);
  const inOrder = [null, ...groups].flatMap((group) => seen.filter((one) => one.group === group));
  const chosen = inOrder.filter((one) => picked.includes(one.id));
  const clear = () => setPicked([]);
  useEscape(clear, chosen.length > 0);
  useEffect(() => {
    if (!chosen.length) return;
    const press = (event: KeyboardEvent) => {
      if (!["Delete", "Backspace"].includes(event.key) || (event.target as HTMLElement).closest("input, textarea, .pop")) return;
      event.preventDefault();
      does.delete(chosen);
      clear();
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  });

  /** With ⌘ or Ctrl one more or one less, with Shift all from the last one to this. While some are chosen, a plain press chooses as well. */
  const press = (event: MouseEvent, one: Listed) => {
    const last = inOrder.findIndex(({ id }) => id === picked.at(-1));
    if (event.shiftKey && last >= 0) {
      const here = inOrder.indexOf(one);
      const range = inOrder.slice(Math.min(last, here), Math.max(last, here) + 1).map(({ id }) => id);
      setPicked([...new Set([...picked, ...range])]);
    } else if (event.shiftKey || event.metaKey || event.ctrlKey || chosen.length) {
      setPicked(picked.includes(one.id) ? picked.filter((id) => id !== one.id) : [...picked, one.id]);
    } else does.open(one);
  };

  const attempt = async (work: () => Promise<AllDesigns>) => {
    try {
      onAll(await work());
      setTrouble("");
      setNaming(null);
    } catch (error) {
      setTrouble(said(error));
    }
  };
  const put = (id: string, group: string | null) => {
    const one = live.find((one) => one.id === id);
    const all = one && chosen.includes(one) ? chosen : one ? [one] : []; // one of the chosen ones takes the others along
    if (all.some((one) => one.group !== group)) does.put(all, group);
  };
  const show = () => api.folder().then(() => setTrouble(""), (error: unknown) => setTrouble(said(error)));

  const tiles = (ones: Listed[], away = false) => (
    <ul className="tiles">
      {ones.map((one) => (
        <li key={one.id} draggable={!away && renaming !== one.id} data-chosen={chosen.includes(one) || undefined} onContextMenu={byRightButton} onDragStart={(event) => { event.dataTransfer.setData(DRAGGED, one.id); event.dataTransfer.effectAllowed = "move"; }}>
          <button type="button" className="tile" aria-current={one.id === open ? "true" : undefined} aria-pressed={chosen.length ? chosen.includes(one) : undefined} onClick={(event) => (away ? does.open(one) : press(event, one))}>
            <Thumb design={one.id} number={shownOf(one)} large /> {renaming === one.id ? null : <b>{one.title}</b>}{" "}
            {renaming === one.id ? null : <small><State of={one} /> {one.versions ? ago(one.changed_at) : "Nothing drawn yet"}</small>}
          </button>
          {renaming === one.id ? <Rename one={one} does={does} onDone={() => setRenaming(null)} /> : null}
          {chosen.includes(one) ? <span className="picked"><Sign name="tick" size="small" /></span> : null}
          <DesignMenu one={one} groups={groups} does={does} onRename={() => setRenaming(one.id)} />
        </li>
      ))}
    </ul>
  );

  return (
    <Page
      title="My designs"
      onClose={onClose}
      action={
        <div className="row">
          <button type="button" className="done" onClick={() => setNaming({ group: null })}><Sign name="folder" size="small" /> New folder</button>
          <button type="button" className="strong" onClick={onNew}><Sign name="new" /> New design</button>
        </div>
      }
      foot={chosen.length ? (
        <div className="card chosen" role="toolbar" aria-label="The chosen designs">
          <b>{chosen.length} chosen</b>
          <button type="button" className="done" onClick={() => { does.archive(chosen, true); clear(); }}>Archive</button>
          <button type="button" className="done" onClick={() => does.save(chosen, "3mf")}>Download as 3MF</button>
          <MoveMenu ones={chosen} groups={groups} does={does} />
          <button type="button" className="done" onClick={() => { does.delete(chosen); clear(); }}>Delete</button>
          <IconButton icon="close" label="Choose none" onClick={clear} />
        </div>
      ) : null}
    >
      <p className="lead">Plain files on this computer{folder ? `, in ${folder}` : ""}. <button type="button" className="link" onClick={() => void show()}>Show them in {FILES}</button> <button type="button" className="link" onClick={onFolder}>Choose another folder</button></p>
      {wrong || trouble ? <p className="red" role="alert">{wrong || trouble}</p> : null}
      {live.length > MANY ? (
        <div className="find">
          <label className="search"><Sign name="search" /><input type="search" aria-label="Search my designs" placeholder="Search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
          <div className="choice" role="group" aria-label="In which order">
            {(Object.keys(ORDERS) as Order[]).map((one) => <button key={one} type="button" aria-pressed={one === order} onClick={() => setOrder(one)}>{ORDERS[one][0]}</button>)}
          </div>
        </div>
      ) : null}
      {naming?.group === null ? <Name label="Name of the new folder" onName={(name) => attempt(() => api.newGroup(name))} onCancel={() => setNaming(null)} /> : null}
      {designs && !live.length ? <p>None {designs.length ? "here" : "yet"}. Say what you need, and the {designs.length ? "next" : "first"} one stands here.</p> : null}
      {wanted && !seen.length ? <p>None of them is called “{search.trim()}”.</p> : null}
      <Drop onDrop={(design) => put(design, null)}>{tiles(seen.filter((one) => one.group === null))}</Drop>
      {groups.map((group) => {
        const inside = seen.filter((one) => one.group === group);
        const empty = !designs?.some((one) => one.group === group); // an archived one lies in it, too
        if (wanted && !inside.length) return null;
        return (
          <Drop key={group} label={group} onDrop={(design) => put(design, group)}>
            {naming?.group === group ? <Name label={`Another name for ${group}`} value={group} onName={(name) => attempt(() => api.renameGroup(group, name))} onCancel={() => setNaming(null)} /> : (
              <div className="group-head">
                <h2><Sign name="folder" /> {group}</h2>
                <small>{inside.length || ""}</small>
                <More says={`Change ${group}`}>
                  {(close) => (
                    <>
                      <button type="button" onClick={() => setNaming({ group })}>Give it another name</button>
                      {empty ? <button type="button" onClick={() => { close(); void attempt(() => api.removeGroup(group)); }}>Remove this empty folder</button> : null}
                    </>
                  )}
                </More>
              </div>
            )}
            {inside.length ? tiles(inside) : <p className="hint">Drag a design here.</p>}
          </Drop>
        );
      })}
      {archived.length ? <details className="away"><summary>Archived <small>{archived.length}</small></summary>{tiles(archived, true)}</details> : null}
      <Deleted count={deleted} onAll={onAll} onBack={onBack} />
    </Page>
  );
}

/** A part of the page that takes a design which is dragged onto it. */
function Drop({ label, onDrop, children }: { label?: string; onDrop: (design: string) => void; children: ReactNode }) {
  const [over, setOver] = useState(0); // the pointer also "leaves" when it comes to something inside
  const takes = (event: DragEvent) => event.dataTransfer.types.includes(DRAGGED);
  return (
    <section
      className="group-of"
      aria-label={label ?? "In no folder"}
      data-over={over > 0 || undefined}
      onDragEnter={(event) => takes(event) && setOver((now) => now + 1)}
      onDragLeave={(event) => takes(event) && setOver((now) => now - 1)}
      onDragOver={(event) => { if (takes(event)) event.preventDefault(); }}
      onDrop={(event) => { if (!takes(event)) return; event.preventDefault(); setOver(0); onDrop(event.dataTransfer.getData(DRAGGED)); }}
    >
      {children}
    </section>
  );
}

function Name({ label, value = "", onName, onCancel }: { label: string; value?: string; onName: (name: string) => Promise<void>; onCancel: () => void }) {
  const [typed, setTyped] = useState(value);
  useEscape(onCancel);
  return (
    <form className="one-line" onSubmit={(event) => { event.preventDefault(); if (typed.trim()) void onName(typed.trim()); }}>
      <label>
        {label}
        <input value={typed} autoFocus maxLength={60} onFocus={(event) => event.target.select()} onChange={(event) => setTyped(event.target.value)} />
      </label>
      <button type="submit" className="strong" disabled={!typed.trim() || typed.trim() === value}>Save</button>
      <button type="button" className="done" onClick={onCancel}>Cancel</button>
    </form>
  );
}
