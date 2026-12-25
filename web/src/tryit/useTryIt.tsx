import type { ThreeEvent } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { Matrix4, type Group } from "three";
import type { BuiltRevision, Mesh } from "../api/types";
import { Icon } from "../components/Icon";
import { keep, kept } from "../lib/kept";
import { useEscape } from "../lib/keyboard";
import { size } from "../lib/sizes";
import { partGeometry, sizeOf } from "../viewer/geometry";
import type { Room } from "../viewer/View";
import { Card } from "./Card";
import { asOne, piecesOf } from "./pieces";
import { Scene, type Does, type Lies } from "./Scene";
import { cornersAs, placed, spreadAs, waysToStand, type Standing } from "./skin";
import { onTable } from "./table";
import { MENU, phoneOn, thingsFor, type Kind, type Placed } from "./things";
import { answer, bodyOf, DESK, easiest, stands, type Ground, type Thing } from "./tip";
import { printedIn, saysWeight, together, weigh, type Printed } from "./weight";
import { helps, result } from "./words";
import "./tryit.css";

/** What a place like the room can bring along. Without it the design stands alone on a wooden desk, and one can put a phone, a plant or pens on it. */
export interface Given {
  /** How much of each edge of the picture is covered by what floats there. */
  room: Room;
  ground?: Ground;
  /** What stands on it, already drawn by whoever gives it. See `Thing` for its frame. The same list has to be the same array. */
  things?: readonly Thing[];
  filament?: Printed;
  /** A design in several parts moves as one, with its joints as they are. Pulled apart, nobody pushes it. */
  parts?: { bent: readonly number[]; apartOrOpen: boolean; close: () => void } | null;
  /** The same with the sizes of this moment, and null while a hand moves them. Until it is drawn, the last one stays. */
  seen?: BuiltRevision | null;
  /** Something is being made right now: until that is there, nobody pushes. */
  rests?: boolean;
  /** Asks the AI for what would help. */
  onAsk?: ((wish: string) => void) | undefined;
}

export interface TryIt {
  open: boolean;
  /** The room that is left for the picture, above the card. */
  room: Room;
  /** For the 3D view, while it is open. */
  moved: Moved | null;
  /** Goes into the 3D view. */
  scene: ReactNode;
  /** "Push it", for the bar. */
  button: ReactNode;
  /** Takes the place of the bar while it is open. */
  card: ReactNode;
}

export interface Moved {
  /** The group around the design. */
  piece: RefObject<Group | null>;
  /** So many times as far away one stands, to see where it falls. */
  away: number;
  onTake: (event: ThreeEvent<PointerEvent>) => void;
}

interface Chosen {
  /** On which of its sides it stands. The first is as it is drawn. */
  way: number;
  /** Undefined is what we think belongs there. */
  on?: Kind | null;
  /** Where somebody pushed, in shares of its height, so that it is the same push when the design has changed. Null is the top, where it tips most easily. */
  push: { share: number; towards: number } | null;
}

interface Found {
  of: Mesh;
  way: number;
  /** Turned on the ground by so much, so that a phone on it looks at us. Never as it is drawn, which is how one knows it. */
  turned: number;
  things: Partial<Record<Kind, Placed>>;
  /** On this side a phone fits on it, or on none: -1. Many stands are printed lying down. */
  phoneWay: number;
}

const FRESH: Chosen = { way: 0, push: null };
const NOTHING: readonly Thing[] = [];
const KINDS = Object.keys(MENU) as Kind[];
const PLAIN: Printed = {};
/** The eye goes back first. Looking for places takes a moment, and would stop it on its way. */
const LOOKS_AFTER = 500;
/** Somebody has pushed one here, and knows how it goes. */
const PUSHED = "open-maker.pushed";

