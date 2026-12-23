import { useRef, useState } from "react";
import type { Mesh } from "three";
import type { AreaSelection, BuiltRevision, Limits } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import type { Paint } from "../filaments/look";
import { useEscape } from "../lib/keyboard";
import { PartsCard, roomBeside, useParts } from "../parts";
import { useAreaSelection } from "./useAreaSelection";
import { View, type CutAxis, type From, type Room } from "./View";

export interface StageProps {
  built: BuiltRevision | null;
  version: number | null;
  colour: Paint;
  room: Room;
  dimmed: boolean;
  area: AreaSelection | null;
  /** Present when an AI is ready: then a spot can be chosen to talk about. */
  onArea?: ((area: AreaSelection) => void) | undefined;
  facings: Limits["facings"];
}

const VIEWS: [From, string][] = [["corner", "Corner"], ["front", "Front"], ["side", "Side"], ["top", "Top"]];
const CUTS: [CutAxis, string][] = [["x", "Side"], ["y", "Front"], ["z", "Top"]];

/** The design, and the bar underneath with everything that has to do with looking at it. */
export function Stage({ built, version, colour, room: free, dimmed, area, onArea, facings }: StageProps) {
  const surface = useRef<Mesh>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [look, setLook] = useState<{ from: From; turn: number }>({ from: "corner", turn: 0 });
  const [sizes, setSizes] = useState(false);
  const [cut, setCut] = useState<{ axis: CutAxis; at: number } | null>(null);
  const spot = useAreaSelection({ built, version, area, onSelectArea: onArea, surface, facings, canvas });
  useEscape(() => setCut(null), cut !== null);
  const beside = roomBeside(free, window.innerWidth, true);
  const parts = useParts(built, beside.narrow);
  const room = parts && !parts.folded ? beside.room : free;

  return (
    <div className="stage">
      <View built={built} colour={colour} room={room} look={look} sizes={sizes} cut={built ? cut : null} dimmed={dimmed} area={area} surface={surface} canvas={canvas} choosing={spot.selecting} parts={parts}>
        {spot.probe}
      </View>
      {spot.layer}
      {parts && !beside.none ? <PartsCard parts={parts} left={beside.left} below={free.left === 0} /> : null}
      {built ? (
        <div className="foot" style={{ left: room.left, right: room.right }}>
          <div className="foot-row" data-doing={cut !== null || spot.selecting || undefined}>
            <div className="tools">
            {cut ? (
              <div className="card bar" role="group" aria-label="Cut through">
                {CUTS.map(([axis, says]) => (
                  <button key={axis} type="button" className="text-button" aria-pressed={cut.axis === axis} onClick={() => setCut({ ...cut, axis })}>
                    {says}
                  </button>
                ))}
                <input type="range" min={2} max={98} value={cut.at * 100} aria-label="How far" style={{ "--at": `${((cut.at * 100 - 2) / 96) * 100}%` } as React.CSSProperties} onChange={(event) => setCut({ ...cut, at: Number(event.target.value) / 100 })} />
                <button type="button" className="done" onClick={() => setCut(null)}>Done</button>
              </div>
            ) : spot.selecting ? (
              <div className="card bar">
                <p>{spot.caption}</p>
                <button type="button" className="done" onClick={spot.toggle}>Done</button>
              </div>
            ) : (
              <div className="card bar" role="toolbar" aria-label="Look at the design">
                <Pop className="icon-button" listClass="views" label="View" button={<Icon name="view" />}>
                  {(close) => VIEWS.map(([from, says]) => (
                    <button key={from} type="button" aria-pressed={look.from === from} onClick={() => { close(); setLook({ from, turn: look.turn + 1 }); }}><b>{says}</b></button>
                  ))}
                </Pop>
                <IconButton icon="measure" label="Measure" aria-pressed={sizes} onClick={() => { parts?.close(); setSizes(!sizes); }} />
                <IconButton icon="cut" label="Cut through" onClick={() => setCut({ axis: "x", at: 0.5 })} />
                {spot.available ? <IconButton icon="spot" label="Point at a spot" onClick={() => spot.toggle()} /> : null}
              </div>
            )}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
