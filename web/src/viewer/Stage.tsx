import { useCallback, useRef, useState, type CSSProperties, type ReactNode } from "react";
import type { Mesh } from "three";
import type { AreaSelection, BuiltRevision, Limits } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import { Slider } from "../components/Slider";
import type { Paint } from "../filaments/look";
import { useEscape } from "../lib/keyboard";
import { size } from "../lib/sizes";
import { useTall } from "../lib/small";
import { PartsCard, roomBeside, useParts, type PartsCardProps } from "../parts";
import { roomForSteps, StepLine, StepsButton, StepsCard, useSteps, type ForSteps } from "../steps";
import { useTryIt } from "../tryit";
import type { PlateOverview } from "../printing/usePlates";
import { PlateEditor } from "../printing/PlateEditor";
import { SlicePaths } from "../printing/SlicePaths";
import { SlicePreview, useSliceInspection, type SliceSource } from "../printing/SlicePreview";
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
  plate?: readonly number[];
  overview?: PlateOverview | null;
  sliced?: SliceSource;
  codeHost?: HTMLElement | null;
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
export function Stage({ built, version, colour, room: given, plate, overview = null, sliced, codeHost = null, dimmed, area, onArea, facings, rests, seen, unsaved, colouring, more, onAsk, forSteps }: StageProps) {
  const inspection = useSliceInspection(sliced?.job, sliced?.colour ?? colour.hexes[0], sliced?.batch?.id);
  const { view: slice, overlay } = inspection;
  const waiting = sliced && !slice && !inspection.error ? sliced.arranged : null;
  const surface = useRef<Mesh>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const aims = useRef<Aims | null>(null);
  const [look, setLook] = useState<{ from: From; turn: number }>({ from: "corner", turn: 0 });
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
  const plateViews = <Pop button={<Icon name="view" />} className="icon-button" label="View" listClass="plate-views" anchor="toolbar">
    {(dismiss) => <>
      <button type="button" onClick={() => { lookFrom("top"); dismiss(); }}>Top view</button>
      <button type="button" onClick={() => { reset(); dismiss(); }}>Reset view</button>
    </>}
  </Pop>;
  const designing = !sliced && !overview;
  const spot = useAreaSelection({ built: seen, version, area, onSelectArea: designing ? onArea : undefined, surface, facings, canvas });
  useEscape(() => setCut(null), designing && cut !== null);
  // On a phone the words of the bar may stand in a second row. The design stands above that as well.
  const phone = given.held === "below";
  const [bar, barRef] = useTall();
  const second = phone || sliced ? Math.max(0, bar - size("--tool") - 2 * size("--x4")) : 0;
  const free = second ? { ...given, bottom: given.bottom + second, sheet: (given.sheet ?? 0) + second } : given;
  const beside = roomBeside(free, window.innerWidth, true);
  const parts = useParts(built, beside.narrow);
  const steps = useSteps(built, parts, rests);
  /** The part that was pressed fills the view, or the whole design when none was. */
  const fill = () => {
    const part = surface.current?.userData.part as ((at: number) => Mesh | null) | undefined;
    aims.current?.fill(parts?.lit != null && part ? part(parts.lit) : null);
    setTurned(true);
  };
  const measure = useMeasure({ built: seen, surface });
  const setMeasuring = (on: boolean) => {
    parts?.measure(on);
    if (on) measure.start();
    else measure.stop();
  };
  const takingPoints = designing && measure.on;
  useEscape(() => setMeasuring(false), takingPoints);
  const putTogether = (open: boolean) => {
    reset();
    steps?.show(open);
  };
  const around = steps?.open ? roomForSteps(free, window.innerWidth) : parts && !parts.folded ? beside.room : free;
  const trying = useTryIt(built, { seen, room: around, filament: colour, parts, rests: !onAsk, onAsk });
  const room = designing ? trying.room : free;
  const shownParts = steps?.parts ?? null;

  return (
    <div className="stage" style={{ "--spot-right": `${room.right}px`, "--spot-bottom": `${room.bottom}px` } as CSSProperties}>
      <View built={built} colour={colour} room={room} overview={waiting ?? overview} plate={sliced?.plate ?? plate} sliced={Boolean(sliced)}
        sliceHeight={sliced?.arranged ? Math.max(...sliced.arranged.placements.map((part) => part.center[2] * 2)) : slice?.layers.at(-1)?.height ?? 0}
        look={look} measuring={takingPoints} display={designing ? display : "edges"} aims={aims}
        cut={designing && built ? cut : null} onCut={setCut} onTurned={wasTurned} dimmed={dimmed} area={area} surface={surface} canvas={canvas} choosing={spot.selecting}
        parts={takingPoints && shownParts ? { ...shownParts, light: () => undefined } : shownParts} moved={trying.moved}>
        {sliced && slice ? <>
          <SlicePaths nozzle={sliced.nozzle} filament={inspection.filament} layers={slice.layers} plate={sliced.plate} roles={inspection.overviewRoles}
            hidden={slice.hidden} first={slice.only ? slice.layer : 1} last={slice.layer} current={overlay ? new Map() : inspection.visible} />
          {overlay && <SlicePaths {...overlay} nozzle={sliced.nozzle} filament={inspection.filament} plate={sliced.plate} hidden={slice.hidden}
            first={1} last={1} below={slice.layers[slice.layer - 2]?.height ?? 0} current={inspection.visible} />}
        </> : designing ? <>{spot.probe}{measure.probe}{trying.scene}</> : null}
      </View>
      {designing && spot.layer}
      {designing && (steps?.open ? <StepsCard {...forSteps} steps={steps} right={free.right} rests={rests} onClose={() => putTogether(false)} /> : parts && !beside.none ? <PartsCard parts={parts} of={built?.of} left={beside.left} below={free.left === 0} unsaved={unsaved} rests={rests} colour={colour} colouring={colouring} /> : null)}
      {overview ? (
        <div className="foot" style={{ left: room.left, right: room.right }}>
          <div className="foot-row" ref={phone ? barRef : undefined}>
            <PlateEditor overview={overview} views={plateViews} />
          </div>
        </div>
      ) : sliced ? (
        <div className="foot" style={{ left: room.left, right: room.right }}>
          <div className="foot-row" ref={barRef}>
            <SlicePreview compact={phone} codeHost={codeHost} source={sliced} inspection={inspection} views={plateViews} />
          </div>
        </div>
      ) : built ? (
        <div className="foot" style={{ left: room.left, right: room.right }}>
          <div className="foot-row" data-doing={cut !== null || spot.selecting || measure.on || undefined}>
            <div className="tools">
            {steps?.open ? <StepLine walk={steps.walk} onDone={() => putTogether(false)} /> : cut ? (
              <div className="card bar cut-through" role="group" aria-label="Cut through">
                {CUTS.map(([axis, says]) => (
                  <button key={axis} type="button" className="text-button" aria-pressed={cut.axis === axis} data-hint={cut.axis === axis ? "Press again for the other half" : undefined} onClick={() => setCut(cut.axis === axis ? { ...cut, turned: !cut.turned } : { ...cut, axis })}>
                    {says}
                  </button>
                ))}
                <Slider min={2} max={98} value={cut.at * 100} aria-label="How far" onChange={(event) => setCut({ ...cut, at: event.target.valueAsNumber / 100 })} />
                <button type="button" className="done" onClick={() => setCut(null)}>Done</button>
              </div>
            ) : measure.on ? (
              <div ref={phone ? barRef : undefined} className="card bar measure" role="group" aria-label="Measure">
                <p role="status">{measure.says}</p>
                <button type="button" className="done" onClick={() => setMeasuring(false)}>Done</button>
              </div>
            ) : spot.selecting ? (
              <div className="card bar">
                <p>{spot.caption}</p>
                <button type="button" className="done" onClick={spot.toggle}>Done</button>
              </div>
            ) : trying.open ? trying.card : (
              <div ref={phone ? barRef : undefined} className="card bar" role="toolbar" aria-label="Look at the design">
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
                <IconButton icon="measure" label="Measure" data-more="How wide, deep and high it is, and between two points that you press" onClick={() => setMeasuring(true)} />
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
