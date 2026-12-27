import { useCallback, useRef, useState, type ReactNode } from "react";
import type { Mesh } from "three";
import type { AreaSelection, BuiltRevision, Limits } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import type { Paint } from "../filaments/look";
import { useEscape } from "../lib/keyboard";
import { PartsCard, roomBeside, roomToPick, useParts, type PartsCardProps } from "../parts";
import { roomForSteps, StepLine, StepsButton, StepsCard, useSteps, type ForSteps } from "../steps";
import { useTryIt } from "../tryit";
import { useAreaSelection } from "./useAreaSelection";
import { useMeasure } from "./useMeasure";
import type { CutAxis, CutThrough } from "./cutting";
import type { Aims } from "./aim";
import { DISPLAYS, type Display } from "./display";
import { View, type From, type Room } from "./View";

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
  /** Somebody else is changing it, or it is being saved. */
  rests: boolean;
  /** The same with the sizes of this moment, once it is drawn finely: spots are chosen on that. */
  seen: BuiltRevision | null;
  /** Reset and Save, when Adjust isn't there to show them. */
  unsaved?: ReactNode;
  /** What one sets for the colour of one part. */
  colouring?: PartsCardProps["colouring"];
  /** One more button in the bar: "In use". */
  more?: ReactNode;
  /** Sends the AI a wish. Not there while something is being made. */
  onAsk?: ((wish: string) => void) | undefined;
  forSteps: ForSteps;
}

const VIEWS: [From, string][] = [["corner", "Corner"], ["front", "Front"], ["side", "Side"], ["top", "Top"]];
const CUTS: [CutAxis, string][] = [["x", "Side"], ["y", "Front"], ["z", "Top"]];

