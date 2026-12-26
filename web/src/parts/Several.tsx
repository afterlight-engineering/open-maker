import { useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef, type ComponentType, type ReactNode, type Ref, type RefObject } from "react";
import { AdditiveBlending, DataTexture, GreaterDepth, LessEqualDepth, Matrix4, RGBAFormat, Vector3, type Group, type Intersection, type Material, type Mesh, type Raycaster } from "three";
import type { AreaSelection } from "../api/types";
import type { Paint } from "../filaments/look";
import type { PartGeometry } from "../viewer/geometry";
import { LAMP_LIGHT } from "../viewer/glow";
import { approach, easeInOut, useReducedMotion } from "../viewer/motion";
import { eachOf, nearest } from "./each";
import { beginnings, lifted, posesOf, shade, spreadOf, type Relief } from "./pose";
import { together, type Spread } from "./spread";
import type { Parts } from "./useParts";

/** What draws a design in one piece draws each part, too. */
export interface ShapeProps {
  geometry: PartGeometry;
  surface: Ref<Mesh>;
  colour: Paint;
  cut: { axis: "x" | "y" | "z"; at: number } | null;
  dimmed: boolean;
  dark: boolean;
  /** Lit from behind, as this lithophane is with the lamp on. */
  glow?: Relief | null;
}

interface SeveralProps extends ShapeProps {
  parts: Parts;
  shape: ComponentType<ShapeProps>;
  spreadRef: RefObject<Spread>;
  area: AreaSelection | null;
  /** The chosen spot. It goes with its part. */
  spot: ReactNode;
  /** "Light it": each part that is a lithophane glows, and a lamp shines inside. */
  glows?: boolean;
}

const OPENS_SECONDS = 0.7;

