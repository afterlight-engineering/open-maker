import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import { Icon } from "./Icon";

interface ChoicesProps {
  label: string;
  choices: string[];
  /** Headings in the list, each with the numbers of its choices. */
  groups?: Record<string, number[]> | undefined;
  /** The number of the one that is chosen. */
  value: number;
  disabled?: boolean;
  onChoose: (value: number) => void;
}

/** So many that buttons side by side would be a wall of them. */
const FEW = 3;

/**
 * A size that is one of a few things, like Small or Medium: a button for each, side by side, and the chosen one stands out.
 * More of them, or some under headings, stand in a list that opens from one line, one choice on each line.
 */
export function Choices({ label, choices, groups, value, disabled = false, onChoose }: ChoicesProps) {
  const named = useId();
  if (choices.length > FEW || groups) return <List named={named} label={label} choices={choices} groups={groups} value={value} disabled={disabled} onChoose={onChoose} />;
  return (
    <div className="size-choice">
      <span className="name" id={named}>{label}</span>
      <div className="choice" role="group" aria-labelledby={named}>
        {choices.map((one, at) => (
          <button key={one} type="button" aria-pressed={at === value} disabled={disabled} onClick={() => at !== value && onChoose(at)}>
            {one}
          </button>
        ))}
      </div>
    </div>
  );
}

/** The lines of the list: first the choices under no heading, then each heading with its own. */
export function linesOf(choices: string[], groups: Record<string, number[]> | undefined): { heading: string | null; ats: number[] }[] {
  const headed = new Set(Object.values(groups ?? {}).flat());
  const alone = choices.map((_, at) => at).filter((at) => !headed.has(at));
  return [...(alone.length ? [{ heading: null, ats: alone }] : []), ...Object.entries(groups ?? {}).map(([heading, ats]) => ({ heading, ats }))];
}

/** Between the list and its line, and the list and the edge of what holds it. */
const GAP = 4;

/** What cuts off what stands in it: the nearest that scrolls, like the body of Adjust, or else the window. */
function clipOf(at: HTMLElement): { top: number; bottom: number } {
  for (let up = at.parentElement; up; up = up.parentElement) {
    if (/(auto|scroll|hidden)/.test(getComputedStyle(up).overflowY)) return up.getBoundingClientRect();
  }
  return { top: 0, bottom: window.innerHeight };
}

/** Under its line, unless there isn't room for it there and there is more above, as with the lists behind three dots (shell/More.tsx). `room`: how high it may be. */
export function placeOf(line: { top: number; bottom: number }, clip: { top: number; bottom: number }, height: number): { up: boolean; room: number } {
  const [below, above] = [clip.bottom - line.bottom - 2 * GAP, line.top - clip.top - 2 * GAP];
  const up = height > below && above > below;
  return { up, room: Math.max(0, up ? above : below) };
}

function List({ named, label, choices, groups, value, disabled, onChoose }: Required<Omit<ChoicesProps, "groups">> & { named: string; groups: ChoicesProps["groups"] }) {
  const [open, setOpen] = useState(false);
  const [place, setPlace] = useState<{ up: boolean; room: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const lines = linesOf(choices, groups);
  const order = lines.flatMap((line) => line.ats);
  useLayoutEffect(() => {
    const [line, shown] = [button.current, list.current];
    setPlace(open && line && shown ? placeOf(line.getBoundingClientRect(), clipOf(line), shown.scrollHeight) : null);
  }, [open]);
  useEffect(() => {
    if (open) list.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus();
  }, [open]);
  const close = () => {
    setOpen(false);
    button.current?.focus();
  };
  const choose = (at: number) => {
    close();
    if (at !== value) onChoose(at);
  };
  const keys = (event: KeyboardEvent<HTMLDivElement>) => {
    const here = Number((document.activeElement as HTMLElement | null)?.dataset.at ?? value);
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (event.key === "Escape") close();
    else if (step) {
      const next = order[(order.indexOf(here) + step + order.length) % order.length]!;
      list.current?.querySelector<HTMLElement>(`[data-at="${next}"]`)?.focus();
    } else if (event.key === "Home" || event.key === "End") list.current?.querySelector<HTMLElement>(`[data-at="${event.key === "Home" ? order[0] : order.at(-1)}"]`)?.focus();
    else return;
    event.preventDefault();
  };
  return (
    <div className="size-choice choice-list" onBlur={(event) => open && !event.currentTarget.contains(event.relatedTarget) && setOpen(false)}>
      <span className="name" id={named}>{label}</span>
      <button ref={button} type="button" className="chosen" aria-haspopup="listbox" aria-expanded={open} aria-labelledby={`${named} ${named}-now`} disabled={disabled} onClick={() => setOpen(!open)}>
        <span id={`${named}-now`}>{choices[value]}</span>
        <Icon name={open ? "up" : "down"} size="small" />
      </button>
      {open ? (
        <div ref={list} role="listbox" aria-labelledby={named} className="choices" data-up={place?.up || undefined} style={place ? ({ "--room": `${place.room}px` } as CSSProperties) : undefined} onKeyDown={keys}>
          {lines.map(({ heading, ats }) => (
            <div key={heading ?? ""} role="group" aria-label={heading ?? undefined}>
              {heading ? <p className="heading" aria-hidden="true">{heading}</p> : null}
              {ats.map((at) => (
                <div key={at} role="option" tabIndex={-1} data-at={at} aria-selected={at === value} onClick={() => choose(at)} onKeyDown={(event) => (event.key === "Enter" || event.key === " ") && (event.preventDefault(), choose(at))}>
                  {choices[at]}
                </div>
              ))}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
