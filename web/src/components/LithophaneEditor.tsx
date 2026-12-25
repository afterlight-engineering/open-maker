import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from "react";
import { frameOf, lithophanes, photoOf, type Framing, type Lithophane, type Whose } from "../lithophanes/api";
import { said } from "../state";
import { Panel } from "./Panel";

interface EditorProps {
  one: Lithophane;
  whose: Whose;
  /** It was just added, and no version has it yet: then it is kept as it is framed. Otherwise as another one beside it. */
  fresh: boolean;
  /** The size it is made at now, which it keeps (`Lithophane.size`). */
  size?: number | undefined;
  onKept: (kept: Lithophane, all: Lithophane[]) => void;
  /** Another photo instead of this one, which was just added: it goes, and the photos open again. */
  onAnother?: (() => void) | undefined;
  onClose: () => void;
}

const WAIT = 120; // milliseconds after a change, before it is looked at lit
/** How far along its groove a slider stands, for the page's sliders (open-maker.css). */
const along = (value: number, low: number, high: number) => ({ "--at": `${((value - low) / (high - low)) * 100}%` }) as CSSProperties;

/** Make a lithophane: move and zoom the frame of the panel over the photo, fill its sides, make its background grey, and set
 * its levels, seeing it lit. Generate makes it, and only then is anything kept, on the server. It stands on the page, over it. */
