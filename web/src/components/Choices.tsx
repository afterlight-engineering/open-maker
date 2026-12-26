import { useId, useRef, useState, type KeyboardEvent } from "react";

interface ChoicesProps {
  label: string;
  choices: string[];
  /** Headings, each with the numbers of its choices. */
  groups?: Record<string, number[]> | undefined;
  /** The number of the one that is chosen. */
  value: number;
  disabled?: boolean;
  /** Where a small picture of what each choice brings is, for a choice that picks parts. */
  pictureOf?: ((at: number) => string) | undefined;
  /** Whether a choice is offered with the other sizes as they are now. One that isn't is not shown. */
  offered?: ((at: number) => boolean) | undefined;
  onChoose: (value: number) => void;
}

/** So many that buttons side by side would be a wall of them. */
const FEW = 3;

const always = () => true;

/**
 * A size that is one of a few things, like Small or Medium: a button for each, side by side, and the chosen one stands out.
 * More of them, or some under headings, all stand in view at once as tiles, each heading above its own, so one sees every choice
 * without opening anything. Ones with pictures stand three in a row, in their order, and the pictures say what the headings would.
 */
export function Choices({ label, choices, groups, value, disabled = false, pictureOf, offered = always, onChoose }: ChoicesProps) {
  const named = useId();
  if (choices.length > FEW || groups || pictureOf) return <Tiles named={named} label={label} choices={choices} groups={pictureOf ? undefined : groups} value={value} disabled={disabled} pictureOf={pictureOf} offered={offered} onChoose={onChoose} />;
  return (
    <div className="size-choice">
      <span className="name" id={named}>{label}</span>
      <div className="choice" role="group" aria-labelledby={named}>
        {choices.map((one, at) => (offered(at) ? (
          <button key={one} type="button" aria-pressed={at === value} disabled={disabled} onClick={() => at !== value && onChoose(at)}>
            {one}
          </button>
        ) : null))}
      </div>
    </div>
  );
}

/** The rows: first the choices under no heading, then each heading with its own. Those not offered aren't in them. */
export function linesOf(choices: string[], groups: Record<string, number[]> | undefined, offered: (at: number) => boolean = always): { heading: string | null; ats: number[] }[] {
  const headed = new Set(Object.values(groups ?? {}).flat());
  const alone = choices.map((_, at) => at).filter((at) => !headed.has(at) && offered(at));
  const under = Object.entries(groups ?? {}).map(([heading, ats]) => ({ heading, ats: ats.filter(offered) })).filter(({ ats }) => ats.length);
  return [...(alone.length ? [{ heading: null, ats: alone }] : []), ...under];
}

/**
 * Whether choice `at` of `size` is offered with these sizes, and where one that isn't moves to: the nearest one before it that is, as
 * `offered` in program.py does it.
 */
export function offeredAt(size: { only?: Record<string, Record<string, number[]>> | undefined }, sizes: Record<string, unknown>) {
  const offered = (at: number) => Object.entries(size.only?.[String(at)] ?? {}).every(([other, ones]) => ones.includes(Number(sizes[other])));
  const moved = (at: number) => {
    let here = at;
    while (here > 0 && !offered(here)) here -= 1;
    return here;
  };
  return { offered, moved };
}

/** One stop for the Tab key: the arrows go from one choice to the next, and Enter or Space chooses, as buttons do. */
function Tiles({ named, label, choices, groups, value, disabled, pictureOf, offered, onChoose }: Required<Omit<ChoicesProps, "groups" | "pictureOf">> & Pick<ChoicesProps, "groups" | "pictureOf"> & { named: string }) {
  const all = useRef<HTMLDivElement>(null);
  const [here, setHere] = useState<number | null>(null); // where the keys are, while they are in it: the one stop for Tab
  const lines = linesOf(choices, groups, offered);
  const order = lines.flatMap((line) => line.ats);
  const keys = (event: KeyboardEvent<HTMLDivElement>) => {
    const focused = Number((document.activeElement as HTMLElement | null)?.dataset.at ?? value);
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
    const next = step ? order[(order.indexOf(focused) + step + order.length) % order.length] : event.key === "Home" ? order[0] : event.key === "End" ? order.at(-1) : undefined;
    if (next === undefined) return;
    event.preventDefault();
    all.current?.querySelector<HTMLElement>(`[data-at="${next}"]`)?.focus();
  };
  return (
    <div className="size-choice choice-tiles">
      <span className="name" id={named}>{label}</span>
      <div ref={all} role="radiogroup" aria-labelledby={named} onKeyDown={keys} onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setHere(null)}>
        {lines.map(({ heading, ats }) => (
          <div key={heading ?? ""} role="group" aria-label={heading ?? undefined}>
            {heading ? <p className="heading" aria-hidden="true">{heading}</p> : null}
            <div className={pictureOf ? "tiles pictured" : "tiles"}>
              {ats.map((at) => (
                <button key={at} type="button" role="radio" data-at={at} aria-checked={at === value} tabIndex={at === (here ?? value) ? 0 : -1} disabled={disabled} onFocus={() => setHere(at)} onClick={() => at !== value && onChoose(at)}>
                  {pictureOf ? <Picture key={pictureOf(at)} src={pictureOf(at)} /> : null}
                  <span>{choices[at]}</span>
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** What the choice brings, seen from the side it is on. One that brings nothing, such as None, has an empty tile. */
function Picture({ src }: { src: string }) {
  const [none, setNone] = useState(false);
  return <span className="picture" aria-hidden="true">{none ? null : <img src={src} alt="" draggable={false} onError={() => setNone(true)} />}</span>;
}
