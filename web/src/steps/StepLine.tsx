import type { CSSProperties, KeyboardEvent } from "react";
import { Drawn } from "../components/Icon";
import { useWalk } from "./useSteps";
import type { Walk } from "./walk";
import "./steps.css";

/** With the pen of `components/Icon.tsx`. */
const SIGNS = {
  back: "M15.500 6.500 8.500 12l7 5.500M5.500 6.500v11",
  onward: "m8.500 6.500 7 5.500-7 5.500M18.500 6.500v11",
  play: "M8 5.500v13L18.500 12Z",
  pause: "M8.500 6v12M15.500 6v12",
  together: "M7 4h10v4.500h-3v3h-4v-3H7ZM4.500 13H10v3h4v-3h5.500v7h-15Z",
} as const;

const Press = ({ sign, label, ...rest }: { sign: keyof typeof SIGNS; label: string } & React.ButtonHTMLAttributes<HTMLButtonElement>) => (
  <button type="button" className="icon-button" aria-label={label} data-hint={label} {...rest}><Drawn d={SIGNS[sign]} /></button>
);

/** In the bar under the design. */
export const StepsButton = ({ onOpen }: { onOpen: () => void }) => (
  <button type="button" className="text-button with-sign" data-hint="Step by step" data-more="And a list of what you need for it" onClick={onOpen}><Drawn d={SIGNS.together} /> Put it together</button>
);

/** The line of time under the design. It stands where the tools were. */
export function StepLine({ walk, onDone, bought = [] }: { walk: Walk | null; onDone: () => void; bought?: boolean[] }) {
  const at = useWalk(walk, (one) => one.at, 1);
  const goes = useWalk(walk, (one) => one.at < one.until, false);
  const steps = walk?.steps ?? [];
  const now = Math.ceil(at);
  const press = (event: KeyboardEvent) => {
    const by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key] as 1 | -1 | undefined;
    if (!by) return;
    event.preventDefault(); // the browser would go on by a hundredth
    walk?.onward(by);
  };
  return (
    <div className="card bar step-line" role="group" aria-label="The steps, one after the other">
      <Press sign="back" label="One step back" disabled={now <= 1} onClick={() => walk?.onward(-1)} />
      <Press sign={goes ? "pause" : "play"} label={goes ? "Pause" : "Play"} disabled={steps.length < 2} onClick={() => (goes ? walk?.pause() : walk?.play())} />
      <Press sign="onward" label="One step on" disabled={now >= steps.length} onClick={() => walk?.onward(1)} />
      <span className="slide" style={{ "--at": steps.length > 1 ? (at - 1) / (steps.length - 1) : 0 } as CSSProperties}>
        {steps.map((_, step) => <em key={step} style={{ "--step": step / Math.max(1, steps.length - 1) } as CSSProperties} data-done={step + 1 < at || undefined} data-bought={bought[step] || undefined} />)}
        <i />
        <input type="range" min={1} max={Math.max(1, steps.length)} step={0.01} value={at} disabled={steps.length < 2} aria-label="Where you are" aria-valuetext={`Step ${now} of ${steps.length}`} onChange={(event) => walk?.pull(Number(event.target.value))} onKeyDown={press} />
      </span>
      <span className="step-count" aria-hidden="true">{steps.length ? `${now} of ${steps.length}` : ""}</span>
      <button type="button" className="done" onClick={onDone}>Done</button>
    </div>
  );
}
