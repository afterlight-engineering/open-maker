import { useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import type { CheckRow, Filament } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { sample, type Paint } from "../filaments/look";
import { nameOf } from "../filaments/words";
import { onRelease } from "../lib/release";
import { measures } from "../lib/words";
import { letGo } from "../live/live";
import type { Parts } from "./useParts";
import "./parts.css";

export interface PartsCardProps {
  parts: Parts;
  left: number;
  below: boolean;
  /** Reset and Save, when they stand nowhere else. */
  unsaved?: ReactNode;
  rests?: boolean;
  colour: Paint;
  /** The design's name, at the top of the tree. */
  title?: string | undefined;
  /** What each part is printed in, so that the tree says it by its name. */
  filament?: ((part: string) => Filament | undefined) | undefined;
  /** What one sets for the colour of one part, or with `null` of the design (filaments/Colour.tsx). */
  colouring?: ((part: string | null, onPicking: (open: boolean) => void) => ReactNode) | undefined;
  onPicking?: (open: boolean) => void;
}

const nothing = () => {};
/** No part is called so: it is the top of the tree, the design itself. */
const WHOLE = "\u0000";
const seen = (row: HTMLElement | null) => row?.scrollIntoView?.({ block: "nearest" });
/** What joins a line of the tree to the one that holds it, one for each step in: a line that goes on, a branch, the last branch, or air. */
type Guide = "pipe" | "tee" | "end" | "none";
type Line = { key: string; guides: Guide[] } & ({ at: number } | { group: string; ats: number[]; folded: boolean });

/**
 * Which parts there are, and what one can do with them: a tree, with the design at the top and its parts under it, like the
 * list of objects in a slicer. It stands beside the design, and folds away to one word.
 */
export function PartsCard({ parts, left, below, unsaved, rests, colour, title, filament, colouring, onPicking = nothing }: PartsCardProps) {
  const [painting, setPainting] = useState<string | null>(null);
  const [shut, setShut] = useState(false);
  const [foldedGroups, setFoldedGroups] = useState<ReadonlySet<string>>(new Set());
  const [here, setHere] = useState(WHOLE); // the one line of the tree that Tab stops at
  const { list, about, fresh, hidden, lit, apart, open, bent, joints } = parts;
  const style = { left } as CSSProperties;
  if (parts.folded) {
    return (
      <button type="button" className="card pill parts-pill" data-below={below || undefined} style={style} onClick={() => parts.fold(false)}>
        <Icon name="parts" /> {list.length} parts
      </button>
    );
  }
  const comesApart = about?.parts.some((part) => part.move.some((side) => side !== 0));
  const closed = shut && lit === null; // a part that is pressed in the view opens the tree, so that one sees its line
  const alone = hidden.size === list.length - 1 ? list.findIndex((_, at) => !hidden.has(at)) : null;
  const named = (part: string) => {
    const its = filament?.(part);
    return its ? nameOf(its) : null;
  };
  const lockedOf = (part: string) => filament?.(part)?.locked;
  const needed = filamentsOf(list, filament, colour);
  const lines = closed ? [] : linesOf(rowsOf(list), list, (group, ats) => foldedGroups.has(group) && !ats.includes(lit ?? -1));
  const stop = lines.some((line) => line.key === here) ? here : WHOLE;
  const line = (key: string, guides: Guide[]) => ({ role: "treeitem", "aria-level": guides.length + 1, tabIndex: key === stop ? 0 : -1, style: { "--depth": guides.length } as CSSProperties, onFocus: () => setHere(key) });
  const row = (at: number, guides: Guide[]) => {
    const part = list[at]!;
    return (
      <li key={part.name} className="part" {...line(part.name, guides)} aria-label={part.name} ref={painting === part.name || lit === at ? seen : undefined} data-hidden={hidden.has(at) || undefined}>
        <Guides guides={guides} />
        <span className="part-sign" aria-hidden="true" data-hint={part.bought ? "Bought, not printed" : undefined}>
          <i className="twig" />
          <Icon name={part.bought ? "cart" : "piece"} size="small" />
        </span>
        <button type="button" className="icon-button" aria-label={`Show ${part.name}`} aria-pressed={!hidden.has(at)} data-hint={hidden.has(at) ? "Show it" : "Hide it"} data-more={hidden.has(at) ? undefined : "To see what’s behind it. Your download still has it"} onClick={() => parts.hide(at)}>
          <Icon name={hidden.has(at) ? "hidden" : "view"} />
        </button>
        {part.bought ? (colouring ? <span className="icon-button" aria-hidden="true" /> : null) : colouring ? <Dot paint={colour.parts?.[part.name] ?? colour} label={`Colour of ${part.name}`} more={lockedOf(part.name) ?? "Choose the filament for this part alone"} open={painting === part.name} onClick={() => setPainting(painting === part.name ? null : part.name)} /> : null}
        <button type="button" className="its-name" aria-pressed={lit === at} data-hint={`${part.label ? `${part.name}. ` : ""}${part.bought ? `Buy: ${part.bought}. ` : ""}${measures(part.size_mm)}. ${lit === at ? "Show all of them alike again" : "Light it up"}`} onClick={() => parts.light(at)}>
          <b>{part.label ?? part.name}</b>
          {part.bought ? <span data-bought>Buy: {part.bought}</span> : lockedOf(part.name) ? <span data-locked><Icon name="lock" size="small" /><span>{named(part.name) ?? measures(part.size_mm)}</span></span> : <span>{named(part.name) ?? measures(part.size_mm)}</span>}
        </button>
        <span className="acts" data-on={open.has(at) || alone === at || undefined}>
          {about?.parts[at]?.opens ? <button type="button" className="text-button" aria-label={`${open.has(at) ? "Close" : "Open"} ${part.name}`} disabled={hidden.has(at)} onClick={() => parts.lift(at)}>{open.has(at) ? "Close" : "Open"}</button> : null}
          <button type="button" className="icon-button only" aria-label={`Show only ${part.name}`} aria-pressed={alone === at} data-hint={alone === at ? "Show all of them again" : "Show only this"} onClick={() => parts.only(at)}>
            <Icon name="spot" />
          </button>
        </span>
        {painting === part.name ? colouring?.(part.name, onPicking) : null}
      </li>
    );
  };
  return (
    <section className="card parts" aria-label="Parts" data-below={below || undefined} style={style}>
      <div className="head">
        <b>Parts</b>
        {unsaved}
        <IconButton icon="unfold" label="Fold the parts away" onClick={() => parts.fold(true)} />
      </div>
      <ul className="tree" role="tree" aria-label={`Parts of ${title || "the design"}`} onKeyDown={walk}>
        <li className="whole" {...line(WHOLE, [])} aria-expanded={!closed} aria-label={title || "The design"} ref={painting === WHOLE ? seen : undefined}>
          <button type="button" className="fold" aria-label={closed ? "Show the parts" : "Fold the parts in"} aria-expanded={!closed} onClick={() => setShut(!closed)}>
            <Icon name={closed ? "fold" : "down"} size="small" />
            <Icon name="folder" size="small" />
          </button>
          <button type="button" className="icon-button" aria-label="Show all parts" aria-pressed={hidden.size === 0} data-hint={hidden.size ? "Show them all" : "Hide them all"} onClick={() => parts.all(hidden.size > 0)}>
            <Icon name={hidden.size === list.length ? "hidden" : "view"} />
          </button>
          {colouring ? <Dot paint={colour} label="Colour of all parts" more="For the parts without a colour of their own" open={painting === WHOLE} onClick={() => setPainting(painting === WHOLE ? null : WHOLE)} /> : null}
          <span className="its-name">
            <b>{title || "The design"}</b>
            <span>{hidden.size ? `${list.length - hidden.size} of ${list.length} parts shown` : `${list.length} parts`}</span>
          </span>
          {hidden.size ? <button type="button" className="text-button" onClick={() => parts.all(true)}>Show all</button> : null}
          {painting === WHOLE ? colouring?.(null, onPicking) : null}
        </li>
        {lines.map((one) => {
          if ("at" in one) return row(one.at, one.guides);
          const { group, ats, folded } = one, shown = ats.filter((at) => !hidden.has(at)).length;
          return (
            <li key={one.key} className="group" {...line(one.key, one.guides)} aria-expanded={!folded} aria-label={group} data-hidden={shown === 0 || undefined}>
              <Guides guides={one.guides} />
              <button type="button" className="fold" aria-label={folded ? `Show the parts of ${group}` : `Fold ${group} in`} aria-expanded={!folded} onClick={() => setFoldedGroups(turnedWord(foldedGroups, group, !folded))}>
                <Icon name={folded ? "fold" : "down"} size="small" />
                <Icon name="folder" size="small" />
              </button>
              <button type="button" className="icon-button" aria-label={`Show ${group}`} aria-pressed={shown > 0} data-hint={shown ? "Hide them all" : "Show them all"} onClick={() => parts.some(ats, shown === 0)}>
                <Icon name={shown ? "view" : "hidden"} />
              </button>
              <span className="its-name">
                <b>{group}</b>
                <span>{shown === ats.length ? (ats.length === 1 ? "1 part" : `${ats.length} parts`) : `${shown} of ${ats.length} shown`}</span>
              </span>
            </li>
          );
        })}
      </ul>
      <Needed lines={needed} />
      {comesApart ? (
        <div className="pull">
          <span aria-hidden="true">Together</span>
          <span className="slide" style={{ "--at": apart } as CSSProperties}>
            <i />
            <input type="range" min={0} max={100} value={Math.round(apart * 100)} aria-label="Pull the parts apart" aria-valuetext={apart === 0 ? "Together" : apart === 1 ? "Apart" : `${Math.round(apart * 100)} percent apart`} onChange={(event) => parts.pull(Number(event.target.value) / 100)} />
          </span>
          <span aria-hidden="true">Apart</span>
        </div>
      ) : null}
      {joints.length ? (
        <div role="group" aria-label="Bend it" className="bend">
          <p><b>Bend it</b></p>
          {joints.map(({ at, bends }) => (
            <label key={at} className="joint">
              <span>{bends.label}</span>
              <b>{Math.round(bent[at]!)}°</b>
              <span className="slide" style={{ "--at": (bent[at]! - bends.from) / (bends.to - bends.from) } as CSSProperties}>
                <i />
                <input type="range" min={bends.from} max={bends.to} step={1} value={bent[at]} aria-label={bends.label} aria-valuetext={`${Math.round(bent[at]!)} degrees`} disabled={rests} onChange={(event) => parts.bend(at, Number(event.target.value))} onPointerDown={() => onRelease(letGo)} onKeyUp={letGo} onBlur={letGo} />
              </span>
            </label>
          ))}
        </div>
      ) : null}
      <Fit rows={fresh ? (about?.together ?? []) : []} />
    </section>
  );
}

const MOST = 3;

/** The lines of the tree, in the order of the parts: a part alone, or a group where its first part stands, with all of its parts. */
export function rowsOf(list: { group?: string | undefined }[]): (number | { group: string; ats: number[] })[] {
  const rows: (number | { group: string; ats: number[] })[] = [];
  const groups = new Map<string, { group: string; ats: number[] }>();
  list.forEach(({ group }, at) => {
    if (!group) return void rows.push(at);
    const known = groups.get(group);
    if (known) return void known.ats.push(at);
    const one = { group, ats: [at] };
    groups.set(group, one);
    rows.push(one);
  });
  return rows;
}

/** The lines of the tree under the design, each with what joins it to the line that holds it. */
function linesOf(rows: ReturnType<typeof rowsOf>, list: { name: string }[], folded: (group: string, ats: number[]) => boolean): Line[] {
  return rows.flatMap((one, at): Line[] => {
    const end = at === rows.length - 1;
    if (typeof one === "number") return [{ key: list[one]!.name, guides: [end ? "end" : "tee"], at: one }];
    const shut = folded(one.group, one.ats);
    const under = shut ? [] : one.ats.map((at, step): Line => ({ key: list[at]!.name, guides: [end ? "none" : "pipe", step === one.ats.length - 1 ? "end" : "tee"], at }));
    return [{ key: `group ${one.group}`, guides: [end ? "end" : "tee"], group: one.group, ats: one.ats, folded: shut }, ...under];
  });
}

const Guides = ({ guides }: { guides: Guide[] }) => (
  <span className="guides" aria-hidden="true">
    {guides.map((one, at) => <i key={at} data-guide={one} />)}
  </span>
);

/**
 * The keys of a tree: up and down from line to line, right opens a folder or goes into it, left folds it or goes up to the one that
 * holds it. Enter or Space folds a folder, and lights up a part. The keys of a button in a line stay its own.
 */
function walk(event: KeyboardEvent<HTMLUListElement>) {
  const here = event.target as HTMLElement;
  if (here.getAttribute("role") !== "treeitem") return;
  const all = [...event.currentTarget.querySelectorAll<HTMLElement>('[role="treeitem"]')];
  const at = all.indexOf(here), level = (one: HTMLElement | undefined) => Number(one?.getAttribute("aria-level") ?? 0), open = here.getAttribute("aria-expanded");
  const fold = () => here.querySelector<HTMLElement>(":scope > .fold")?.click();
  const go = (one: HTMLElement | undefined) => one?.focus();
  if (event.key === "ArrowDown") go(all[at + 1]);
  else if (event.key === "ArrowUp") go(all[at - 1]);
  else if (event.key === "Home") go(all[0]);
  else if (event.key === "End") go(all.at(-1));
  else if (event.key === "ArrowRight" && open === "false") fold();
  else if (event.key === "ArrowRight" && open === "true") go(level(all[at + 1]) > level(here) ? all[at + 1] : undefined);
  else if (event.key === "ArrowLeft" && open === "true") fold();
  else if (event.key === "ArrowLeft") go(all.slice(0, at).findLast((one) => level(one) < level(here)));
  else if ((event.key === "Enter" || event.key === " ") && open) fold();
  else if (event.key === "Enter" || event.key === " ") here.querySelector<HTMLElement>(":scope > .its-name")?.click();
  else return;
  event.preventDefault();
}

const turnedWord = (some: ReadonlySet<string>, word: string, on: boolean) => new Set(on ? [...some, word] : [...some].filter((one) => one !== word));

/** A part's colour, to press for another one. */
function Dot({ paint, label, more, open, onClick }: { paint: Paint; label: string; more: string; open: boolean; onClick: () => void }) {
  return (
    <button type="button" className="icon-button" aria-label={label} data-hint={open ? undefined : "Its colour"} data-more={more} aria-expanded={open} onClick={onClick}>
      <i className="sample" style={{ background: sample(paint) }} />
    </button>
  );
}

/** Each filament that the design is printed in, once, with how many of its parts are. What one puts into the printer. */
export function filamentsOf(list: { name: string; bought?: string | undefined }[], filament: PartsCardProps["filament"], colour: Paint): { name: string; paint: Paint; parts: number }[] {
  const found = new Map<string, { name: string; paint: Paint; parts: number }>();
  for (const { name, bought } of list) {
    const its = bought ? undefined : filament?.(name); // what is bought is not printed
    if (!its) continue;
    const key = its.id || `${its.name} ${its.hexes.join(" ")}`;
    const before = found.get(key);
    found.set(key, before ? { ...before, parts: before.parts + 1 } : { name: nameOf(its), paint: colour.parts?.[name] ?? colour, parts: 1 });
  }
  return [...found.values()];
}

function Needed({ lines }: { lines: ReturnType<typeof filamentsOf> }) {
  if (!lines.length) return null;
  return (
    <div className="needed" role="group" aria-label="Filaments">
      <p><b>{lines.length === 1 ? "Filament" : `${lines.length} filaments`}</b></p>
      {lines.map(({ name, paint, parts }) => (
        <p key={name}>
          <i className="sample" style={{ background: sample(paint) }} />
          <span>{name}</span>
          <span>{parts === 1 ? "1 part" : `${parts} parts`}</span>
        </p>
      ))}
    </div>
  );
}

/** Whether they go together. What is good of many is said in one sentence, and only what isn't is told one by one. */
function Fit({ rows }: { rows: CheckRow[] }) {
  const wrong = rows.filter((row) => row.status === "look");
  const told = rows.length === 1 ? rows : wrong.slice(0, MOST);
  return (
    <div className="fit" aria-live="polite">
      {told.map((row) => (
        <p key={row.id} data-look={row.status === "look" || undefined}>
          <Icon name={row.status === "look" ? "look" : "good"} size="small" />
          <span><b>{row.label}.</b> {row.says}</span>
        </p>
      ))}
      {rows.length > 1 && wrong.length === 0 ? <p><Icon name="good" size="small" /> <span>They all go together well.</span></p> : null}
      {wrong.length > MOST ? <p><i /> <span>And {wrong.length - MOST} more. “Will it print?” tells all of them.</span></p> : null}
    </div>
  );
}
