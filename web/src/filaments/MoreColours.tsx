import { useEffect, useRef, useState, type KeyboardEvent, type RefObject } from "react";
import { createPortal } from "react-dom";
import { api } from "../api/client";
import type { Filament, Filaments, FoundFilaments } from "../api/types";
import { Icon } from "../components/Icon";
import { Pop } from "../components/Pop";
import { useEscape } from "../lib/keyboard";
import { size } from "../lib/sizes";
import { Sign } from "../shell/signs";
import { said } from "../state";
import { pale } from "./lit";
import { sample } from "./look";
import { FINISHES, nameOf, valuesOf } from "./words";
import "./filaments.css";

const MINE = "mine";
/** How wide it is and how high it may become, on this screen, and the air around it. */
const sizes = () => ({ width: Math.round(1.25 * size("--menu")), high: Math.min(Math.round(13.5 * size("--row")), window.innerHeight - 2 * size("--x12")), edge: size("--x12") });

interface Place {
  left: number;
  top: number;
  width: number;
  maxHeight: number;
}

interface MoreColoursProps {
  /** What the design is shown in, when it is a filament. */
  chosen: Filament | null;
  onChoose: (one: Filament) => void;
  /** Nothing can be chosen for a moment. */
  rests?: boolean;
  /** The card stands on the design now, or doesn’t any more. */
  onOpen?: ((open: boolean) => void) | undefined;
}

/** The filament that is chosen, by its name, and the card with all others. */
export function MoreColours({ chosen, onChoose, rests = false, onOpen }: MoreColoursProps) {
  const [place, setPlace] = useState<Place | null>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const shown = place !== null;
  useEffect(() => {
    if (!shown) return;
    onOpen?.(true);
    return () => onOpen?.(false);
  }, [shown, onOpen]);
  const close = () => {
    setPlace(null);
    opener.current?.focus({ preventScroll: true });
  };
  const open = () => {
    const button = opener.current!.getBoundingClientRect();
    const panel = (opener.current!.closest(".card") ?? opener.current!).getBoundingClientRect();
    const { width, high, edge } = sizes();
    setPlace({ left: Math.max(edge, Math.min(panel.right + edge, window.innerWidth - width - edge)), top: Math.max(edge, Math.min(button.top - high / 3, window.innerHeight - high - edge)), width, maxHeight: high });
  };
  return (
    <div className="more-colours">
      {chosen ? <p className="its-filament"><i className="sample" style={{ background: sample(chosen) }} /> {`${chosen.name}, ${chosen.maker} ${chosen.line}`}</p> : null}
      <button ref={opener} type="button" className="link" disabled={rests} aria-haspopup="dialog" aria-expanded={shown} onClick={() => (place ? close() : open())}>More colours</button>
      {place ? createPortal(<Card place={place} opener={opener} chosen={chosen} onChoose={onChoose} onClose={close} onGone={() => setPlace(null)} />, document.body) : null}
    </div>
  );
}

interface CardProps extends Omit<MoreColoursProps, "onOpen" | "rests"> {
  place: Place;
  opener: RefObject<HTMLElement | null>;
  /** Closed by hand: the focus goes back. */
  onClose: () => void;
  /** Somebody went on elsewhere. */
  onGone: () => void;
}

