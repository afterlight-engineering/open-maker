import { useCallback, useRef, useState, type ReactNode, type RefObject } from "react";
import type { Mesh } from "three";
import type { AreaSelection, BuiltRevision, Limits } from "../api/types";
import { teller } from "../lib/teller";
import { cropView, facingOf, type ScreenRect } from "./area";
import { AreaProbe, type AreaPicker } from "./AreaProbe";
import { detail, featuresOf, inWords, type Feature } from "./features";
import type { Pointed } from "./pick";
import { Glow, HoverGlow, Pointer, type Finder } from "./Pointer";
import { SelectLayer } from "./SelectLayer";

const GUIDE = "Press an edge, a hole or a face, or draw a box around a part.";
const MISSED = "Nothing there. Point at the design.";

interface Options {
  built: BuiltRevision | null;
  /** Version number of ``built``; null for an unsaved preview, which cannot be selected. */
  version: number | null;
  /** What is chosen already. */
  area: AreaSelection | null;
  /** Present when an AI is ready. */
  onSelectArea?: (area: AreaSelection) => void;
  surface: RefObject<Mesh | null>;
  /** The server's facing names and axes, from /api/health. */
  facings: Limits["facings"];
  canvas: RefObject<HTMLCanvasElement | null>;
}

interface AreaSelectionTool {
  /** A saved version is shown and an AI is ready. */
  available: boolean;
  selecting: boolean;
  toggle: () => void;
  /** Guidance for the viewer caption while selecting; null otherwise. */
  caption: string | null;
  /** Goes inside the Canvas: finds what lies under the pointer, and lets it glow. */
  probe: ReactNode;
  /** Goes over the Canvas while selecting. */
  layer: ReactNode;
}

const ORDER = { face: 0, hole: 1, edge: 2 };

/** "Point at a spot": take an edge, a hole, a face or a box of the shown version, and hand it, with a view of it, to the chat. */
export function useAreaSelection({ built, version, area, onSelectArea, surface, facings, canvas }: Options): AreaSelectionTool {
  const [selecting, setSelecting] = useState(false);
  const [missed, setMissed] = useState(false);
  const picker = useRef<AreaPicker | null>(null);
  const finder = useRef<Finder | null>(null);
  const [hover] = useState(() => teller<Feature | null>(null));
  const register = useCallback((pick: AreaPicker | null) => {
    picker.current = pick;
  }, []);
  const find = useCallback((one: Finder | null) => {
    finder.current = one;
  }, []);
  const stop = useCallback(() => {
    setSelecting(false);
    setMissed(false);
  }, []);
  const available = Boolean(built && version && onSelectArea);
  const active = selecting && available;

  const hand = (summary: Omit<AreaSelection, "revision" | "version" | "image">, rect: ScreenRect) => {
    onSelectArea!({ ...summary, revision: built!.revision, version: version!, image: cropView(canvas.current!, rect) });
    stop();
  };
  const select = (rect: ScreenRect) => {
    const summary = picker.current?.(rect);
    if (summary && canvas.current) hand(summary, rect);
    else setMissed(true);
  };
  const take = ({ feature, point }: Pointed) => {
    if (!finder.current || !canvas.current) return;
    const [x, y] = finder.current.screen(feature)?.(point) ?? [0, 0];
    hand({ min: feature.low.toArray(), max: feature.high.toArray(), facing: facingOf(feature.normal, facings), what: { kind: feature.kind, says: inWords(feature), detail: detail(feature) }, feature }, { x: x - 50, y: y - 36, width: 100, height: 72 });
  };

  const chosen = area?.feature && built && area.revision === built.revision ? area.feature : null;
  return {
    available,
    selecting: active,
    toggle: () => (active ? stop() : setSelecting(true)),
    caption: active ? (missed ? MISSED : GUIDE) : null,
    probe: (
      <>
        <AreaProbe surface={surface} facings={facings} onReady={register} />
        {active && built ? <Pointer surface={surface} mesh={built.mesh} onReady={find} /> : null}
        {active && built ? <HoverGlow on={hover} surface={surface} mesh={built.mesh} /> : null}
        {chosen ? <Glow feature={chosen} strength={0.32} surface={surface} mesh={built!.mesh} /> : null}
      </>
    ),
    layer: active ? (
      <SelectLayer
        finder={finder}
        features={() => [...featuresOf(built!.mesh).all].sort((a, b) => ORDER[a.kind] - ORDER[b.kind] || b.amount - a.amount)}
        onHover={hover.say}
        onFeature={take}
        onSelect={select}
        onCancel={stop}
      />
    ) : null,
  };
}
