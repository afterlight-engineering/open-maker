import { useEffect, useMemo, useState, type MouseEvent } from "react";
import { api } from "../api/client";
import type { AllDesigns, Root } from "../api/types";
import { DELETES, deletes, keys } from "../bring/context";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import { chosenInApp } from "../explorer/choose";
import { FolderMenu } from "../explorer/FolderMenu";
import { Tree } from "../explorer/Tree";
import { useDrop } from "../explorer/useDrop";
import type { Folders } from "../explorer/useFolders";
import { ARCHIVED, DELETED, FIRST, isFolder, keyOf, nameOf, same, way, wayOf, within, type Where } from "../explorer/where";
import { keep, kept } from "../lib/kept";
import { useEscape } from "../lib/keyboard";
import { ago, measures } from "../lib/words";
import { said } from "../state";
import { Deleted } from "./Deleted";
import { DesignMenu, MoveMenu, Rename, Row } from "./DesignMenu";
import { byRightButton } from "./More";
import { Page } from "./Page";
import { State } from "./Sidebar";
import { Sign } from "./signs";
import { Thumb } from "./Thumb";
import { lastOpen, type Actions } from "./useActions";
import { shownOf, type Listed } from "./useShell";
import { APP } from "./words";
import { useHosted } from "../lib/hosted";

/** As long as a folder's name may be. */
const LONGEST = 60;
const VIEW = "open-maker.view";
const ORDER = "open-maker.order";

const longest = (one: Listed) => Math.max(0, ...(one.size_mm ?? []));
const ORDERS = {
  name: ["Name", (a: Listed, b: Listed) => a.title.localeCompare(b.title, undefined, { numeric: true, sensitivity: "base" })],
  changed: ["Last changed", () => 0], // as they come
  size: ["Largest first", (a: Listed, b: Listed) => longest(b) - longest(a)],
} as const satisfies Record<string, readonly [string, (a: Listed, b: Listed) => number]>;
type Order = keyof typeof ORDERS;
/** A folder in the open one. */
type Inner = Where & { name: string; more: boolean };

const many = (count: number, one: string) => `${count} ${one}${count === 1 ? "" : "s"}`;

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

/**
 * All designs in their folders, as in a file manager: at the left the folders and what lies in them, on top one bar with everything that one can do, and at the bottom where
 * one is. The folders are real ones, made here or in Finder.
 */
