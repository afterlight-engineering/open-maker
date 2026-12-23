import { useEffect, useRef, useState, type ReactNode } from "react";
import { More } from "./More";
import { Sign, type SignName } from "./signs";
import type { Actions, FileKind } from "./useActions";
import type { Listed } from "./useShell";
import { FILES } from "./words";

const KINDS: [FileKind, string][] = [["3mf", "With its size in millimetres"], ["stl", "Only the shape, for any program"], ["step", "For CAD programs and workshops"]];

interface DesignMenuProps {
  one: Listed;
  groups: string[];
  does: Actions;
  /** It is on the screen, so it needn't be opened. */
  here?: boolean;
  onRename: () => void;
}

/** Everything one can do with a design: the same on its tile, on its line in the list, and beside its name when it is open. */
export function DesignMenu({ one, groups, does, here = false, onRename }: DesignMenuProps) {
  return (
    <More says={`More for ${one.title}`}>
      {(close) => (
        <Views first={(go) => {
          const then = (work: () => void) => () => { close(); work(); };
          return (
            <>
              {here ? null : <Row sign="open" says="Open" onPress={then(() => does.open(one))} />}
              <Row sign="rename" says="Rename" onPress={onRename} />{/* the field for the name takes the focus, and that closes this */}
              <Row sign="twice" says="Duplicate" onPress={then(() => does.duplicate(one))} />
              <Row sign="folder" says="Move to a folder" more onPress={() => go("move")} />
              <Row sign="out" says={`Show in ${FILES}`} onPress={then(() => does.show(one))} />
              {one.shown ? <Row sign="save" says="Download" more onPress={() => go("save")} /> : null}
              <Row sign="archive" says={one.archived ? "Bring back" : "Archive"} onPress={then(() => does.archive([one], !one.archived))} />
              <Row sign="delete" says="Delete" apart onPress={then(() => does.delete([one]))} />
            </>
          );
        }} ones={[one]} groups={groups} does={does} close={close} />
      )}
    </More>
  );
}

/** For several at once, as a button of its own: only where they go. */
export function MoveMenu({ ones, groups, does }: { ones: Listed[]; groups: string[]; does: Actions }) {
  return <More says="Move to a folder" sign="folder">{(close) => <Views ones={ones} groups={groups} does={does} close={close} />}</More>;
}

type View = "first" | "move" | "new" | "save";

/** One list, whose rows can lead to another one in the same place, and back. */
function Views({ first, ones, groups, does, close }: { first?: (go: (view: View) => void) => ReactNode; ones: Listed[]; groups: string[]; does: Actions; close: () => void }) {
  const [view, setView] = useState<View>(first ? "first" : "move");
  const box = useRef<HTMLDivElement>(null);
  const begun = useRef(false);
  useEffect(() => {
    if (begun.current) (box.current?.querySelector<HTMLElement>("input") ?? box.current?.querySelector<HTMLElement>("button"))?.focus({ preventScroll: true });
    begun.current = true;
  }, [view]);
  const back = (says: string, to: View) => <button type="button" className="go-back" onClick={() => setView(to)}><Sign name="back" size="small" /> <b>{says}</b></button>;
  const put = (group: string | null) => () => { close(); does.put(ones, group); };
  const [inside, all] = [ones[0]?.group ?? null, ones.length > 1];
  return (
    <div className="views-of" data-view={view} ref={box}>
      {view === "first" && first ? first(setView) : null}
      {view === "move" ? (
        <>
          {first ? back("Move to a folder", "first") : null}
          {inside !== null || all ? <Row says={all || inside === null ? "Out of their folders" : `Out of “${inside}”`} onPress={put(null)} /> : null}
          {groups.filter((name) => all || name !== inside).map((name) => <Row key={name} says={`Into “${name}”`} onPress={put(name)} />)}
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

function Row({ sign, says, more = false, apart = false, onPress }: { sign?: SignName; says: string; more?: boolean; apart?: boolean; onPress: () => void }) {
  return <button type="button" className={apart ? "apart" : undefined} onClick={onPress}>{sign ? <Sign name={sign} /> : null} <b>{says}</b>{more ? <span><Sign name="into" size="small" /></span> : null}</button>;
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

/** In the place of its name. Saved with Enter or when one leaves it, and as it was with Escape. */
export function Rename({ one, does, onDone }: { one: Listed; does: Actions; onDone: () => void }) {
  const save = (typed: string) => {
    if (typed.trim() && typed.trim() !== one.title) void does.rename(one, typed.trim()).then(onDone);
    else onDone();
  };
  return (
    <input
      className="rename" aria-label={`Another name for ${one.title}`} defaultValue={one.title} maxLength={80} autoFocus
      onFocus={(event) => event.target.select()}
      onBlur={(event) => save(event.currentTarget.value)}
      onKeyDown={(event) => {
        event.stopPropagation();
        if (event.key === "Escape") event.currentTarget.value = one.title;
        if (event.key === "Escape" || (event.key === "Enter" && !event.nativeEvent.isComposing)) event.currentTarget.blur();
      }}
    />
  );
}
