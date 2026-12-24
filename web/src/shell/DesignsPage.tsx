import { useEffect, useState, type MouseEvent } from "react";
import { api } from "../api/client";
import type { AllDesigns, Root } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import { chosenInApp } from "../explorer/choose";
import { FolderMenu } from "../explorer/FolderMenu";
import { Tree } from "../explorer/Tree";
import { takeAlong, useDrop } from "../explorer/useDrop";
import type { Folders } from "../explorer/useFolders";
import { FIRST, keyOf, nameOf, same, way, wayOf, within, type Where } from "../explorer/where";
import { useEscape } from "../lib/keyboard";
import { ago } from "../lib/words";
import { said } from "../state";
import { Deleted } from "./Deleted";
import { DesignMenu, MoveMenu, Rename } from "./DesignMenu";
import { byRightButton } from "./More";
import { Page } from "./Page";
import { State } from "./Sidebar";
import { Sign } from "./signs";
import { Thumb } from "./Thumb";
import type { Actions } from "./useActions";
import { shownOf, type Listed } from "./useShell";
import { APP, FILES } from "./words";

/** As long as a folder's name may be. */
const LONGEST = 60;

const longest = (one: Listed) => Math.max(0, ...(one.size_mm ?? []));
const ORDERS = {
  changed: ["Last changed", () => 0], // as they come
  name: ["Name", (a: Listed, b: Listed) => a.title.localeCompare(b.title, undefined, { numeric: true, sensitivity: "base" })],
  size: ["Largest first", (a: Listed, b: Listed) => longest(b) - longest(a)],
} as const satisfies Record<string, readonly [string, (a: Listed, b: Listed) => number]>;
type Order = keyof typeof ORDERS;

interface DesignsPageProps {
  designs: Listed[] | null;
  folders: Folders;
  /** How many deleted ones there are to bring back. */
  deleted: number;
  /** Why the list could not be read. */
  wrong: string;
  open: string | null;
  does: Actions;
  onAll: (all: AllDesigns) => void;
  /** A deleted one is here again, so there is nothing to undo any more. */
  onBack?: () => void;
  /** It will lie in the folder that is open here. */
  onNew: (into: Where) => void;
  /** The open design went out of the list, together with its folder. */
  onGone: () => void;
  onClose: () => void;
}