export function useTryIt(version: BuiltRevision | null, { seen = version, room, ground = DESK, things: brought, filament = PLAIN, parts = null, rests = false, onAsk }: Given): TryIt {
  const [last, setLast] = useState(seen);
  const built = seen ?? (last?.kind === version?.kind ? last : version);
  if (built !== last) setLast(built);
  const [wanted, setWanted] = useState<string | null>(null);
  const [chosen, setChosen] = useState(FRESH);
  const [found, setFound] = useState<Found | null>(null);
  const [lies, setLies] = useState<Lies>("home");
  const [toShow, setToShow] = useState(false);
  const piece = useRef<Group>(null);
  const does = useRef<Does>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);

  if (wanted !== null && (parts?.apartOrOpen || (built && built.kind !== wanted))) setWanted(null);
  const open = built !== null && built.mesh.indices.length > 0 && wanted === built.kind && !rests;
  const close = () => setWanted(null);
  const change = (some: Partial<Chosen>) => setChosen((is) => ({ ...is, ...some }));
  useEscape(close, open);
  useEffect(() => {
    if (!open && wasOpen.current && !wanted) opener.current?.focus({ preventScroll: true });
    wasOpen.current = open;
  }, [open, wanted]);

  const mesh = open ? built.mesh : null;
  const bent = parts?.bent.join(" ") ?? "";
  const pieces = useMemo(() => (mesh ? piecesOf(mesh, bent.split(" ").map(Number)) : []), [mesh, bent]);
  const it = useMemo(() => {
    if (!mesh) return null;
    const { offset, box } = partGeometry(mesh);
    const whole = asOne(pieces);
    const sides = sizeOf(box);
    return { whole, high: sides.z, fits: (sides.length() / 2) * 1.12, drawn: new Matrix4().makeTranslation(offset), ways: waysToStand(whole, [-offset.x, -offset.y]) };
  }, [mesh, pieces]);

  useEffect(() => {
    if (!it || brought) return;
    const timer = window.setTimeout(() => {
      const { whole, ways } = it;
      const way = Math.min(chosen.way, ways.length - 1);
      let things = thingsFor(whole, ways[way]!);
      const phone = things.phone?.look;
      const turned = way > 0 && phone?.kind === "phone" ? phone.turned : 0;
      if (turned) things = thingsFor(whole, turnedBy(ways[way]!, turned));
      const phoneWay = things.phone ? way : ways.findIndex((one, at) => at !== way && phoneOn(whole, one));
      setFound({ of: whole, way, turned, things, phoneWay });
    }, LOOKS_AFTER);
    return () => window.clearTimeout(timer);
  }, [it, chosen.way, brought]);

  const way = Math.min(chosen.way, (it?.ways.length ?? 1) - 1);
  const here = found && found.of === it?.whole && found.way === way ? found : null;
  const pose = useMemo(() => (it ? turnedBy(it.ways[way]!, here?.turned ?? 0) : null), [it, way, here?.turned]);
  const on = chosen.on === undefined ? (here?.things.phone ? "phone" : null) : chosen.on && here?.things[chosen.on] ? chosen.on : null;
  const own = on ? here?.things[on] : undefined;
  const things = useMemo(() => brought ?? (own ? [own] : NOTHING), [brought, own]);

  const { dense, called } = printedIn(built?.mesh.parts, filament);
  const weights = useMemo(() => {
    const each = dense.split(" ").map(Number);
    return pieces.map((one, at) => weigh(one, each[at]));
  }, [pieces, dense]);
  const body = useMemo(() => {
    if (!it || !pose) return null;
    const { grams, centre, spread } = together(weights);
    return bodyOf({ corners: cornersAs(it.whole, pose), grams, centre: placed(centre, pose), spread: spreadAs(spread, pose) }, things);
  }, [it, pose, weights, things]);
  const table = useMemo(() => (body ? onTable(body, ground) : null), [body, ground]);

  const push = useMemo(() => {
    if (!body) return null;
    const { towards, any } = stands(body) ? easiest(body) : { towards: 0, any: false };
    const { share, towards: way } = chosen.push ?? { share: 1, towards };
    const at = [body.centre[0], body.centre[1], share * body.top] as const;
    return { answer: answer(body, ground, at, way), at, towards: way, any: any && !chosen.push };
  }, [body, ground, chosen.push]);

  const weighs = saysWeight({ from: weights.reduce((sum, one) => sum + one.from, 0), to: weights.reduce((sum, one) => sum + one.to, 0) }) + called;
  // A tall one falls far. One takes a step back, but not so far that it gets small, and what stands on it is seen up to its top.
  // The eye stands as it did when this was opened, also when the design grows meanwhile.
  const [framed, setFramed] = useState<{ fits: number; high: number } | null>(null);
  if (it && !framed) setFramed({ fits: it.fits, high: it.high });
  if (!it && framed) setFramed(null);
  const away = useMemo(() => {
    if (!body || !framed) return 1;
    const top = Math.max(...body.corners.map(([, , z]) => z));
    const foot = Math.max(...body.foot.map(([x, y]) => Math.hypot(x, y)));
    return Math.max(1.2, Math.min(1.6, (top + foot) / framed.fits), (1.2 * (top - framed.high / 2)) / framed.fits);
  }, [body, framed]);

  return {
    open,
    room: open ? { ...room, bottom: room.bottom + 3 * size("--tool") } : room,
    moved: open ? { piece, away, onTake: (event) => does.current?.take(event) } : null,
    scene: body && table && pose && it ? (
      <Scene
        pieceRef={piece} drawn={it.drawn} pose={pose} body={body} ground={ground} table={table} things={things} doesRef={does} onLies={setLies}
        onPushed={(share, towards) => {
          keep(PUSHED, true);
          change({ push: { share, towards } });
        }}
        shows={toShow && !chosen.push && (brought !== undefined || here !== null)} onShown={() => setToShow(false)}
      />
    ) : null,
    card: body && push ? (
      <Card
        says={result(push, body, things)}
        help={helps(push, body, things)}
        weighs={weighs}
        offers={here ? KINDS.filter((kind) => here.things[kind] || (kind === "phone" && here.phoneWay >= 0)) : []}
        on={on}
        onThing={(kind) => change({ on: kind, ...(kind === "phone" && !here?.things.phone ? { way: here!.phoneWay, push: null } : {}) })}
        onTurn={!brought && it!.ways.length > 1 ? () => change({ way: (way + 1) % it!.ways.length, push: null }) : undefined}
        lies={push.answer.alone ? "home" : lies}
        fresh={!chosen.push}
        onUp={() => does.current?.standUp()}
        onAsk={onAsk}
        onDone={close}
      />
    ) : null,
    button: (
      <button ref={opener} type="button" className="text-button with-sign" disabled={rests} data-hint="See if it tips over" data-more="The arrow keys push it, too" onClick={() => { parts?.close(); setChosen(FRESH); setLies("home"); setToShow(kept(PUSHED) !== true); setWanted(built?.kind ?? null); }}>
        <Icon name="push" /> Push it
      </button>
    ),
  };
}

const turnedBy = (pose: Standing, angle: number): Standing => new Matrix4().makeRotationZ(angle).multiply(pose);
