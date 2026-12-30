import { useLayoutEffect, useRef, useState } from "react";
import { IconButton } from "../components/Icon";
import { Slider } from "../components/Slider";

export type Command = [end: number, line: number, text: string];

export type Ending = { count: number; moves: Command[] };

// Arcs can span many preview segments. Find the source move containing the tip.
function commandAt(commands: Command[], segment: number) {
  if (!segment || !commands.length) return -1;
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
}

export function PathSlider({ progress, move }: PathProps) {
  const percent = Math.round(progress);
  return <label className="slice-progress">
    <span><b>Path through this layer</b><output aria-hidden="true">{percent}%</output></span>
    <Slider min={0} max={100} value={percent} aria-label="Path through this layer"
      aria-valuetext={percent + "%"}
      onKeyDown={(event) => { if (event.key === "ArrowUp" || event.key === "ArrowDown") event.stopPropagation(); }}
      onChange={(event) => move(event.target.valueAsNumber)} />
  </label>;
}

interface Props extends Pick<PathProps, "move"> {
  pending?: boolean;
  ending?: Ending | undefined;
  layer: number;
  commands: Command[] | undefined;
  segment: number;
  error: string | undefined;
  close: () => void;
}

export function GcodePanel({ layer, commands: full, segment, error, move, pending = false, ending, close }: Props) {
  const commands = ending?.moves ?? full;
  const index = ending ? ending.moves.length - 1 : pending ? -1 : commandAt(commands ?? [], segment);
  const count = commands?.length ?? 0;
  // Layer changes show the complete layer. Keep the thumb at the end while
  // fetching its commands instead of bouncing through zero on every seek.
  const total = ending?.count ?? count;
  const position = pending ? total : index + 1;
  // Change the visible range only at its edges, keeping the existing rows in place.
  const [windowStart, setWindowStart] = useState(0);
  const start = Math.min(windowStart, Math.max(0, count - 49));
  if (index >= 0 && (index < start || index >= start + 49)) setWindowStart(Math.max(0, index - 24));
  const previousStart = useRef(start);
  const active = useRef<HTMLLIElement>(null);
  useLayoutEffect(() => {
    const row = active.current;
    const list = row?.parentElement;
    if (!row || !list) return;
    const top = list.scrollTop + (previousStart.current - start) * row.offsetHeight;
    previousStart.current = start;
    const bottom = row.offsetTop + row.offsetHeight;
    list.scrollTop = index === count - 1 ? list.scrollHeight
      : Math.max(bottom - list.clientHeight, Math.min(top, row.offsetTop));
  }, [commands, count, index, start]);

  const step = (to: number) => {
    if (to === -1) move(0);
    else if (commands?.[to]) move(commands[to][0] * 100 / commands[count - 1]![0]);
  };
  return <section className="card gcode-panel" aria-label="G-code">
    <header>
      <b>G-code</b><span>Layer {layer}</span>
      <IconButton icon="unfold" label="Previous command" disabled={pending || index <= 0} onClick={() => step(index - 1)} />
      <IconButton icon="fold" label="Next command" disabled={pending || index + 1 >= count} onClick={() => step(index + 1)} />
      <IconButton icon="close" label="Close G-code" onClick={close} />
    </header>
    {commands?.length ? <ol className="slice-commands" aria-busy={pending} aria-label="G-code moves">
      {commands.slice(start, start + 49).map(([, line, text], i) => {
        const current = start + i === index;
        // Reuse the same visible rows as layers change and the rest of the file loads.
        return <li key={start + i - count} ref={current ? active : null} aria-current={current ? "step" : undefined}>
          <span>{line}</span><code>{text}</code>
        </li>;
      })}
    </ol> : <p className="hint">{error || (commands ? "No moves on this layer." : "Reading G-code…")}</p>}
    <label className="slice-progress">
      <span><b>Move in layer {layer}</b><output aria-hidden="true">{pending && !ending ? "…" : `${position} / ${total}`}</output></span>
      <Slider min={0} max={total} value={position} aria-label={`Move in layer ${layer}`}
        disabled={pending || !count} aria-valuetext={pending && !ending ? "Loading moves" : `Move ${position} of ${total}`}
        onKeyDown={(event) => { if (event.key === "ArrowUp" || event.key === "ArrowDown") event.stopPropagation(); }}
        onChange={(event) => step(event.target.valueAsNumber - 1)} />
    </label>
  </section>;
}