function Card({ place, opener, chosen, onChoose, onClose, onGone }: CardProps) {
  const card = useRef<HTMLDivElement>(null);
  const [all, setAll] = useState<Filaments | null>(null);
  const [maker, setMaker] = useState("");
  const [line, setLine] = useState("");
  const [words, setWords] = useState("");
  const [found, setFound] = useState<FoundFilaments | null>(null);
  const [trouble, setTrouble] = useState("");
  const wanted = words.trim();
  useEscape(onClose);

  useEffect(() => {
    let here = true;
    void api.filaments().then((all) => {
      if (!here) return;
      const its = all.makers.find((one) => one.name === chosen?.maker && one.lines.some(({ line }) => line === chosen.line)) ?? null;
      const first = its ?? all.makers[0];
      setAll(all);
      setMaker(!its && all.mine.length ? MINE : (first?.name ?? ""));
      setLine(its ? chosen!.line : (first?.lines[0]?.line ?? ""));
    }, (error) => here && setTrouble(said(error)));
    return () => {
      here = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps -- where it begins is asked once, when it opens

  useEffect(() => {
    if (!all || (!wanted && (!maker || maker === MINE))) return;
    let here = true;
    const timer = window.setTimeout(() => {
      void api.findFilaments(wanted ? { words: wanted } : { maker, line }).then((found) => here && setFound(found), (error) => here && setTrouble(said(error)));
    }, wanted ? 120 : 0);
    return () => {
      here = false;
      window.clearTimeout(timer);
    };
  }, [all, wanted, maker, line]);

  useEffect(() => {
    card.current?.querySelector<HTMLElement>("input")?.focus({ preventScroll: true });
    const away = (event: Event) => {
      const at = event.target as Element;
      // Whoever turns the design to see the colour from behind has not finished choosing.
      if (!card.current?.contains(at) && !opener.current?.contains(at) && !at.closest?.(".canvas")) onGone();
    };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("focusin", away, true);
    window.addEventListener("resize", onGone);
    return () => {
      document.removeEventListener("pointerdown", away, true);
      document.removeEventListener("focusin", away, true);
      window.removeEventListener("resize", onGone);
    };
  }, [opener]); // eslint-disable-line react-hooks/exhaustive-deps -- both only set a state

  const mine = all?.mine ?? [];
  const lines = all?.makers.find((one) => one.name === maker)?.lines ?? [];
  const [usual, others] = [all?.makers.slice(0, 2) ?? [], all?.makers.slice(2) ?? []];
  const go = (name: string) => {
    setMaker(name);
    setLine(all?.makers.find((one) => one.name === name)?.lines[0]?.line ?? "");
    setWords("");
  };
  const groups = !wanted && maker === MINE ? [{ maker: "", line: "My filaments", colours: mine }] : (found?.groups ?? []);
  const starred = chosen !== null && mine.some((one) => one.id === chosen.id);
  const star = () => void api.myFilament(chosen!.id, !starred).then(({ mine }) => setAll((all) => all && { ...all, mine }), (error) => setTrouble(said(error)));

  /** Tab goes around inside the card, because it stands at the end of the page. */
  const around = (event: KeyboardEvent) => {
    if (event.key !== "Tab") return;
    const stops = [...card.current!.querySelectorAll<HTMLElement>("input, select, button, a[href]")].filter((one) => one.tabIndex >= 0 && !one.matches(":disabled"));
    const end = event.shiftKey ? stops[0] : stops.at(-1);
    if (document.activeElement !== end) return;
    event.preventDefault();
    (event.shiftKey ? stops.at(-1) : stops[0])?.focus();
  };

  return (
    <div ref={card} className="card filaments" role="dialog" aria-label="More colours" style={{ ...place }} onKeyDown={around}>
      <div className="filament-search">
        <input type="search" value={words} placeholder="Search, such as matte green" aria-label="Search a filament" spellCheck={false} autoComplete="off" onChange={(event) => setWords(event.target.value)} />
        <button type="button" className="icon-button" aria-label="Close" data-hint="Close" onClick={onClose}><Icon name="close" /></button>
      </div>
      {wanted ? null : (
        <>
          <div className="filament-makers">
            <div className="choice" role="group" aria-label="Maker">
              {mine.length ? <button type="button" aria-label="My filaments" data-hint="My filaments" aria-pressed={maker === MINE} onClick={() => go(MINE)}>Mine</button> : null}
              {usual.map(({ name }) => <button key={name} type="button" aria-pressed={maker === name} onClick={() => go(name)}>{name}</button>)}
            </div>
            <Pop className="drop" listClass="filament-list" label="Other makers" button={<><span>{others.some(({ name }) => name === maker) ? maker : "Others"}</span><Icon name="down" size="small" /></>}>
              {(close) => others.map(({ name }) => <button key={name} type="button" aria-current={name === maker} onClick={() => { close(); go(name); }}>{name}</button>)}
            </Pop>
          </div>
          {maker === MINE ? null : (
            <div className="filament-material">
              <Pop className="drop" listClass="filament-list" label="Material" button={<><span>{line}</span><Icon name="down" size="small" /></>}>
                {(close) => lines.map(({ line: one, colours }) => <button key={one} type="button" aria-current={one === line} onClick={() => { close(); setLine(one); }}>{one}<span>{colours === 1 ? "one colour" : `${colours} colours`}</span></button>)}
              </Pop>
            </div>
          )}
        </>
      )}
      <Samples key={wanted || `${maker}/${line}`} groups={groups} named={wanted !== ""} chosen={chosen} onChoose={onChoose}>
        {trouble ? <p className="hint red">{trouble}</p> : null}
        {wanted && found && !found.exact ? <p className="hint">{found.groups.length ? "None has all of these words. These come nearest." : "No filament has these words. Try the colour alone."}</p> : null}
      </Samples>
      {wanted && found?.more ? <p className="hint">{found.more} more. Another word, such as the maker, finds them.</p> : null}
      <div className="filament-foot">
        {chosen ? (
          <p className="its-filament">
            <i className="sample" style={{ background: sample(chosen) }} />
            <span><b>{chosen.name}</b><small>{[chosen.maker, chosen.line].join(" · ")}</small><small>{valuesOf(chosen)}</small></span>
            <button type="button" className="icon-button" aria-pressed={starred} aria-label={starred ? "Take it out of My filaments" : "Put it into My filaments"} data-hint={starred ? "Take it out of My filaments" : "Put it into My filaments"} onClick={star}><Star full={starred} /></button>
          </p>
        ) : <p className="hint">Press a colour to see your design in it.</p>}
        <p className="hint">
          Colours on a screen and in plastic are never quite the same.
          {all?.sources.length ? <> From {all.sources.map(({ name, by, link }, at) => <span key={name}>{at ? ", compared with " : ""}<a href={link} target="_blank" rel="noopener noreferrer" data-hint={`By ${by}`}>{name}</a></span>)}.</> : null}
        </p>
      </div>
    </div>
  );
}

interface SamplesProps {
  groups: FoundFilaments["groups"];
  /** Say the maker as well. */
  named: boolean;
  chosen: Filament | null;
  onChoose: (one: Filament) => void;
  children?: React.ReactNode;
}

/** The colours in rows. One of them can be reached with Tab, and from there all others with the arrows. */
function Samples({ groups, named, chosen, onChoose, children }: SamplesProps) {
  const rows = useRef<HTMLDivElement>(null);
  const [pointed, setPointed] = useState<string | null>(null);
  const [reached, setReached] = useState<string | null>(null);
  const all = groups.flatMap(({ colours }) => colours);
  const stop = [reached, chosen?.id].find((id) => all.some((one) => one.id === id)) ?? all[0]?.id;

  const walk = (event: KeyboardEvent) => {
    const each = [...rows.current!.querySelectorAll<HTMLElement>("[role='radio']")];
    const at = each.indexOf(document.activeElement as HTMLElement);
    if (at < 0) return;
    const next = event.key === "ArrowRight" ? each[at + 1] : event.key === "ArrowLeft" ? each[at - 1] : event.key === "Home" ? each[0] : event.key === "End" ? each.at(-1) : event.key === "ArrowDown" ? nextRow(each, at, 1) : event.key === "ArrowUp" ? nextRow(each, at, -1) : null;
    if (next === null) return;
    event.preventDefault();
    next?.focus();
  };

  return (
    <div ref={rows} className="filament-rows" onKeyDown={walk}>
      {children}
      {groups.map(({ maker, line, colours }) => (
        <div key={`${maker}/${line}`}>
          <p>
            <b>{named && maker ? `${maker} · ${line}` : line}</b>
            <span aria-hidden="true">{colours.find((one) => one.id === pointed)?.name}</span>
          </p>
          <div role="radiogroup" aria-label={[maker, line].filter(Boolean).join(", ")}>
            {colours.map((one) => {
              const says = [maker ? one.name : nameOf(one), FINISHES[one.finish]].filter(Boolean).join(", ");
              return (
                <button key={one.id} type="button" role="radio" aria-checked={one.id === chosen?.id} aria-label={says} data-hint={says} tabIndex={one.id === stop ? 0 : -1} onClick={() => onChoose(one)} onFocus={() => { setReached(one.id); setPointed(one.id); }} onPointerEnter={() => setPointed(one.id)}>
                  <i className="sample" style={{ background: sample(one) }} data-pale={pale(one.hexes[0]!) || undefined}>{one.id === chosen?.id ? <Sign name="tick" /> : null}</i>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

/** The one above or below: in the nearest other row, the one that stands closest. */
function nextRow(each: HTMLElement[], at: number, way: 1 | -1): HTMLElement | undefined {
  const here = each[at]!.getBoundingClientRect();
  const beyond = each.slice(way > 0 ? at + 1 : 0, way > 0 ? undefined : at).map((one) => ({ one, box: one.getBoundingClientRect() })).filter(({ box }) => (box.top - here.top) * way > 1);
  const row = beyond.reduce((near, { box }) => Math.min(near, Math.abs(box.top - here.top)), Infinity);
  return beyond.filter(({ box }) => Math.abs(box.top - here.top) <= row + 1).sort((a, b) => Math.abs(a.box.left - here.left) - Math.abs(b.box.left - here.left))[0]?.one;
}

const Star = ({ full }: { full: boolean }) => (
  <svg className="icon" data-full={full || undefined} viewBox="0 0 24 24" aria-hidden="true">
    <path d="m12 4.200 2.400 4.900 5.400.800-3.900 3.800.900 5.300L12 16.500 7.200 19l.900-5.300-3.900-3.800 5.400-.800Z" />
  </svg>
);