export function DesignsPage({ designs, folders, deleted, wrong, open, does, onAll, onBack, onNew, onGone, onClose }: DesignsPageProps) {
  const { roots, here, go, back, forth, inside } = folders;
  const hosted = useHosted();
  const [told, setTold] = useState({ says: "", bad: false });
  const [naming, setNaming] = useState(false); // a new folder, in the open one
  const [asking, setAsking] = useState(false);
  /** What gets another name: a design, or a folder where one asked for it. */
  const [renaming, setRenaming] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [order, setOrder] = useState<Order>(() => (kept(ORDER) as Order) in ORDERS ? (kept(ORDER) as Order) : "changed");
  const [asList, setAsList] = useState(() => kept(VIEW) === "list");
  const [picked, setPicked] = useState<string[]>([]);
  useEffect(() => void keep(ORDER, order), [order]);
  useEffect(() => void keep(VIEW, asList ? "list" : "icons"), [asList]);

  const live = useMemo(() => designs?.filter((one) => !one.archived) ?? [], [designs]);
  const byName = useMemo(() => [...live].sort(ORDERS.name[1]), [live]);
  const marked = open ?? lastOpen();
  const archived = designs?.filter((one) => one.archived) ?? [];
  const wanted = search.trim().toLowerCase();
  const away = !wanted && same(here, ARCHIVED);
  const seen = (away ? archived : live.filter((one) => (wanted ? one.title.toLowerCase().includes(wanted) : same(one, here)))).sort(ORDERS[order][1]);
  const chosen = seen.filter((one) => picked.includes(one.id));
  const root = roots.find((one) => one.id === here.root);
  const missing = root && !root.there ? root : null;
  const inner: Inner[] = wanted || missing ? [] : (inside[keyOf(here)] ?? []).map(({ name, path, more }) => ({ root: here.root, path, name, more }));
  /** Where a new one goes. */
  const into = isFolder(here) && !missing ? here : FIRST;
  const clear = () => setPicked([]);
  useEscape(clear, chosen.length > 0);
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (document.querySelector("[aria-modal=true]")) return; // the settings lie over it, or the help
      const typing = (event.target as HTMLElement).closest("input, textarea, .pop");
      const command = event.metaKey || event.ctrlKey;
      const act = deletes(event) ? (typing || !chosen.length ? undefined : () => { does.delete(chosen); clear(); })
        : command ? { "[": back, "]": forth, a: typing || !seen.length ? undefined : () => setPicked(seen.map((one) => one.id)) }[event.key] : undefined;
      if (!act) return;
      event.preventDefault();
      act();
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
  const nameNew = (where: Where) => {
    goTo(where);
    setNaming(true);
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
    const one = designs?.find((one) => one.id === id);
    if (!one) return;
    const all = chosen.includes(one) ? chosen : [one]; // one of the chosen ones takes the others along
    if (same(to, DELETED)) does.delete(all);
    else if (same(to, ARCHIVED)) does.archive(all, true);
    else does.put(all, to);
    clear();
  });
  const menuOf = (at: "tree" | "tile") => (one: Inner) => {
    const itself = one.path ? null : roots.find(({ id }) => id === one.root);
    const empty = !itself && !one.more && !designs?.some((design) => within(design, one)); // an archived one lies in it, too
    return (
      <FolderMenu
        name={one.name}
        root={itself !== null}
        there={itself?.there ?? true}
        onNew={() => nameNew(one)}
        onRename={() => setRenaming(`${at} ${keyOf(one)}`)}
        onShow={() => show(one)}
        onRemove={empty ? () => void attempt(() => api.removeFolder(one)) : undefined}
        onOut={itself && itself.id !== FIRST.root ? () => void out(itself) : undefined}
      />
    );
  };
  const renamed = (at: "tree" | "tile") => (one: Inner) =>
    renaming === `${at} ${keyOf(one)}` ? <Rename name={one.name} most={LONGEST} onName={(name) => rename(one, name)} onDone={() => setRenaming(null)} /> : null;
  /** One of the chosen ones takes the others along. */
  const drag = (one: Listed) => drops.drag(one.id, chosen.includes(one) && !chosen.every((other) => same(other, one)) ? null : one);
  /** As long as not all are known, no number is better than a wrong one. */
  const count = (one: Inner) => (folders.reading ? "" : many(live.filter((design) => within(design, one)).length, "design"));

  const folder = (one: Inner) => {
    const field = renamed("tile")(one);
    return (
      <li key={one.path} onContextMenu={byRightButton} {...drops.on(one)}>
        <button type="button" className="tile" data-hint={one.name} onClick={() => goTo(one)}>
          <Folder large={!asList} /> {field ? null : <b>{one.name}</b>} {field ? null : asList ? <><small /><small>{count(one)}</small></> : <small>{count(one)}</small>}
        </button>
        {field}
        {menuOf("tile")(one)}
      </li>
    );
  };
  const named = (at: "tree" | "tile") => (one: Listed) => (renaming === `${at} ${one.id}` ? <Rename name={one.title} onName={(name) => does.rename(one, name)} onDone={() => setRenaming(null)} /> : null);
  const menuFor = (at: "tree" | "tile") => (one: Listed) => <DesignMenu one={one} folders={folders} does={does} onRename={() => setRenaming(`${at} ${one.id}`)} />;
  const design = (one: Listed) => {
    const field = named("tile")(one);
    const changed = one.versions ? ago(one.changed_at) : "Nothing drawn yet";
    const where = wanted || away ? wayOf(one, roots) : null;
    return (
      <li key={one.id} data-chosen={chosen.includes(one) || undefined} onContextMenu={byRightButton} {...(field ? null : drag(one))}>
        <button type="button" className="tile" data-hint={one.title} aria-current={one.id === marked ? "true" : undefined} aria-pressed={chosen.length ? chosen.includes(one) : undefined} onClick={(event) => press(event, one)}>
          <Thumb design={one.id} number={shownOf(one)} large={!asList} /> {field ? null : <b>{one.title}</b>}{" "}
          {field ? null : asList ? <><small><State of={one} /> {changed}</small> <small>{where ?? (one.size_mm ? measures(one.size_mm) : "")}</small></> : <small><State of={one} /> {where ?? changed}</small>}
        </button>
        {field}
        {chosen.includes(one) ? <span className="picked"><Sign name="tick" size="small" /></span> : null}
        {menuFor("tile")(one)}
      </li>
    );
  };
  const nothing = designs && !missing && !wanted && !seen.length && !inner.length && !naming;
  /** Always there, so that one can drop something on it. */
  const place = (one: Where, sign: "archive" | "delete", count: number) => (
    <button type="button" className="branch-alone" aria-current={same(one, here) ? "true" : undefined} onClick={() => goTo(one)} {...drops.on(one)}><Sign name={sign} /> <span>{nameOf(one, roots)}</span> <small>{count || ""}</small></button>
  );

  return (
    <Page
      title="My projects"
      onClose={onClose}
      beside={
        <div className="folders">
          <div className="branches">
            <Tree folders={folders} label="Folders" here={here} onGo={goTo} drops={drops} instead={renamed("tree")} menu={menuOf("tree")} designs={{ all: byName, open: marked, onOpen: does.open, instead: named("tree"), menu: menuFor("tree"), drag }} />
            {hosted ? null : <button type="button" className="branch-alone" data-quiet data-hint="Add folder" data-more="One that you have already, from anywhere on this computer" disabled={asking} onClick={() => void add()}><Sign name="new" /> <span>{asking ? "Choose it in the other window" : "Add folder"}</span></button>}
          </div>
          <div className="put-away">
            {place(ARCHIVED, "archive", archived.length)}
            {place(DELETED, "delete", deleted)}
          </div>
        </div>
      }
      onto={wanted || missing ? undefined : drops.on(here)}
      over={
        <div className="files-bar">
          <IconButton icon="unfold" label="Back" data-hotkey={keys("[")} disabled={!back} onClick={back} />
          <IconButton icon="fold" label="Forward" data-hotkey={keys("]")} disabled={!forth} onClick={forth} />
          <h2 data-hint={nameOf(here, roots)}>{wanted ? "In all folders" : nameOf(here, roots)}</h2>
          {wanted || !isFolder(here) ? null : menuOf("tree")({ ...here, name: nameOf(here, roots), more: inner.length > 0 })}
          <i className="space" />
          <label className="search"><Sign name="search" /><input type="search" aria-label="Search all folders" placeholder="Search" value={search} onChange={(event) => setSearch(event.target.value)} /></label>
          <div className="choice" role="group" aria-label="Shown as">
            <button type="button" aria-label="Icons" data-hint="Icons" aria-pressed={!asList} onClick={() => setAsList(false)}><Sign name="cards" /></button>
            <button type="button" aria-label="List" data-hint="List" data-more="With the day and the size of each" aria-pressed={asList} onClick={() => setAsList(true)}><Sign name="rows" /></button>
          </div>
          <div className="drops-down">
            <Pop className="icon-button" label="Order" more={ORDERS[order][0]} button={<Sign name="sort" />}>
              {(close) => (Object.keys(ORDERS) as Order[]).map((one) => <button key={one} type="button" aria-pressed={one === order} onClick={() => { close(); setOrder(one); }}><b>{ORDERS[one][0]}</b></button>)}
            </Pop>
          </div>
          <div className="drops-down">
            <Pop className="strong" label="New" button={<><Sign name="new" /> New <Icon name="down" size="small" /></>}>
              {(close) => (
                <>
                  <Row sign="designs" says="Design" onPress={() => { close(); onNew(into); }} />
                  <Row sign="folder" says="Folder" onPress={() => nameNew(into)} />{/* the field for its name takes the focus, and that closes this */}
                </>
              )}
            </Pop>
          </div>
        </div>
      }
      foot={
        <div className="files-foot">
          {chosen.length ? (
            <div className="chosen" role="toolbar" aria-label="The chosen designs">
              <b>{chosen.length} of {seen.length} chosen</b>
              <button type="button" className="done" onClick={() => { does.archive(chosen, !away); clear(); }}>{away ? "Bring back" : "Archive"}</button>
              <button type="button" className="done" onClick={() => does.save(chosen, "3mf")}>Download as 3MF</button>
              <MoveMenu ones={chosen} folders={folders} does={does} />
              <button type="button" className="done" data-hint="You can bring them back, under Deleted" data-hotkey={DELETES} onClick={() => { does.delete(chosen); clear(); }}>Delete</button>
              <IconButton icon="close" label="Choose none" onClick={clear} />
            </div>
          ) : (
            <>
              {here.path ? (
                <nav aria-label="The way to this folder">
                  {way(here).map((one, at) => <span key={keyOf(one)}>{at ? <Sign name="into" size="small" /> : null}<button type="button" aria-current={same(one, here) ? "true" : undefined} onClick={() => goTo(one)} {...drops.on(one)}><Sign name="folder" size="small" /> <b>{nameOf(one, roots)}</b></button></span>)}
                </nav>
              ) : null}
              <p role="status">{folders.reading ? "Still looking through your folders" : missing ? "Not plugged in" : same(here, DELETED) && !wanted ? "" : [inner.length ? many(inner.length, "folder") : "", many(seen.length, "design")].filter(Boolean).join(", ")}</p>
            </>
          )}
        </div>
      }
    >
      {wrong || told.says ? <p className={wrong || told.bad ? "red" : undefined} role={wrong || told.bad ? "alert" : "status"}>{wrong || told.says}</p> : null}
      {missing ? <p>“{missing.name}” isn’t there right now. It was at <b>{missing.shown}</b>. If that’s on a drive, plug the drive in, and everything is here again. If you renamed or moved the folder, add it once more.</p> : null}
      {same(here, DELETED) && !wanted ? <Deleted count={deleted} onAll={onAll} onBack={onBack} /> : null}
      {nothing && !same(here, DELETED) ? <p className="hint">{away ? "Nothing is archived." : live.length ? "There’s nothing in here yet. Drag a design here, or make a new one." : `None ${designs.length ? "here" : "yet"}. Say what you need, and the ${designs.length ? "next" : "first"} one stands here.`}</p> : null}
      {wanted && !seen.length ? <p>None of them is called “{search.trim()}”.</p> : null}
      {seen.length || inner.length || naming ? (
        <div className="tiles" data-list={asList || undefined} data-away={away || undefined}>
          {asList ? (
            <div className="sorted-by" role="group" aria-label="Order">
              {([["name", "Name"], ["changed", "Changed"], ["size", wanted || away ? "Where" : "Size"]] as const).map(([one, says]) => <button key={one} type="button" aria-pressed={order === one} disabled={one === "size" && (away || wanted !== "")} onClick={() => setOrder(one)}>{says} {order === one ? <Icon name="down" size="small" /> : null}</button>)}
            </div>
          ) : null}
          {inner.length || naming ? (
            <ul aria-label="Folders in it">
              {naming ? <li className="named-now"><span className="tile"><Folder large={!asList} /></span><Rename name="" says="Name of the new folder" most={LONGEST} onName={(name) => attempt(() => api.newFolder(here, name))} onDone={() => setNaming(false)} /></li> : null}
              {inner.map(folder)}
            </ul>
          ) : null}
          {seen.length ? <ul aria-label={away ? "Archived" : "Designs"}>{seen.map(design)}</ul> : null}
        </div>
      ) : null}
    </Page>
  );
}

/** A folder as large as the pictures of the designs beside it, or as small as in a list. */
function Folder({ large }: { large: boolean }) {
  if (!large) return <span className="thumb"><Sign name="folder" /></span>;
  return (
    <span className="thumb large">
      <svg className="big-folder" viewBox="0 0 64 50" aria-hidden="true"><path d="M3 8a5 5 0 0 1 5-5h14.500l6 6H56a5 5 0 0 1 5 5v28a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5Z" /><path d="M3 18h58v24a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5Z" /></svg>
    </span>
  );
}
