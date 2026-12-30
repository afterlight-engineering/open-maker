import { useLayoutEffect, useRef, useState } from "react";
import { IconButton } from "../components/Icon";
import { Slider } from "../components/Slider";

export type Command = [end: number, line: number, text: string];

// Arcs can span many preview segments. Find the source move containing the tip.
function commandAt(commands: Command[], segment: number) {
  if (!segment) return -1;
  let low = 0, high = commands.length - 1;
  while (low < high) {
    const mid = (low + high) >>> 1;
    if (commands[mid]![0] < segment) low = mid + 1;
    else high = mid;
  }
  return low;
}

interface PathProps {
  progress: number;
  move: (percent: number) => void;
  pending?: boolean;
}

export function PathSlider({ progress, move, pending }: PathProps) {
  const percent = Math.round(progress);
  return <label className="slice-progress">
    <span><b>Path through this layer</b><output aria-hidden="true">{percent}%</output></span>
    <Slider min={0} max={100} value={percent} aria-label="Path through this layer"
      aria-valuetext={percent + "%"}
      disabled={pending}
      onKeyDown={(event) => { if (event.key === "ArrowUp" || event.key === "ArrowDown") event.stopPropagation(); }}
      onChange={(event) => move(event.target.valueAsNumber)} />
  </label>;
}

interface Props extends PathProps {
  layer: number;
  commands: Command[] | undefined;
  segment: number;
  error: string | undefined;
  close: () => void;
}

export function GcodePanel({ layer, commands, segment, error, progress, move, pending = false, close }: Props) {
  const index = pending ? -1 : commandAt(commands ?? [], segment);
  const active = useRef<HTMLLIElement>(null);
  useLayoutEffect(() => {
    const row = active.current;
    const list = row?.parentElement;
    if (!row || !list) return;
    // Let the highlight walk along the page until it would leave the viewport.
    if (row.offsetTop < list.scrollTop || row.offsetTop + row.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTop = row.offsetTop - (list.clientHeight - row.offsetHeight) / 2;
    }
  }, [commands, index]);

  // Keep the DOM bounded even when one layer has thousands of moves.
  const count = commands?.length ?? 0;
  const [windowStart, setWindowStart] = useState(0);
  const start = Math.min(windowStart, Math.max(0, count - 49));
  if (index >= 0 && (index < start || index >= start + 49)) {
    setWindowStart(Math.max(0, index - 24));
  }
  const step = (to: number) => {
    if (commands?.[to]) move(commands[to][0] * 100 / commands[count - 1]![0]);
  };
  return <section className="card gcode-panel" aria-label="G-code">
    <header>
      <b>G-code</b><span>Layer {layer}</span>
      <IconButton icon="unfold" label="Previous command" disabled={index <= 0} onClick={() => step(index - 1)} />
      <IconButton icon="fold" label="Next command" disabled={pending || index + 1 >= count} onClick={() => step(index + 1)} />
      <IconButton icon="close" label="Close G-code" onClick={close} />
    </header>
    {commands?.length ? <ol className="slice-commands" aria-busy={pending} aria-label="G-code moves">
      {commands.slice(start, start + 49).map(([, line, text], i) => {
        const current = start + i === index;
        return <li key={line} ref={current ? active : null} aria-current={current ? "step" : undefined}>
          <span>{line}</span><code>{text}</code>
        </li>;
      })}
    </ol> : <p className="hint">{error || (commands ? "No moves on this layer." : "Reading G-code…")}</p>}
    <PathSlider progress={progress} move={move} pending={pending} />
  </section>;
}