/** The design, and the bar underneath with everything that has to do with looking at it. */
export function Stage({ built, version, colour, room: free, dimmed, area, onArea, facings, rests, seen, unsaved, colouring, more, onAsk, forSteps }: StageProps) {
  const surface = useRef<Mesh>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const aims = useRef<Aims | null>(null);
  const [look, setLook] = useState<{ from: From; turn: number }>({ from: "corner", turn: 0 });
  const [sizes, setSizes] = useState(false);
  const [display, setDisplay] = useState<Display>("edges");
  const [cut, setCut] = useState<CutThrough | null>(null);
  const [turned, setTurned] = useState(false);
  const wasTurned = useCallback(() => setTurned(true), []);
  const lookFrom = (from: From) => {
    setLook({ from, turn: look.turn + 1 });
    setTurned(from !== "corner");
  };
  const reset = () => {
    parts?.close();
    setCut(null);
    lookFrom("corner");
  };
  const spot = useAreaSelection({ built: seen, version, area, onSelectArea: onArea, surface, facings, canvas });
  useEscape(() => setCut(null), cut !== null);
  const beside = roomBeside(free, window.innerWidth, true);
  const parts = useParts(built, beside.narrow);
  const steps = useSteps(built, parts, rests);
  /** The part that was pressed fills the view, or the whole design when none was. */
  const fill = () => {
    const pressed = parts?.lit != null ? ((surface.current?.userData.part as ((at: number) => Mesh | null) | undefined)?.(parts.lit) ?? null) : null;
    aims.current?.fill(pressed);
    setTurned(true);
  };
  const measure = useMeasure({ built: seen, surface });
  const measuring = (on: boolean) => {
    parts?.measure(on);
    setSizes(on);
    if (on) measure.start();
    else measure.stop();
  };
  useEscape(() => measuring(false), measure.on);
  const putTogether = (open: boolean) => {
    reset();
    steps?.show(open);
  };
  const [picking, setPicking] = useState(false);
  const aside = roomToPick(picking, window.innerWidth);
  const around = steps?.open ? roomForSteps(free, window.innerWidth) : parts && !parts.folded ? beside.room : free;
  const trying = useTryIt(built, { seen, room: { ...around, left: around.left + aside, briefly: (around.briefly ?? 0) + aside }, filament: colour, parts, rests: !onAsk, onAsk });
  const { room } = trying;

  return (
    <div className="stage">
      <View built={built} colour={colour} room={room} look={look} sizes={sizes} cut={built ? cut : null} onCut={setCut} onTurned={wasTurned} dimmed={dimmed} area={area} surface={surface} canvas={canvas} choosing={spot.selecting} measuring={measure.on} parts={measure.on && steps ? { ...steps.parts, light: () => undefined } : (steps?.parts ?? null)} moved={trying.moved} display={display} aims={aims}>
        {spot.probe}
        {measure.probe}
        {trying.scene}
      </View>
      {spot.layer}
      {steps?.open ? <StepsCard {...forSteps} steps={steps} right={free.right} rests={rests} onClose={() => putTogether(false)} /> : parts && !beside.none ? <PartsCard parts={parts} left={beside.left} below={free.left === 0} unsaved={unsaved} rests={rests} colour={colour} colouring={colouring} onPicking={setPicking} /> : null}
      {built ? (
        <div className="foot" style={{ left: room.left, right: room.right }}>
          <div className="foot-row" data-doing={cut !== null || spot.selecting || measure.on || undefined}>
            <div className="tools">
            {steps?.open ? <StepLine walk={steps.walk} onDone={() => putTogether(false)} /> : cut ? (
              <div className="card bar" role="group" aria-label="Cut through">
                {CUTS.map(([axis, says]) => (
                  <button key={axis} type="button" className="text-button" aria-pressed={cut.axis === axis} data-hint={cut.axis === axis ? "Press again for the other half" : undefined} onClick={() => setCut(cut.axis === axis ? { ...cut, turned: !cut.turned } : { ...cut, axis })}>
                    {says}
                  </button>
                ))}
                <input type="range" min={2} max={98} value={cut.at * 100} aria-label="How far" style={{ "--at": `${((cut.at * 100 - 2) / 96) * 100}%` } as React.CSSProperties} onChange={(event) => setCut({ ...cut, at: Number(event.target.value) / 100 })} />
                <button type="button" className="done" onClick={() => setCut(null)}>Done</button>
              </div>
            ) : measure.on ? (
              <div className="card bar" role="group" aria-label="Measure">
                <p role="status">{measure.says}</p>
                <button type="button" className="done" onClick={() => measuring(false)}>Done</button>
              </div>
            ) : spot.selecting ? (
              <div className="card bar">
                <p>{spot.caption}</p>
                <button type="button" className="done" onClick={spot.toggle}>Done</button>
              </div>
            ) : trying.open ? trying.card : (
              <div className="card bar" role="toolbar" aria-label="Look at the design">
                <Pop className="icon-button" listClass="views" label="View" more="See it from the front, the side or the top" button={<Icon name="view" />}>
                  {(close) => <>
                    {VIEWS.map(([from, says]) => (
                      <button key={from} type="button" aria-pressed={look.from === from} onClick={() => { close(); lookFrom(from); }}><b>{says}</b></button>
                    ))}
                    <button type="button" data-hint={parts?.lit != null ? "The part you pressed, as large as it fits" : "All of it, as large as it fits. A double press on the design turns it around that spot"} onClick={() => { close(); fill(); }}><b>Fill the view</b></button>
                  </>}
                </Pop>
                <Pop className="icon-button" listClass="views" label="Draw it" more="Solid, with its edges, as a wireframe or seen through" button={<Icon name="display" />}>
                  {(close) => DISPLAYS.map(([way, says, more]) => (
                    <button key={way} type="button" aria-pressed={display === way} data-hint={more} onClick={() => { close(); setDisplay(way); }}><b>{says}</b></button>
                  ))}
                </Pop>
                <IconButton icon="measure" label="Measure" data-more="How wide, deep and high it is, and between two points that you press" onClick={() => measuring(true)} />
                <IconButton icon="cut" label="Cut through" data-more="See inside. Drag the cut where you want it" onClick={() => setCut({ axis: "x", at: 0.5 })} />
                {onArea ? <IconButton icon="spot" label="Point at a spot" data-more="Mark a place, then say what should change there" onClick={() => spot.toggle()} /> : null}
                {steps ? <StepsButton onOpen={() => putTogether(true)} /> : null}
                {trying.button}
                {more}
              </div>
            )}
              {!trying.open && (turned || cut || parts?.apartOrOpen) ? <button type="button" className="card bar reset" data-hint="Together and whole again, and seen from the corner" onClick={reset}>Reset view</button> : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
