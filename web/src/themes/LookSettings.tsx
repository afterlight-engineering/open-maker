import { useEffect, useId, useRef, useState, type DragEvent, type ReactNode } from "react";
import { api } from "../api/client";
import { evenColumns, useRoom } from "../lib/rows";
import { chooseLook, useDark, useLook, type Look as Choice } from "../start/look";
import { add, beginChange, beginOwn, canUndo, choose, DRAFT, endChange, onIn, remove, saveDraft, setColour, takeFromPlugins, throwAway, undoOne, useThemes, type Field } from "./on";
import { Picker } from "./Picker";
import { Picture } from "./Picture";
import { isUsual, READY, THEIR_OWN, USUAL } from "./ready";
import { asFile, fileName, isName, LOOKS, MAX_NAME, NoTheme, readFile, type Colours, type Look, type Theme } from "./theme";
import { workOut, type Painted } from "./work-out";

const CHOICES: [Choice, string][] = [["light", "Light"], ["dark", "Dark"], ["auto", "As the computer"]];
const OWN: [Field, string, string][] = [["accent", "Accent", "The large line, buttons, sliders"], ["ground", "Background", "And with it the cards and the grid"], ["text", "Text", "All words"], ["light", "Light", "The sun, the lamp, marks"]];

/** The part "Themes" of the settings, whole as it is: light and dark, the themes, and one's own. It needs nothing from around it. */
export function LookSettings() {
  const all = useThemes();
  const look: Look = useDark() ? "dark" : "light";
  const chosen = useLook();
  const [making, setMaking] = useState(false);
  const [told, setTold] = useState<{ says: ReactNode; bad?: boolean } | null>(null);
  const [over, setOver] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const [gone, setGone] = useState<Theme | null>(null);

  // A plugin may have come or gone since. Without an answer it stays as it was.
  useEffect(() => void api.plugins().then(({ plugins }) => takeFromPlugins(plugins), () => undefined), []);

  const { id, theme } = onIn(look, all);
  const { moved } = workOut(theme[look], look);
  const say = (says: ReactNode, bad = false) => {
    setGone(null);
    setTold({ says, bad });
  };
  const put = (which: string) => {
    choose(which);
    setTold(null);
    if (which !== DRAFT) setMaking(false);
  };
  const bring = async (brought: Blob | undefined) => {
    if (!brought) return;
    try {
      const read = await readFile(brought);
      add(read);
      setMaking(false);
      say(`“${read.name}” is here, and it is on.`);
    } catch (error) {
      say(error instanceof NoTheme ? `This is not a theme that Open Maker can use. ${error.message}` : "This file could not be read.", true);
    }
  };
  const drop = (event: DragEvent) => {
    event.preventDefault();
    event.stopPropagation(); // anywhere else a file goes along with the next message
    setOver(false);
    void bring(event.dataTransfer.files[0]);
  };
  const throwOne = (which: string) => {
    const it = all.own[which];
    if (!it) return;
    remove(which);
    setTold(null);
    setGone(it);
  };

  const tile = (which: string, { name, by, ...colours }: Theme, own = false) => (
    <Tile key={which} name={name} by={by === "Afterlight Engineering" || which === DRAFT ? "" : by} colours={colours[look]} look={look} more={isUsual(which, look) ? THEIR_OWN[look] : undefined} on={which === id} onChoose={() => put(which)} onThrow={own ? () => throwOne(which) : undefined} />
  );
  const [measure, room] = useRoom("--theme-least");
  const tiles = [READY, all.own, all.plugins].reduce((sum, some) => sum + Object.keys(some).length, 0) + (all.draft ? 1 : 0) + (making ? 0 : 1);
  return (
    <div className="look-settings" data-over={over || undefined} onDragEnter={(event) => event.stopPropagation()} onDragOver={(event) => { event.preventDefault(); event.stopPropagation(); setOver(true); }} onDragLeave={(event) => event.currentTarget.contains(event.relatedTarget as Node) || setOver(false)} onDrop={drop}>
      <div className="choice" role="group" aria-label="Light or dark">
        {CHOICES.map(([one, says]) => <button key={one} type="button" aria-pressed={chosen === one} onClick={() => chooseLook(one)}>{says}</button>)}
      </div>

      {making ? <Own look={look} theme={theme} moved={moved} onSaved={(name) => { setMaking(false); say(`“${name}” is saved, and stands with the others.`); }} onClose={() => setMaking(false)} /> : null}

      <fieldset className="themes" ref={measure} style={evenColumns(tiles, room)}>
        <legend className="unseen">Theme</legend>
        {Object.entries(READY).map(([which, one]) => tile(which, one))}
        {Object.entries(all.own).map(([which, one]) => tile(which, one, true))}
        {Object.entries(all.plugins).map(([which, one]) => tile(which, one))}
        {all.draft ? tile(DRAFT, { ...all.draft.theme, name: "Yours, not saved yet" }) : null}
        {making ? null : (
          <button type="button" className="theme make" onClick={() => { beginOwn(); setTold(null); setMaking(true); }}>
            <span className="ring" aria-hidden="true" />
            <b>{all.draft ? "Go on with yours" : "Make your own"}</b>
          </button>
        )}
      </fieldset>

      {making ? null : <Moved moved={moved} />}
      <div className="look-line">
        <Where light={onIn("light", all)} dark={onIn("dark", all)} look={look} />
        <span className="look-files">
          <button type="button" className="link" onClick={() => file.current?.click()}>Bring a theme in</button>
          <button type="button" className="link" onClick={() => download(theme)}>Take this one with you</button>
        </span>
        <input ref={file} type="file" accept=".json,application/json" hidden aria-label="A file with a theme" onChange={(event) => { void bring(event.target.files?.[0]); event.target.value = ""; }} />
      </div>
      <p className={told?.bad ? "red" : "hint"} role="status">
        {told?.says}
        {gone ? <>“{gone.name}” is gone. <button type="button" className="link" onClick={() => { add(gone); setGone(null); }}>Bring it back</button></> : null}
      </p>
      {over ? <p className="drop-a-theme" aria-hidden="true">Let go, and the theme is here</p> : null}
    </div>
  );
}