/** The parts, each where the slider and the lid have it. `geometry` is the whole design, put together. Draws only while something moves. */
export function Several({ geometry, parts, colour, cut, dimmed, dark, surface, spreadRef, area, shape, spot, glows = false }: SeveralProps) {
  const { list, about, hidden, lit, light, walk } = parts;
  const invalidate = useThree((state) => state.invalidate);
  const still = useReducedMotion();
  const each = eachOf(geometry);
  const placesRef = useRef<Place[]>([]);
  const posesRef = useRef<Matrix4[]>([]);
  const shown = useRef({ apart: parts.apart, open: list.map((_, at) => Number(parts.open.has(at))), bent: list.map((_, at) => parts.bent[at] ?? 0) });
  const withSpot = useMemo(() => (area ? nearest(geometry, area) : -1), [area, geometry]);

  // A new target, or a new mesh: the next picture begins to go there.
  const asked = useRef(true);
  useEffect(() => {
    asked.current = true;
    invalidate();
  }, [invalidate, parts.apart, parts.open, parts.bent, about, geometry, hidden, walk]);
  useEffect(() => walk?.listen(() => { asked.current = true; invalidate(); }), [walk, invalidate]);

  useFrame((_, delta) => {
    if (!asked.current) return;
    const now = shown.current;
    const boxes = each.map((one) => one.own);
    const stand = (poses: Matrix4[], { far, shift, faces }: Spread, there?: boolean[]) => {
      posesRef.current = poses;
      for (const { at, group } of placesRef.current) put(group, poses[at]!, there?.[at]);
      spreadRef.current = { far, shift: new Vector3(shift.x, shift.z, -shift.y), faces: faces ? new Vector3(faces.x, faces.z, -faces.y) : null };
    };
    if (walk) {
      const { poses, there, ...spread } = walk.stand(boxes, geometry.box);
      now.bent = list.map(() => 0); // afterwards they bend again, softly
      asked.current = false;
      return stand(poses, spread, there);
    }
    const step = Math.min(delta, 0.05);
    const follows = (from: number, to: number, near: number) => (still || Math.abs(to - from) < near ? to : from + (to - from) * (1 - Math.exp(-step * 16))); // softly
    now.apart = follows(now.apart, parts.apart, 0.002);
    now.bent = list.map((_, at): number => follows(now.bent[at] ?? 0, parts.bent[at] ?? 0, 0.1));
    now.open = list.map((_, at): number => (still ? Number(parts.open.has(at)) : approach(now.open[at] ?? 0, Number(parts.open.has(at)), step, OPENS_SECONDS)));
    const there = posesOf(geometry.parts, about?.parts, now.apart, now.open.map(easeInOut), now.bent);
    const poses = now.apart > 0 ? lifted(boxes, there, geometry.box.min.z) : there;
    stand(poses, spreadOf(boxes, poses, geometry.box));
    asked.current = now.apart !== parts.apart || now.open.some((open, at) => open !== Number(parts.open.has(at))) || now.bent.some((bent, at) => bent !== (parts.bent[at] ?? 0));
    invalidate(); // once more at the end, for the eye that follows
  });

  // The next design begins together.
  useEffect(() => () => { spreadRef.current = together(); invalidate(); }, [invalidate, spreadRef]);

  // Whoever looks for a spot asks this one mesh, and gets an answer from the parts where they are now.
  const ask = (raycaster: Raycaster, found: Intersection[]) => placesRef.current.forEach(({ mesh }) => mesh.raycast(raycaster, found));
  const begins = beginnings(geometry.parts);
  // In one colour each part has a shade of it, to tell them apart. With colours of their own they are shown as they will be.
  const its = (at: number): Paint => (colour.parts ? { ...(colour.parts[list[at]!.name] ?? colour), parts: colour.parts } : { ...colour, hexes: colour.hexes.map((hex) => shade(hex, at)) });
  const shownParts = () => placesRef.current.map(({ mesh }) => mesh);
  const partAt = (triangle: number) => {
    const whose = begins.findLastIndex((from) => from <= triangle);
    return placesRef.current.find(({ at }) => at === whose)?.mesh ?? null;
  };

  return (
    <group scale={geometry.stretch as [number, number, number]}>
      <mesh ref={surface} geometry={geometry.surface} raycast={ask} userData={{ partAt, parts: shownParts }}>
        <meshBasicMaterial visible={false} />
        {each.map((one, at) => (hidden.has(at) ? null : (
          <OnePart key={at} at={at} placesRef={placesRef} posesRef={posesRef} shape={shape} geometry={one} colour={its(at)} cut={cut} dimmed={dimmed || (lit !== null && lit !== at)} dark={dark} lit={lit === at} onLight={light} glow={glows ? geometry.parts[at]?.relief ?? null : null}>
            {withSpot === at ? spot : null}
          </OnePart>
        )))}
      </mesh>
    </group>
  );
}

function put(group: Group, pose: Matrix4, there = true) {
  group.visible = there;
  group.matrix.copy(pose);
  group.matrixWorldNeedsUpdate = true;
}

interface Place {
  at: number;
  group: Group;
  mesh: Mesh;
}

interface OnePartProps extends Omit<ShapeProps, "surface"> {
  at: number;
  placesRef: RefObject<Place[]>;
  posesRef: RefObject<Matrix4[]>;
  shape: ComponentType<ShapeProps>;
  lit: boolean;
  onLight: (at: number | null) => void;
  children: ReactNode;
}

function OnePart({ at, placesRef, posesRef, shape: Shape, lit, onLight, children, ...looks }: OnePartProps) {
  const group = useRef<Group>(null);
  const mesh = useRef<Mesh>(null);
  useLayoutEffect(() => {
    if (!group.current || !mesh.current) return;
    const place = { at, group: group.current, mesh: mesh.current };
    placesRef.current = [...placesRef.current, place];
    const pose = posesRef.current[at];
    if (pose) put(place.group, pose); // one that was hidden comes back to where the others are
    return () => void (placesRef.current = placesRef.current.filter((one) => one !== place));
  }, [at, placesRef, posesRef]);

  const press = (event: ThreeEvent<MouseEvent>) => {
    if (event.delta > 4 || looks.cut) return; // the design was turned, or a press puts the cut there
    const first = event.intersections.find(({ object, point }) => (object as Mesh).isMesh && !isCut(object as Mesh, point));
    if (first?.object !== event.object) return; // another part is in front, or this place is cut away
    event.stopPropagation();
    onLight(at);
  };
  return (
    <group ref={group} matrixAutoUpdate={false} onClick={press} onPointerMissed={() => lit && onLight(null)}>
      <Shape {...looks} surface={mesh} />
      {looks.glow ? <Lamp relief={looks.glow} /> : null}
      {lit ? <Light on={looks.geometry} much={looks.dark ? 0.1 : 0.2} /> : null}
      {lit ? <Light on={looks.geometry} much={looks.dark ? 0.05 : 0.09} behind /> : null}
      {children}
    </group>
  );
}

