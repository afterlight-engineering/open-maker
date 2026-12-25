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
  onChoose: (value: number) => void;
}

/** So many that buttons side by side would be a wall of them. */
const FEW = 3;

/**
 * A size that is one of a few things, like Small or Medium: a button for each, side by side, and the chosen one stands out.
 * More of them, some under headings, or ones with pictures all stand in view at once as tiles, each heading above its own, so one sees
 * every choice without opening anything.
 */
export function Choices({ label, choices, groups, value, disabled = false, pictureOf, onChoose }: ChoicesProps) {
  const named = useId();
  if (choices.length > FEW || groups || pictureOf) return <Tiles named={named} label={label} choices={choices} groups={groups} value={value} disabled={disabled} pictureOf={pictureOf} onChoose={onChoose} />;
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

/** The rows: first the choices under no heading, then each heading with its own. */
export function linesOf(choices: string[], groups: Record<string, number[]> | undefined): { heading: string | null; ats: number[] }[] {
  const headed = new Set(Object.values(groups ?? {}).flat());
  const alone = choices.map((_, at) => at).filter((at) => !headed.has(at));
  return [...(alone.length ? [{ heading: null, ats: alone }] : []), ...Object.entries(groups ?? {}).map(([heading, ats]) => ({ heading, ats }))];
}

/** One stop for the Tab key: the arrows go from one choice to the next, and Enter or Space chooses, as buttons do. */
function Tiles({ named, label, choices, groups, value, disabled, pictureOf, onChoose }: Required<Omit<ChoicesProps, "groups" | "pictureOf">> & Pick<ChoicesProps, "groups" | "pictureOf"> & { named: string }) {
  const all = useRef<HTMLDivElement>(null);
  const [here, setHere] = useState<number | null>(null); // where the keys are, while they are in it: the one stop for Tab
  const lines = linesOf(choices, groups);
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
