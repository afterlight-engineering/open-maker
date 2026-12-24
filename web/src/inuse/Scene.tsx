import { useEffect, useMemo, useRef, useState } from "react";
import type { Version } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import { useEscape } from "../lib/keyboard";
import { useBent, useMoving as useOtherSizes } from "../live/live";
import { eyeNow } from "../viewer/eye";
import type { Room } from "../viewer/View";
import { Above } from "./Above";
import { solidsOf, standing, useAsked, useMoving } from "./ask";
import { canFilm, film, SHAPES, type Shape } from "./film";
import type { PlaceName } from "./place";
import { asked, isLamp, plain, PLACES, reachOf, type Painted } from "./scenario";
import { fromHere, Show } from "./show";
import "./inuse.css";

export interface SceneProps {
  /** What the design is called: so is its film. */
  title: string;
  version: Version;
  colour: Painted;
  room: Room;
  /** Goes up with each scene that the AI makes. */
  scenes: number;
  onClose: () => void;
}

/** Three seconds are enough to read it. */
const TOLD = 3000;
/** With the arrow keys, so many seconds of the scene on or back. */
const STEP = 0.25;
const calm = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/** The design in use: it moves by itself, in a light of its own. It is a scene and no test, and it says so. */
export default function Scene({ title, version, colour, room, scenes, onClose }: SceneProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const veil = useRef<HTMLCanvasElement>(null);
  const picture = useRef<HTMLDivElement>(null);
  const show = useRef<Show | null>(null);
  const [light, setLight] = useState<{ of: number; night: boolean } | null>(null); // what somebody pressed, until there is a new scene
  const scene = useAsked(version.design, scenes);
  const night = light?.of === scenes ? light.night : scene?.light === "night";
  const [chosen, setChosen] = useState<{ of: number; place: PlaceName } | null>(null); // the same for the place
  const place = chosen?.of === scenes ? chosen.place : undefined;
  const [size, setSize] = useState<string | null>(null);
  const [plays, setPlays] = useState(() => !calm());
  const [ready, setReady] = useState(false); // the first picture is there
  const [moves, setMoves] = useState(false);
  const [told, setTold] = useState(false);
  const [leaves, setLeaves] = useState(false);
  const [wrong, setWrong] = useState(""); // the stage that could not be built
  const moving = useMoving(version, size ?? scene?.moved_by ?? null, scene?.also?.size ?? null, scene !== undefined);
  const ways = moving?.ways ?? null;
  const others = useOtherSizes(version) !== null; // pulled at a slider, and not saved: the scene shows a version
  const bent = JSON.stringify(useBent(version).bent); // it stands here as it is bent in the window
  const solids = useMemo(() => solidsOf(version.mesh, ways, standing(version.mesh, JSON.parse(bent) as Record<string, number>)), [version.mesh, ways, bent]);
  const known = scene !== undefined && (!version.ours || moving !== null); // before that it would be built twice
  const painted = JSON.stringify(colour satisfies Painted); // the page makes the object anew more often than the colours change
  const says = useMemo(() => {
    const own = { lamp: scene?.room_lamp ?? !isLamp(title), light: night ? "night" as const : "day" as const };
    const colours = JSON.parse(painted) as Painted;
    return { ...(scene ? asked(scene, colours, night, ways, solids, version, place) : plain(colours, night, ways, reachOf(solids), place)), ...own };
  }, [scene, painted, night, ways, solids, version, place, title]);
  const stage = `${place ?? ""}/${scene === undefined}/${scenes}/${ways?.second ?? ""}/${version.design}/${version.number}/${night}/${ways?.steps ?? 0}/${painted}/${bent}`;
  const [saving, setSaving] = useState<number | null>(null); // how far the film is, from 0 to 1
  const [refused, setRefused] = useState("");
  const stops = useRef<AbortController | null>(null);
  useEffect(() => () => stops.current?.abort(), []);
  const leave = () => {
    if (leaves) return;
    setLeaves(true);
    void (show.current?.leave() ?? Promise.resolve()).then(onClose);
  };
  useEscape(() => (stops.current ? stops.current.abort() : leave()));

  const save = async (shape: Shape) => {
    const stop = (stops.current = new AbortController());
    setRefused("");
    setPlays(false);
    setSaving(0);
    try {
      const made = await film({ steps: ways?.steps ?? 1, stands: ways?.stands ?? 0, solids }, says, shape, setSaving, stop.signal);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(made);
      link.download = `${title.replace(/[\\/:*?"<>|]+/g, " ").trim() || "In use"}, in use, ${shape.replace(":", "x")}.mp4`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
    } catch (error) {
      if (!stop.signal.aborted) setRefused(error instanceof Error ? error.message : "The film could not be saved.");
    } finally {
      stops.current = null;
      setSaving(null);
      setPlays(!calm());
    }
  };

  useEffect(() => {
    const one = (show.current = new Show(canvas.current!, veil.current!, picture.current!, calm() ? null : fromHere(eyeNow())));
    return () => {
      one.end();
      show.current = null;
    };
  }, []);
  // A stage for each design, each light and each place. What comes in at the same time comes onto one stage.
  useEffect(() => {
    if (!known) return;
    const put = () => void show.current?.put({ steps: ways?.steps ?? 1, stands: ways?.stands ?? 0, solids }, says).then((there) => {
      if (!there) return;
      setMoves(show.current?.moves ?? false);
      setReady(true);
    }, () => {
      setWrong(stage); // no 3D here
      setReady(true);
    });
    const timer = window.setTimeout(put, show.current?.empty ? 0 : 60);
    return () => window.clearTimeout(timer);
  }, [known, solids, says, ways, stage]);
  const { left, right, top, bottom } = room;
  useEffect(() => show.current?.room({ left, right, top, bottom }), [left, right, top, bottom]);
  useEffect(() => {
    if (show.current) show.current.plays = plays;
  }, [plays]);
  useEffect(() => {
    if (!ready) return;
    const timer = window.setTimeout(() => setTold(true), TOLD);
    return () => window.clearTimeout(timer);
  }, [ready]);
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      const way = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!way || !moves || stops.current || event.metaKey || event.ctrlKey || event.altKey) return;
      if ((event.target as HTMLElement).closest("input, textarea, [contenteditable], [role=slider], [role=separator], [role=tree], .pop, [aria-modal=true]")) return;
      event.preventDefault();
      setPlays(false);
      show.current?.step(way * STEP);
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  }, [moves]);

  const held = useRef<{ x: number; y: number } | null>(null);
  const drag = {
    onPointerDown: (event: React.PointerEvent) => {
      event.currentTarget.setPointerCapture?.(event.pointerId);
      held.current = { x: event.clientX, y: event.clientY };
    },
    onPointerMove: (event: React.PointerEvent) => {
      if (!held.current) return;
      show.current?.turn((held.current.x - event.clientX) * 0.4, (event.clientY - held.current.y) * 0.25);
      held.current = { x: event.clientX, y: event.clientY };
    },
    onPointerUp: () => { held.current = null; },
    onWheel: (event: React.WheelEvent) => show.current?.nearer(Math.exp(event.deltaY * 0.0012)),
  };

  const label = (name: string) => version.schema[name]?.label ?? name;
  const stiff = solids.filter(({ changes }) => changes).map(({ part }) => part);
  const note = saving !== null ? `Saving the film, ${Math.round(saving * 100)} %` : refused ? refused : wrong === stage ? "This browser can’t draw it."
    : moving?.trouble ? moving.trouble
      : moving?.size && !moving.over ? `Finding out how it moves, ${moving.done} of ${moving.of || 13}`
        : stiff.length ? `${[...new Set(stiff)].join(", ")}: changes its shape as it moves, so it stands still here`
          : others ? "Press Save to see your change here" : told ? "" : "A scene, not a test";

  return (
    <div className="playing" data-on={(ready && !leaves) || undefined}>
      <div className="picture" ref={picture}>
        <canvas ref={canvas} aria-label={`${version.why || "The design"}, in use`} {...drag} />
        <canvas className="veil" ref={veil} aria-hidden="true" />
      </div>
      <div className="foot" style={{ left, right }} hidden={!ready || leaves}>
        <div className="foot-row" data-doing>
          <div className="tools">
            <p className="playing-note" role="status" data-gone={!note || undefined}>{note || "A scene, not a test"}</p>
            <div className="card bar" role="toolbar" aria-label="In use">
              {moves ? <button type="button" className="icon-button" disabled={saving !== null} aria-label={plays ? "Pause" : "Play"} data-hint={plays ? "Pause" : "Play"} onClick={() => setPlays(!plays)}><Icon name={plays ? "pause" : "play"} /></button> : null}
              {moving && moving.by.length > 1 ? (
                <Above><Pop className="text-button" listClass="views" label="What moves it" button={<>{label(moving.size ?? moving.by[0]!)} <Icon name="down" size="small" /></>}>
                  {(close) => moving.by.map((one) => <button key={one} type="button" aria-pressed={one === moving.size} onClick={() => { close(); setSize(one); }}><b>{label(one)}</b></button>)}
                </Pop></Above>
              ) : null}
              <Above><Pop className="text-button" listClass="views" label="Where it stands" disabled={saving !== null} button={<>{PLACES[says.place ?? "desk"]} <Icon name="down" size="small" /></>}>
                {(close) => (Object.keys(PLACES) as PlaceName[]).map((one) => <button key={one} type="button" aria-pressed={one === says.place} onClick={() => { close(); setChosen({ of: scenes, place: one }); }}><b>{PLACES[one]}</b></button>)}
              </Pop></Above>
              <IconButton icon={night ? "moon" : "sun"} label={night ? "By day" : "At night"} onClick={() => setLight({ of: scenes, night: !night })} />
              {saving !== null ? <button type="button" className="done" onClick={() => stops.current?.abort()}>Stop</button> : (
                <>
                  {canFilm() ? (
                    <Above><Pop className="icon-button" listClass="views films" label="Save as a film" button={<Icon name="save" />}>
                      {(close) => (Object.keys(SHAPES) as Shape[]).map((shape) => <button key={shape} type="button" onClick={() => { close(); void save(shape); }}><b>{shape}</b><span>{SHAPES[shape].says}</span></button>)}
                    </Pop></Above>
                  ) : null}
                  <button type="button" className="done" onClick={leave}>Done</button>
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