function Tile({ name, by, colours, look, more, on, onChoose, onThrow }: { name: string; by: string; colours: Colours; look: Look; more: Record<string, string> | undefined; on: boolean; onChoose: () => void; onThrow?: (() => void) | undefined }) {
  return (
    <div className="theme" data-on={on || undefined}>
      <label>
        <input type="radio" name="theme" checked={on} onChange={onChoose} />
        <Picture colours={colours} look={look} more={more} />
        {on ? (
          <svg className="theme-tick" width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><circle cx="11" cy="11" r="11" /><path d="m6.5 11.4 3.1 3.1 6-6.4" /></svg>
        ) : null}
        <b>{name}</b>{" "}
        {by ? <small>by {by}</small> : null}
      </label>
      {onThrow ? <button type="button" className="theme-throw" aria-label={`Throw “${name}” away`} data-hint="Throw it away" onClick={onThrow}><svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="m2 2 8 8M10 2l-8 8" /></svg></button> : null}
    </div>
  );
}

/** Which theme is on by day and by night, and the one step to have it otherwise. */
function Where({ look, ...on }: { look: Look } & Record<Look, { id: string; theme: Theme }>) {
  const other: Look = look === "light" ? "dark" : "light";
  const [here, there] = [on[look], on[other]];
  const name = (one: typeof here) => (one.id === DRAFT ? "Yours" : one.theme.name);
  if (here.id !== there.id) {
    const usual = LOOKS.every((one) => on[one].id === USUAL[one]);
    return <p className="hint">{name(on.light)} in light, {name(on.dark)} in dark. {usual ? null : <button type="button" className="link" onClick={() => choose(here.id)}>{name(here)} in both</button>}</p>;
  }
  return <p className="hint">{name(here)}, in light and in dark. {here.id === DRAFT || here.id === USUAL[other] ? null : <button type="button" className="link" onClick={() => choose(USUAL[other], other)}>Only in {look}</button>}</p>;
}