export function LithophaneEditor({ one, whose, fresh, size, onKept, onAnother, onClose }: EditorProps) {
  const [framing, setFraming] = useState<Framing>(one.framing);
  const [lit, setLit] = useState<string | null>(null);
  const [aspect, setAspect] = useState<number | null>(null);
  const [pixels, setPixels] = useState<[number, number] | null>(null);
  const [note, setNote] = useState("");
  const [keeping, setKeeping] = useState(false);
  const room = useRef<HTMLDivElement>(null);
  const { design, number, photo, sizes } = whose;
  const held = JSON.stringify(sizes ?? {});

  useEffect(() => {
    let here = true;
    const soon = window.setTimeout(() => {
      lithophanes.look(held === "{}" ? { design, number, photo } : { design, number, photo, sizes: JSON.parse(held) as Whose["sizes"] }, one.id, framing).then(
        (looked) => {
          if (!here) return;
          setLit(looked.lit);
          setAspect(looked.aspect);
          setNote("");
        },
        (error: unknown) => here && setNote(said(error)),
      );
    }, WAIT);
    return () => {
      here = false;
      window.clearTimeout(soon);
    };
  }, [design, number, photo, held, one.id, framing]);

  const change = (more: Partial<Framing>) => setFraming((before) => ({ ...before, ...more }));
  // The photo and the frame, in one room as large as both: with the sides filled the frame stands out beside the photo
  const placed = pixels && aspect ? frameOf(pixels[0], pixels[1], aspect, framing) : null;
  const all = placed && pixels ? { left: Math.min(0, placed.left), top: Math.min(0, placed.top), right: Math.max(pixels[0], placed.left + placed.width), bottom: Math.max(pixels[1], placed.top + placed.height) } : null;
  const percent = (at: number, from: number, across: number) => `${((at - from) / across) * 100}%`;
  const box = (left: number, top: number, width: number, height: number) =>
    all ? { left: percent(left, all.left, all.right - all.left), top: percent(top, all.top, all.bottom - all.top), width: percent(width, 0, all.right - all.left), height: percent(height, 0, all.bottom - all.top) } : undefined;

  const drag = (event: PointerEvent<HTMLElement>) => {
    if (!pixels || !all || !room.current) return;
    event.preventDefault();
    const start = { x: event.clientX, y: event.clientY, at: framing };
    const shown = room.current.getBoundingClientRect();
    const scale = { x: (all.right - all.left) / shown.width / pixels[0], y: (all.bottom - all.top) / shown.height / pixels[1] };
    const move = (moved: globalThis.PointerEvent) =>
      change({ x: Math.min(1, Math.max(0, start.at.x + (moved.clientX - start.x) * scale.x)), y: Math.min(1, Math.max(0, start.at.y + (moved.clientY - start.y) * scale.y)) });
    const done = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", done);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", done);
  };
  const press = (event: KeyboardEvent<HTMLElement>) => {
    const by = event.shiftKey ? 0.1 : 0.01;
    const way = { ArrowLeft: [-by, 0], ArrowRight: [by, 0], ArrowUp: [0, -by], ArrowDown: [0, by] }[event.key];
    if (!way) return;
    event.preventDefault();
    change({ x: Math.min(1, Math.max(0, framing.x + way[0]!)), y: Math.min(1, Math.max(0, framing.y + way[1]!)) });
  };
  const keep = async () => {
    setKeeping(true);
    try {
      const kept = await lithophanes.change(whose, one.id, framing, !fresh, size);
      onKept(kept.lithophane, kept.lithophanes);
    } catch (error) {
      setNote(said(error));
      setKeeping(false);
    }
  };

  return (
    <Panel title="Make a lithophane" wide onClose={onClose}>
    <section className="litho-editor">
      <div className="framing">
      <div className="on-photo" ref={room} style={all ? ({ aspectRatio: `${all.right - all.left} / ${all.bottom - all.top}`, "--aspect": (all.right - all.left) / (all.bottom - all.top) } as CSSProperties) : undefined}>
        <img src={photoOf(one)} alt="The photo" draggable={false} style={pixels ? box(0, 0, pixels[0], pixels[1]) : undefined} onLoad={(event) => setPixels([event.currentTarget.naturalWidth, event.currentTarget.naturalHeight])} />
        {placed ? <i className="litho-frame" role="button" tabIndex={0} aria-label="The panel: drag it, or move it with the arrow keys" style={box(placed.left, placed.top, placed.width, placed.height)} onPointerDown={drag} onKeyDown={press} /> : null}
      </div>
      <label className="litho-range">
        <span>Zoom</span>
        <input type="range" min={1} max={4} step={0.05} value={framing.zoom} style={along(framing.zoom, 1, 4)} onChange={(event) => change({ zoom: Number(event.target.value) })} />
      </label>
      <label className="litho-check">
        <input type="checkbox" checked={framing.fill} onChange={(event) => change({ fill: event.target.checked, zoom: 1 })} />
        <span>Fill the sides</span>
      </label>
      <label className="litho-check">
        <input type="checkbox" checked={framing.grey} onChange={(event) => change({ grey: event.target.checked })} />
        <span>Grey background</span>
      </label>
      <fieldset className="litho-levels">
        <legend>Levels</legend>
        <label className="litho-range">
          <span>Dark</span>
          <input type="range" min={0} max={0.45} step={0.01} value={framing.low} style={along(framing.low, 0, 0.45)} onChange={(event) => change({ low: Number(event.target.value) })} />
        </label>
        <label className="litho-range">
          <span>Light</span>
          <input type="range" min={0.55} max={1} step={0.01} value={framing.high} style={along(framing.high, 0.55, 1)} onChange={(event) => change({ high: Number(event.target.value) })} />
        </label>
      </fieldset>
      </div>
      <div className="as-lit">
        <p className="hint">As it looks with the light on</p>
        <div className="lit">{lit ? <img src={lit} alt="As it looks lit" /> : <span className="hint">Lighting it…</span>}</div>
        {note ? <p className="hint" role="status">{note}</p> : null}
        <div className="at-foot">
          <button type="button" className="quiet-press strong" disabled={keeping} onClick={() => void keep()}>{keeping ? "Generating…" : "Generate"}</button>
          {onAnother ? <button type="button" className="quiet-press" disabled={keeping} onClick={onAnother}>Choose another photo</button> : null}
          <button type="button" className="quiet-press" disabled={keeping} onClick={onClose}>Cancel</button>
        </div>
      </div>
    </section>
    </Panel>
  );
}