/** All designs, in their folders: at the left the folders, at the right what is in the open one. They are real folders, made here or in Finder. */
export function DesignsPage({ designs, folders, deleted, wrong, open, does, onAll, onBack, onNew, onGone, onClose }: DesignsPageProps) {
  const { roots, here, go, inside } = folders;
  const [told, setTold] = useState({ says: "", bad: false });
  const [naming, setNaming] = useState(false); // a new folder, in the open one
  const [asking, setAsking] = useState(false);
  /** What gets another name: a design, or a folder where one asked for it. */
  const [renaming, setRenaming] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [order, setOrder] = useState<Order>("changed");
  const [picked, setPicked] = useState<string[]>([]);

  const live = designs?.filter((one) => !one.archived) ?? [];
  const archived = designs?.filter((one) => one.archived) ?? [];
  const wanted = search.trim().toLowerCase();
  const seen = live.filter((one) => (wanted ? one.title.toLowerCase().includes(wanted) : same(one, here))).sort(ORDERS[order][1]);
  const chosen = seen.filter((one) => picked.includes(one.id));
  const root = roots.find((one) => one.id === here.root);
  const missing = root && !root.there ? root : null;
  const tiles = wanted || missing ? [] : (inside[keyOf(here)] ?? []).map(({ name, path, more }) => ({ root: here.root, path, name, more }));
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
    const last = seen.findIndex(({ id }) => id === picked.at(-1));
    if (event.shiftKey && last >= 0) {
      const now = seen.indexOf(one);
      const range = seen.slice(Math.min(last, now), Math.max(last, now) + 1).map(({ id }) => id);
      setPicked([...new Set([...picked, ...range])]);
    } else if (event.shiftKey || event.metaKey || event.ctrlKey || chosen.length) {
      setPicked(picked.includes(one.id) ? picked.filter((id) => id !== one.id) : [...picked, one.id]);
    } else does.open(one);
  };

  const attempt = async <T extends AllDesigns>(work: () => Promise<T | null>): Promise<T | null> => {
    try {
      const all = await work();
      if (all) onAll(all);
      setTold({ says: "", bad: false });
      return all;
    } catch (error) {
      setTold({ says: said(error), bad: true });
      return null;
    }
  };
  const goTo = (to: Where) => {
    setSearch("");
    setNaming(false);
    setTold({ says: "", bad: false });
    clear();
    go(to);
  };
  const make = async (name: string) => {
    if (await attempt(() => api.newFolder(here, name))) setNaming(false);
  };
  const rename = async (one: Where, name: string) => {
    const all = await attempt(() => api.renameFolder(one, name));
    if (all) folders.renamed(one, all.path);
  };
  const add = async () => {
    setAsking(true);
    const all = await attempt(async () => {
      if (!APP) return api.askRoot();
      const folder = await chosenInApp();
      return folder ? api.addRoot(folder) : null;
    });
    setAsking(false);
    if (all?.added) goTo(all.added);
  };
  const out = async ({ id, name }: Root) => {
    const mine = designs?.find((one) => one.id === open)?.root === id;
    if (!(await attempt(() => api.removeRoot(id)))) return;
    if (mine) onGone();
    setTold({ says: `“${name}” is out of the list. Everything in it is still where it was.`, bad: false });
  };
  const show = (one: Where) => void api.showFolder(one).catch((error: unknown) => setTold({ says: said(error), bad: true }));

  const drops = useDrop((id, to) => {
    const one = live.find((one) => one.id === id);
    if (one) does.put(chosen.includes(one) ? chosen : [one], to); // one of the chosen ones takes the others along
  });
  const menuOf = (at: "tree" | "tile") => (one: Where & { name: string; more: boolean }) => {
    const itself = one.path ? null : roots.find(({ id }) => id === one.root);
    const empty = !itself && !one.more && !designs?.some((design) => within(design, one)); // an archived one lies in it, too
    return (
      <FolderMenu
        name={one.name}
        root={itself !== null}
        there={itself?.there ?? true}
        onNew={() => { goTo(one); setNaming(true); }}
        onRename={() => setRenaming(`${at} ${keyOf(one)}`)}
        onShow={() => show(one)}
        onRemove={empty ? () => void attempt(() => api.removeFolder(one)) : undefined}
        onOut={itself && itself.id !== FIRST.root ? () => void out(itself) : undefined}
      />
    );
  };
  const renamed = (at: "tree" | "tile") => (one: Where & { name: string }) =>
    renaming === `${at} ${keyOf(one)}` ? <Rename name={one.name} most={LONGEST} onName={(name) => rename(one, name)} onDone={() => setRenaming(null)} /> : null;

  const pictures = (ones: Listed[], away = false) => (
    <ul className="tiles" aria-label={away ? "Archived" : "Designs"}>
      {ones.map((one) => (
        <li key={one.id} draggable={!away && renaming !== one.id} data-chosen={chosen.includes(one) || undefined} onContextMenu={byRightButton} onDragStart={(event) => takeAlong(event, one.id)}>
          <button type="button" className="tile" data-hint={one.title} aria-current={one.id === open ? "true" : undefined} aria-pressed={chosen.length ? chosen.includes(one) : undefined} onClick={(event) => (away ? does.open(one) : press(event, one))}>
            <Thumb design={one.id} number={shownOf(one)} large /> {renaming === one.id ? null : <b>{one.title}</b>}{" "}
            {renaming === one.id ? null : <small><State of={one} /> {wanted || away ? wayOf(one, roots) : one.versions ? ago(one.changed_at) : "Nothing drawn yet"}</small>}
          </button>
          {renaming === one.id ? <Rename name={one.title} onName={(name) => does.rename(one, name)} onDone={() => setRenaming(null)} /> : null}
          {chosen.includes(one) ? <span className="picked"><Sign name="tick" size="small" /></span> : null}
          <DesignMenu one={one} folders={folders} does={does} onRename={() => setRenaming(one.id)} />
        </li>
      ))}
    </ul>
  );
  const nothing = designs && !missing && !wanted && !seen.length && !tiles.length;

  return (
    <Page
      title="My designs"
      onClose={onClose}
      action={
        <div className="row">
          <button type="button" className="done" disabled={missing !== null} onClick={() => { setSearch(""); setNaming(true); }}><Sign name="folder" size="small" /> New folder</button>
          <button type="button" className="strong" onClick={() => onNew(missing ? FIRST : here)}><Sign name="new" /> New design</button>
        </div>
      }
      beside={
        <div className="folders">
          <Tree folders={folders} label="Folders" here={here} onGo={goTo} drops={drops} instead={renamed("tree")} menu={menuOf("tree")} />
          <button type="button" className="done" disabled={asking} onClick={() => void add()}>{asking ? "Choose it in the other window" : "Add folder"}</button>
        </div>
      }
      over={
        <div className="on-the-way">
          {wanted ? <h2>In all folders</h2> : (
            <nav aria-label="The way to this folder">
              {way(here).map((one) => (same(one, here) ? <h2 key={keyOf(one)}>{nameOf(one, roots)}</h2> : <span key={keyOf(one)}><button type="button" onClick={() => goTo(one)} {...drops.on(one)}>{nameOf(one, roots)}</button>/</span>))}
            </nav>
          )}
          {wanted || missing ? null : <button type="button" className="done" onClick={() => show(here)}>Show in {FILES}</button>}
          <i className="space" />
          <label className="search"><Sign name="search" /><input type="search" aria-label="Search all folders" placeholder="Search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
          <div className="order">
            <Pop className="done" label={`Order: ${ORDERS[order][0]}`} button={<>{ORDERS[order][0]} <Icon name="down" size="small" /></>}>
              {(close) => (Object.keys(ORDERS) as Order[]).map((one) => <button key={one} type="button" aria-pressed={one === order} onClick={() => { close(); setOrder(one); }}>{ORDERS[one][0]}</button>)}
            </Pop>
          </div>
        </div>
      }
      foot={chosen.length ? (
        <div className="card chosen" role="toolbar" aria-label="The chosen designs">
          <b>{chosen.length} chosen</b>
          <button type="button" className="done" onClick={() => { does.archive(chosen, true); clear(); }}>Archive</button>
          <button type="button" className="done" onClick={() => does.save(chosen, "3mf")}>Download as 3MF</button>
          <MoveMenu ones={chosen} folders={folders} does={does} />
          <button type="button" className="done" onClick={() => { does.delete(chosen); clear(); }}>Delete</button>
          <IconButton icon="close" label="Choose none" onClick={clear} />
        </div>
      ) : null}
    >
      {wrong || told.says ? <p className={wrong || told.bad ? "red" : undefined} role={wrong || told.bad ? "alert" : "status"}>{wrong || told.says}</p> : null}
      {folders.reading ? <p role="status"><span className="dots" aria-hidden="true"><i /><i /><i /></span>Still looking through your folders</p> : null}
      {naming ? <Name label={`Name of the new folder in ${nameOf(here, roots)}`} onName={make} onCancel={() => setNaming(false)} /> : null}
      {missing ? <p>“{missing.name}” isn’t there right now. It was at <b>{missing.shown}</b>. If that’s on a drive, plug the drive in, and everything is here again. If you renamed or moved the folder, add it once more.</p> : null}
      {tiles.length ? (
        <ul className="folder-tiles" aria-label="Folders in it">
          {tiles.map((one) => {
            const count = folders.reading ? 0 : live.filter((design) => within(design, one)).length; // as long as not all are known, no number is better than a wrong one
            return (
              <li key={one.path} onContextMenu={byRightButton} {...drops.on(one)}>
                {renamed("tile")(one) ?? <button type="button" data-hint={one.name} onClick={() => goTo(one)}><Sign name="folder" /> <b>{one.name}</b> {count ? <small>{count}</small> : null}</button>}
                {menuOf("tile")(one)}
              </li>
            );
          })}
        </ul>
      ) : null}
      {nothing ? <p className="hint">{live.length ? "There’s nothing in here yet. Drag a design here, or make a new one." : `None ${designs.length ? "here" : "yet"}. Say what you need, and the ${designs.length ? "next" : "first"} one stands here.`}</p> : null}
      {wanted && !seen.length ? <p>None of them is called “{search.trim()}”.</p> : null}
      {seen.length ? pictures(seen) : null}
      {same(here, FIRST) && !wanted ? (
        <>
          {archived.length ? <details className="away"><summary>Archived <small>{archived.length}</small></summary>{pictures(archived, true)}</details> : null}
          <Deleted count={deleted} onAll={onAll} onBack={onBack} />
        </>
      ) : null}
    </Page>
  );
}

function Name({ label, onName, onCancel }: { label: string; onName: (name: string) => Promise<void>; onCancel: () => void }) {
  const [typed, setTyped] = useState("");
  useEscape(onCancel);
  return (
    <form className="one-line" onSubmit={(event) => { event.preventDefault(); if (typed.trim()) void onName(typed.trim()); }}>
      <label>
        {label}
        <input value={typed} autoFocus maxLength={LONGEST} onChange={(event) => setTyped(event.target.value)} />
      </label>
      <button type="submit" className="strong" disabled={!typed.trim()}>Save</button>
      <button type="button" className="done" onClick={onCancel}>Cancel</button>
    </form>
  );
}