/** One's own theme: four colours, and everything else follows from them at once. */
function Own({ look, theme, moved, onSaved, onClose }: { look: Look; theme: Theme; moved: Painted["moved"]; onSaved: (name: string) => void; onClose: () => void }) {
  const [field, setField] = useState<Field>("accent");
  const [name, setName] = useState("");
  const all = useThemes();
  const label = OWN.find(([one]) => one === field)![1];
  const nameId = useId();
  const whole = useRef<HTMLElement>(null);
  useEffect(() => {
    whole.current?.scrollIntoView?.({ block: "nearest" });
  }, []);
  const save = () => {
    if (saveDraft(name)) onSaved(name.trim());
  };
  return (
    <section className="own" aria-label="Your own theme" ref={whole}>
      <div className="own-colours">
        {OWN.map(([one, says, what]) => (
          <button key={one} type="button" aria-pressed={field === one} onClick={() => setField(one)}>
            <i style={{ background: theme[look][one] }} />
            <span><b>{says}</b><small>{what}</small></span>
          </button>
        ))}
        <p className="hint">{look === "light" ? "Dark" : "Light"} follows, until you change it there.</p>
      </div>
      <Picker key={`${field}-${look}`} label={label} colour={theme[look][field]} onBegin={beginChange} onPick={(colour) => setColour(look, field, colour)} onEnd={endChange} />
      <Moved moved={moved} />
      <form className="own-end" onSubmit={(event) => { event.preventDefault(); save(); }}>
        <button type="button" className="text-button" disabled={!canUndo()} onClick={undoOne}>Undo</button>
        {all.draft ? <button type="button" className="text-button" onClick={() => { throwAway(); onClose(); }}>Throw it away</button> : <button type="button" className="text-button" onClick={onClose}>Close</button>}
        <span className="space" />
        <label className="unseen" htmlFor={nameId}>Its name</label>
        <input id={nameId} value={name} maxLength={MAX_NAME} placeholder="Give it a name" autoComplete="off" onChange={(event) => setName(event.target.value)} />
        <button type="submit" className="strong" disabled={!all.draft || !isName(name)}>Save as a theme</button>
      </form>
    </section>
  );
}

const NAMES: Record<keyof Colours, string> = { ground: "the background", paper: "the cards", text: "the text", accent: "the accent", light: "the light", grid: "the grid" };

/** Colours that could not be read or seen were moved. In one small line it says which, and why. */
function Moved({ moved }: { moved: Painted["moved"] }) {
  return <p className="hint moved" role="status">{inWords(moved)}</p>;
}

export function inWords(moved: Painted["moved"]): string {
  const parts = (["lighter", "darker"] as const).flatMap((way) => {
    const names = (Object.keys(moved) as (keyof Colours)[]).filter((field) => moved[field] === way).map((field) => NAMES[field]);
    if (!names.length) return [];
    const list = names.length === 1 ? names[0]! : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
    return [{ list, way, many: names.length > 1 || names[0] === NAMES.paper }];
  });
  if (!parts.length) return "";
  const [first, second] = parts as [(typeof parts)[0], (typeof parts)[0] | undefined];
  const says = `${first.list} ${first.many ? "are" : "is"} a little ${first.way}${second ? `, and ${second.list} a little ${second.way}` : ""}`;
  return `${says[0]!.toUpperCase()}${says.slice(1)} than chosen, so that everything can be read.`;
}

function download(theme: Theme) {
  const address = URL.createObjectURL(new Blob([asFile(theme)], { type: "application/json" }));
  const link = Object.assign(document.createElement("a"), { href: address, download: fileName(theme) });
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(address), 1000);
}

