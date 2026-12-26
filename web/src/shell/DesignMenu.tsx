import { useEffect, useRef, useState, type ReactElement, type ReactNode } from "react";
import { Tree } from "../explorer/Tree";
import type { Folders } from "../explorer/useFolders";
import { same, type Where } from "../explorer/where";
import { More } from "./More";
import { Sign, type SignName } from "./signs";
import type { Actions, FileKind } from "./useActions";
import type { Listed } from "./useShell";
import { FILES } from "./words";
import { useHosted } from "../lib/hosted";

const KINDS: [FileKind, string][] = [["3mf", "With its size in millimetres"], ["stl", "Only the shape, for any program"], ["step", "For CAD programs and workshops"]];

interface DesignMenuProps {
  one: Listed;
  folders: Folders;
  does: Actions;
  /** It is on the screen, so it needn't be opened. */
  here?: boolean;
  onRename: () => void;
  /** On a phone this is the one menu, and what has no room in the bar stands here first. Without a `press` it can't be done right now. */
  more?: { sign: ReactElement; says: string; press: (() => void) | undefined }[] | undefined;
}

/** Everything one can do with a design: the same on its tile, on its line in the list, and beside its name when it is open. */
export function DesignMenu({ one, folders, does, here = false, onRename, more }: DesignMenuProps) {
  const hosted = useHosted();
  return (
    <More says={`More for ${one.title}`}>
      {(close) => (
        <Views first={(go) => {
          const then = (work: () => void) => () => { close(); work(); };
          return (
            <>
              {more?.map(({ sign, says, press }) => <Row key={says} sign={sign} says={says} off={!press} onPress={then(() => press?.())} />)}
              {more ? <hr /> : null}
              {here ? null : <Row sign="open" says="Open" onPress={then(() => does.open(one))} />}
              <Row sign="rename" says="Rename" onPress={onRename} />{/* the field for the name takes the focus, and that closes this */}
              <Row sign="twice" says="Duplicate" onPress={then(() => does.duplicate(one))} />
              <Row sign="folder" says="Move to a folder" more onPress={() => go("move")} />
              {hosted ? null : <Row sign="out" says={`Show in ${FILES}`} onPress={then(() => does.show(one))} />}
              {one.shown && !more ? <Row sign="save" says="Download" more onPress={() => go("save")} /> : null}
              <Row sign="archive" says={one.archived ? "Bring back" : "Archive"} onPress={then(() => does.archive([one], !one.archived))} />
              <Row sign="delete" says="Delete" apart onPress={then(() => does.delete([one]))} />
            </>
          );
        }} ones={[one]} folders={folders} does={does} close={close} />
      )}
    </More>
  );
}

/** For several at once, as a button of its own: only where they go. */
export function MoveMenu({ ones, folders, does }: { ones: Listed[]; folders: Folders; does: Actions }) {
  return <More says="Move to a folder" sign="folder">{(close) => <Views ones={ones} folders={folders} does={does} close={close} />}</More>;
}

type View = "first" | "move" | "new" | "save";

/** One list, whose rows can lead to another one in the same place, and back. */
function Views({ first, ones, folders, does, close }: { first?: (go: (view: View) => void) => ReactNode; ones: Listed[]; folders: Folders; does: Actions; close: () => void }) {
  const [view, setView] = useState<View>(first ? "first" : "move");
  const box = useRef<HTMLDivElement>(null);
  const begun = useRef(false);
  useEffect(() => {
    if (begun.current || view === "move") ["input", "[role=treeitem][tabindex='0']", "button"].map((what) => box.current?.querySelector<HTMLElement>(what)).find(Boolean)?.focus({ preventScroll: true });
    begun.current = true;
  }, [view]);
  const back = (says: string, to: View) => <button type="button" className="go-back" onClick={() => setView(to)}><Sign name="back" size="small" /> <b>{says}</b></button>;
  const [one, ...others] = ones;
  const here = one && others.every((other) => same(other, one)) ? one : null; // where all of them lie
  const put = (to: Where) => {
    if (!folders.roots.find(({ id }) => id === to.root)?.there) return;
    close();
    does.put(ones, to);
  };
  return (
    <div className="views-of" data-view={view} ref={box}>
      {view === "first" && first ? first(setView) : null}
      {view === "move" ? (
        <>
          {first ? back("Move to a folder", "first") : null}
          <Tree folders={folders} label="Into which folder" here={here} onGo={put} />
          <Row says="Into a new folder" more onPress={() => setView("new")} />
        </>
      ) : null}
      {view === "new" ? (
        <>
          {back("Into a new folder", "move")}
          <Field label="Name of the new folder" onName={async (name) => { if (await does.putNew(ones, name)) close(); }} />
        </>
      ) : null}
      {view === "save" ? (
        <>
          {back("Download", "first")}
          {KINDS.map(([kind, says]) => <button key={kind} type="button" onClick={() => { close(); does.save(ones, kind); }}><b>{kind.toUpperCase()}</b> <span>{says}</span></button>)}
        </>
      ) : null}
    </div>
  );
}

export function Row({ sign, says, more = false, apart = false, off = false, onPress }: { sign?: SignName | ReactElement; says: string; more?: boolean; apart?: boolean; off?: boolean; onPress: () => void }) {
  return <button type="button" className={apart ? "apart" : undefined} disabled={off} onClick={onPress}>{typeof sign === "string" ? <Sign name={sign} /> : sign} <b>{says}</b>{more ? <span><Sign name="into" size="small" /></span> : null}</button>;
}

function Field({ label, onName }: { label: string; onName: (name: string) => Promise<void> }) {
  const [typed, setTyped] = useState("");
  return (
    <form onSubmit={(event) => { event.preventDefault(); if (typed.trim()) void onName(typed.trim()); }}>
      <input aria-label={label} placeholder={label} value={typed} maxLength={60} onChange={(event) => setTyped(event.target.value)} />
      <button type="submit" disabled={!typed.trim()}><b>Make it</b></button>
    </form>
  );
}

/** In the place of the name of a design or a folder. Saved with Enter or when one leaves it, and as it was with Escape. */
export function Rename({ name, says = `Another name for ${name}`, most = 80, onName, onDone }: { name: string; says?: string; most?: number; onName: (name: string) => Promise<unknown>; onDone: () => void }) {
  const save = (typed: string) => {
    if (typed.trim() && typed.trim() !== name) void onName(typed.trim()).then(onDone);
    else onDone();
  };
  return (
    <input
      className="rename" aria-label={says} placeholder={name ? undefined : says} defaultValue={name} maxLength={most} autoFocus
      onFocus={(event) => event.target.select()}
      onBlur={(event) => save(event.currentTarget.value)}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Escape") event.currentTarget.value = name;
        if (event.key === "Escape" || (event.key === "Enter" && !event.nativeEvent.isComposing)) event.currentTarget.blur();
      }}
    />
  );
}