/**
 * The lamp inside a lithophane: in the middle of its height, where the light of the panel is (`open_maker/relief.py`). It lights the
 * inside of what holds it. What comes through the panel lights the table in front of it and the lamp round it, and glows faintly around it: a wide soft haze, and one close round the panel, no more than a photo of our lamp shows.
 */
function Lamp({ relief }: { relief: Relief }) {
  const { reach, middle, front, glow } = lampOf(relief);
  return (
    <>
      <pointLight position={[0, 0, middle]} color={LAMP_LIGHT} intensity={2.4} distance={reach} decay={0} />
      <pointLight position={[0, -front - relief.height * 0.4, middle]} color={LAMP_LIGHT} intensity={GLOWS_OUT} distance={reach * 1.4} decay={0.4} />
      {[glow, glow * 0.45].map((wide, at) => (
        <sprite key={at} position={[0, -front - 1, middle]} scale={[wide, wide, 1]} raycast={nothing} renderOrder={4}>
          <spriteMaterial map={halo()} color={LAMP_LIGHT} transparent opacity={at ? 0.1 : 0.14} blending={AdditiveBlending} depthWrite={false} toneMapped={false} />
        </sprite>
      ))}
    </>
  );
}

/** How bright the light is that comes out through the panel, on what stands in front of it. */
const GLOWS_OUT = 2;

/** Where the lamp of a lithophane is: how far its light reaches, the middle of its height, its front, and how wide its glow is. */
export function lampOf(relief: Relief) {
  const curved = relief.style === "curved";
  const across = curved ? 2 * (relief.inner_radius ?? 0) * Math.sin(((relief.arc ?? 90) * Math.PI) / 360) : relief.width ?? relief.height;
  return {
    reach: Math.max(relief.height, relief.inner_radius ?? relief.width ?? 0) * 3,
    middle: (relief.z ?? 0) + relief.height / 2,
    front: (curved ? relief.inner_radius ?? 0 : relief.distance ?? 0) + (relief.thick ?? 3),
    glow: Math.max(across, relief.height) * 2.6,
  };
}

let haloTexture: DataTexture | null = null;
/** A soft round glow, brightest in the middle: drawn over the lit panel, it is what a camera sees around a lamp in the dark. */
function halo(): DataTexture {
  if (haloTexture) return haloTexture;
  const side = 64;
  const data = new Uint8Array(side * side * 4);
  for (let y = 0; y < side; y++)
    for (let x = 0; x < side; x++) {
      const far = Math.min(1, Math.hypot(x - side / 2 + 0.5, y - side / 2 + 0.5) / (side / 2));
      const at = (y * side + x) * 4;
      data.set([255, 255, 255, Math.round(255 * Math.pow(1 - far, 1.5))], at);
    }
  haloTexture = new DataTexture(data, side, side, RGBAFormat);
  haloTexture.needsUpdate = true;
  return haloTexture;
}

/** Warm light on a part. `behind` is what shines through where others cover it. */
function Light({ on, much, behind = false }: { on: PartGeometry; much: number; behind?: boolean }) {
  return (
    <mesh geometry={on.surface} raycast={nothing} renderOrder={behind ? 3 : 2}>
      <meshBasicMaterial color="#ffd27a" transparent opacity={much} blending={AdditiveBlending} depthWrite={false} depthFunc={behind ? GreaterDepth : LessEqualDepth} polygonOffset={!behind} polygonOffsetFactor={-1} polygonOffsetUnits={-1} />
    </mesh>
  );
}

const nothing = () => {};

const isCut = (mesh: Mesh, point: Vector3) => ((mesh.material as Material).clippingPlanes ?? []).some((plane) => plane.distanceToPoint(point) < 0);
