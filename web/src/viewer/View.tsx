import { ContactShadows, Grid, Html, Line, OrbitControls, Outlines } from "@react-three/drei";
import { applyProps, Canvas, useFrame, useStore, useThree } from "@react-three/fiber";
import { memo, useEffect, useMemo, useRef, type ReactNode, type RefObject } from "react";
import { Color, CustomBlending, DoubleSide, FrontSide, type Material, type Mesh, OneFactor, OneMinusSrcAlphaFactor, type PerspectiveCamera, SrcAlphaFactor, Vector3 } from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import type { AreaSelection, BuiltRevision } from "../api/types";
import { lit } from "../filaments/lit";
import { useMaterial, type Paint } from "../filaments/look";
import { number } from "../lib/words";
import { ContactShade } from "./ContactShade";
import { SHADE } from "../atwork/arrival";
import { AtWork } from "../atwork/AtWork";
import { percentOf } from "../byhand/edits";
import { asItStands, follow, Several, together, type Parts, type ShapeProps, type Spread } from "../parts";
import { useDark } from "../start/look";
import { useScene } from "../themes/on";
import type { Moved } from "../tryit";
import { AreaBox } from "./AreaProbe";
import { CutAway, CutHandle, SeesAll } from "./Cut";
import { planeOf, type CutThrough } from "./cutting";
import { Held } from "./Held";
import type { PlateOverview } from "../printing/usePlates";
import { PlateGrid, plateGrid } from "./PlateGrid";
import { BuildPlate, PlateEdge } from "./Plate";
import { Turned } from "./Turned";
import type { useMovingGeometry } from "../live/useMovingGeometry";
import { sizeOf, type PartGeometry } from "./geometry";
import { countSurface, plainRow, rowPart, stationary } from "./countSurface";
import { dense } from "../live/live";
import { useDragResolution } from "./useDragResolution";
import { DragPlan, useDragPlan, useDragSurface } from "./useDragSurface";
import { seenBy } from "./eye";
import { easeOutQuint, useReducedMotion } from "./motion";

export type From = "corner" | "front" | "side" | "top";

/** How much of each edge is covered by what floats there. The design is framed in what is left. */
export interface Room {
  left: number;
  right: number;
  top: number;
  bottom: number;
  /** So much of the left is only covered for a moment, by a card that somebody opened. */
  briefly?: number;
  /** The same for the bottom: on a phone, the sheet or what stays below the design. Whatever its height becomes, the design is as large as it fits over it. */
  sheet?: number;
  /** Only on a phone: where its sheet comes from, which says how it is held. */
  held?: string;
}

export interface ViewProps {
  built: BuiltRevision | null;
  drawing: ReturnType<typeof useMovingGeometry>;
  colour: Paint;
  room: Room;
  plate?: readonly number[];
  overview?: PlateOverview | null;
  sliced?: boolean;
  sliceHeight?: number;
  /** Each new `turn` looks at the design from there again. */
  look: { from: From; turn: number };
  sizes: boolean;
  cut: CutThrough | null;
  onCut: (cut: CutThrough) => void;
  /** Somebody turned it or went nearer. */
  onTurned: () => void;
  dimmed: boolean;
  area: AreaSelection | null;
  surface: RefObject<Mesh | null>;
  canvas: RefObject<HTMLCanvasElement | null>;
  /** While a spot is being chosen, a drag draws a box and does not turn the design. */
  choosing: boolean;
  /** When the design is in several parts: which of them are shown, and where. */
  parts?: Parts | null;
  /** Present while a hand may push the design (tryit): what moves it, and how far one stands back for it. */
  moved?: Moved | null;
  /** Whatever else has to live inside the picture. */
  children?: ReactNode;
}

const EYES: Record<From, Vector3> = {
  corner: new Vector3(0.62, 0.62, 1).normalize(),
  front: new Vector3(0, 0.12, 1).normalize(),
  side: new Vector3(1, 0.12, 0).normalize(),
  top: new Vector3(0, 1, 0.001).normalize(),
};
const BED_EYE = new Vector3(0.68, 1.1, 1).normalize();
const FLY_SECONDS = 0.45;
const FIELD = 30;
const STEP = 1.3;

/** Whether some of the design, as it stands, lies outside of what is free. A few hundred of its corners tell that well enough. */
function leaves({ surface, offset, stretch }: PartGeometry, camera: PerspectiveCamera, { width, height }: { width: number; height: number }, room: Room): boolean {
  const corners = surface.getAttribute("position");
  const [x, y, z] = stretch as [number, number, number];
  camera.updateMatrixWorld();
  for (let at = 0; at < corners.count; at += Math.ceil(corners.count / 600)) {
    const seen = new Vector3(corners.getX(at) * x + offset.x, corners.getZ(at) * z + offset.z, -corners.getY(at) * y - offset.y).project(camera);
    const [across, down] = [((seen.x + 1) / 2) * width, ((1 - seen.y) / 2) * height];
    if (across < room.left || across > width - room.right || down < room.top || down > height - room.bottom) return true;
  }
  return false;
}

/** Puts the design in the middle of what is free, from where it was asked for. Draws only while it moves. */
function Camera({ of, geometry, plate, sliceHeight, room, look, still, stands, spread, percent, reach }: { of: string; geometry: PartGeometry | null; plate: ViewProps["plate"]; sliceHeight: number; room: Room; look: ViewProps["look"]; still: boolean; stands: number; spread: RefObject<Spread>; percent: number; reach: number }) {
  const { camera, controls, size, invalidate } = useThree();
  const store = useStore();
  const flight = useRef<{ from: [Vector3, Vector3]; to: [Vector3, Vector3]; t: number } | null>(null);
  const key = `${look.from}|${look.turn}|${geometry ? of : "none"}|${plate?.slice(0, 2) ?? ""}|${sliceHeight}|${room.held ? `${room.held} ${size.width > size.height}` : ""}`; // another design is looked at anew, and so is one on a phone that was turned, once the picture has its new shape
  const shown = useRef("");
  const offset = useRef<{ x: number; y: number } | null>(null);
  const stepped = useRef(1);
  const looked = useRef(percent); // how large all of it was when the design was framed
  const judged = useRef(percent); // each size is judged once, so that whoever goes nearer afterwards stays there
  const seen = useRef(together()); // how far apart the parts of the design are, as the camera knows it
  const fits = (left: number, bottom = room.bottom) => Math.min(Math.max(0.3, (size.width - left - room.right) / size.width) * (size.width / size.height), Math.max(0.3, (size.height - room.top - bottom) / size.height));
  const free = fits(room.left);
  // The lines of the sizes stand around the design, and a card that is open for a moment takes room beside it. So one takes a step back, and the same step forward again.
  const back = stands * (room.briefly || room.sheet ? fits(room.left - (room.briefly ?? 0), room.bottom - (room.sheet ?? 0)) / free : 1);

  useEffect(() => {
    const eye = camera as PerspectiveCamera;
    // The picture is moved so that its middle lies in the middle of what is free.
    const to = { x: (room.right - room.left) / 2, y: (room.bottom - room.top) / 2 };
    const place = ({ width, height }: { width: number; height: number }) => {
      const { x, y } = offset.current ?? to;
      eye.setViewOffset(width, height, x, y, width, height);
    };
    // A panel was drawn wider, folded or opened: the design glides to its new middle.
    const from = offset.current ?? to;
    const far = Math.hypot(to.x - from.x, to.y - from.y);
    const began = performance.now();
    let frame = 0;
    const glide = (time: number) => {
      const t = still || far < 1 ? 1 : Math.min(1, Math.max(0, (time - began) / 260));
      const eased = easeOutQuint(t);
      offset.current = { x: from.x + (to.x - from.x) * eased, y: from.y + (to.y - from.y) * eased };
      place(store.getState().size);
      invalidate();
      if (t < 1) frame = window.requestAnimationFrame(glide);
    };
    glide(began);
    // With a new size the picture is empty until it is drawn. Drawn at once, nobody sees that.
    const stop = store.subscribe((now, before) => {
      if (now.size.width === before.size.width && now.size.height === before.size.height) return;
      place(now.size);
      now.gl.render(now.scene, now.camera);
    });
    return () => {
      window.cancelAnimationFrame(frame);
      stop();
    };
  }, [camera, store, still, room.left, room.right, room.top, room.bottom, invalidate]);

  useEffect(() => {
    const eye = camera as PerspectiveCamera;
    const far = Math.max(6000, reach * 20); // something metres long is seen to its end, too
    Object.assign(eye, { far, near: far / 6000 }).updateProjectionMatrix();
    invalidate();
  }, [camera, invalidate, reach, plate]);

  useEffect(() => seenBy(() => {
    const orbit = controls as unknown as OrbitControlsImpl | null;
    return orbit && offset.current ? { position: camera.position.clone(), target: orbit.target.clone(), field: (camera as PerspectiveCamera).fov, aside: { ...offset.current } } : null;
  }), [camera, controls]);

  useEffect(() => {
    const orbit = controls as unknown as OrbitControlsImpl | null;
    if (!orbit || shown.current === key) return;
    const first = shown.current === "";
    shown.current = key;
    const sides = geometry ? sizeOf(geometry.box) : new Vector3(0, 0, sliceHeight);
    if (plate) sides.max(new Vector3(plate[0], plate[1], 0));
    else if (!geometry) sides.set(80, 80, 60);
    const radius = Math.max(sides.length() / 2, 8);
    stepped.current = back;
    looked.current = judged.current = percent;
    const away = (radius * (room.held === "below" ? 1 : 1.12)) / (Math.tan((FIELD * Math.PI) / 360) * free) * stands * seen.current.far;
    const target = new Vector3(0, sides.z / 2, 0).add(seen.current.shift);
    const direction = plate && look.from === "corner" ? BED_EYE : EYES[look.from];
    flight.current = { from: [orbit.target.clone(), camera.position.clone()], to: [target, target.clone().addScaledVector(direction, away)], t: still || first ? 1 : 0 };
    invalidate();
  }, [back, camera, controls, free, geometry, invalidate, key, look.from, percent, plate, room.held, sliceHeight, stands, still]);

  useEffect(() => {
    const orbit = controls as unknown as OrbitControlsImpl | null;
    if (!orbit || !geometry) return;
    // Made larger or smaller as a whole, the design is seen to grow. Only when it leaves the picture or gets lost in it, the eye goes along.
    const grew = percent / looked.current;
    const along = judged.current !== percent && (grew < 0.5 || (grew > 1 && leaves(geometry, camera as PerspectiveCamera, size, room))) ? grew : 1;
    judged.current = percent;
    if (stepped.current === back && along === 1) return;
    if (along !== 1) looked.current = percent;
    const step = back / stepped.current;
    stepped.current = back;
    const target = (flight.current?.to[0] ?? orbit.target).clone().multiplyScalar(along);
    const from = (flight.current?.to[1] ?? camera.position).clone().multiplyScalar(along);
    flight.current = { from: [orbit.target.clone(), camera.position.clone()], to: [target, target.clone().addScaledVector(from.sub(target), step)], t: still ? 1 : 0 };
    invalidate();
  }, [back, camera, controls, geometry, invalidate, percent, room, size, still]);

  useFrame((_, delta) => {
    const orbit = controls as unknown as OrbitControlsImpl | null;
    const going = flight.current;
    if (orbit && follow(seen, spread.current, [[orbit.target, camera.position], ...(going ? [going.from, going.to] : [])])) orbit.update();
    if (!orbit) return;
    // Resolve the plate, contact shadow and plastic separately even when zoomed out.
    if (plate) {
      const near = Math.max(1, camera.position.distanceTo(orbit.target) / 20);
      if (near !== camera.near) {
        applyProps(camera, { near });
        camera.updateProjectionMatrix();
      }
    }
    if (!going) return;
    going.t = Math.min(1, going.t + Math.min(delta, 0.05) / FLY_SECONDS);
    const eased = going.t >= 1 ? 1 : easeOutQuint(going.t);
    orbit.target.lerpVectors(going.from[0], going.to[0], eased);
    camera.position.lerpVectors(going.from[1], going.to[1], eased);
    orbit.update();
    if (going.t >= 1) flight.current = null;
    invalidate();
  });
  return null;
}

export function Shape({ geometry, surface, colour, cut, dimmed, dark, selected }: ShapeProps) {
  const scene = useScene(dark);
  const { key, ...material } = useMaterial(colour, geometry, dimmed);
  const displayed = useDragSurface(geometry, !cut && !dimmed && colour.hexes.length === 1 && !material.transparent);
  const planes = useMemo(() => (cut ? [planeOf(cut, geometry)] : []), [cut, geometry]);
  const { invalidate } = useThree();
  useEffect(() => invalidate(), [geometry, invalidate]); // the corners may have moved without anything new being there
  const deep = new Color(colour.hexes[0]).getHSL({ h: 0, s: 0, l: 0 }).l < 0.34; // a dark plastic: at night its edges are drawn light
  return (
    <group scale={geometry.stretch as [number, number, number]}>
      {/* Arrival raises the inner group. Its last frame must never overwrite the slider scale. */}
      <group>
        <mesh ref={surface} geometry={displayed} castShadow>
          <meshStandardMaterial key={key} {...material} side={planes.length ? FrontSide : DoubleSide} clippingPlanes={planes} polygonOffset={surface !== null} polygonOffsetFactor={1} polygonOffsetUnits={1} />
          {selected && <Outlines angle={0} thickness={2} color={dark ? "#91abff" : "#315af4"} toneMapped={false} clippingPlanes={planes} />}
        </mesh>
        {planes[0] ? <CutAway geometry={geometry} plane={planes[0]} colour={lit(colour.hexes[0]!)} several={colour.parts !== undefined} /> : null}
        <lineSegments geometry={geometry.edges}>
          <lineBasicMaterial color={dark && deep ? scene.edge : "#232321"} transparent opacity={dimmed ? 0.12 : dark && deep ? 0.4 : 0.28} clippingPlanes={planes} />
        </lineSegments>
      </group>
    </group>
  );
}

/** A temporary row can remain visible while the exact build finishes. */
function CountRow({ geometry, colour, surface, dark, light }: Pick<ShapeProps, "geometry" | "colour" | "surface" | "dark"> & Pick<Parts, "light">) {
  const hex = colour.hexes[0]!;
  const row = useMemo(() => countSurface(geometry, hex), [geometry, hex]);
  useEffect(() => () => row.dispose(), [row]);
  const { roughness, metalness } = useMaterial(colour, geometry, false);
  const paleEdge = dark && new Color(hex).getHSL({ h: 0, s: 0, l: 0 }).l < 0.34;
  const scene = useScene(dark);
  return (
    <group scale={geometry.stretch as [number, number, number]}>
      <mesh ref={surface} geometry={row} onClick={(event) => {
        if (event.delta > 4) return;
        const at = rowPart(geometry.parts, event.faceIndex);
        if (at === null) return;
        event.stopPropagation();
        light(at);
      }}>
        <meshStandardMaterial vertexColors roughness={roughness} metalness={metalness} side={DoubleSide} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1} />
      </mesh>
      <lineSegments geometry={geometry.edges}>
        <lineBasicMaterial color={paleEdge ? scene.edge : "#232321"} transparent opacity={paleEdge ? 0.4 : 0.28} />
      </lineSegments>
    </group>
  );
}

function SizeLines({ geometry, colour }: { geometry: PartGeometry; colour: string }) {
  const { min, max } = geometry.box;
  const gap = Math.max(max.x - min.x, max.y - min.y) * 0.1 + 3;
  const front = min.y - gap;
  const right = max.x + gap;
  const lines: { from: [number, number, number]; to: [number, number, number]; says: string }[] = [
    { from: [min.x, front, min.z], to: [max.x, front, min.z], says: number(Number((max.x - min.x).toFixed(1))) },
    { from: [right, min.y, min.z], to: [right, max.y, min.z], says: number(Number((max.y - min.y).toFixed(1))) },
    { from: [min.x - gap, front, min.z], to: [min.x - gap, front, max.z], says: number(Number((max.z - min.z).toFixed(1))) },
  ];
  return (
    <>
      {lines.map(({ from, to, says }) => (
        <group key={from.join()}>
          <Line points={[from, to]} color={colour} lineWidth={1.2} transparent opacity={0.6} />
          <Html position={[(from[0] + to[0]) / 2, (from[1] + to[1]) / 2, (from[2] + to[2]) / 2]} center zIndexRange={[3, 0]} className="size-mark">
            {says} mm
          </Html>
        </group>
      ))}
    </>
  );
}

/** At night the lamp lights the ground around a design. Mixed with a little noise, so that no rings show. */
function Pool({ colour, reach }: { colour: string; reach: number }) {
  const uniforms = useMemo(() => ({ uColour: { value: new Color(colour) } }), [colour]);
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.4, 0]} renderOrder={-2}>
      <planeGeometry args={[reach * 11, reach * 11]} />
      <shaderMaterial blending={CustomBlending} blendSrc={SrcAlphaFactor} blendDst={OneMinusSrcAlphaFactor} blendSrcAlpha={OneFactor} blendDstAlpha={OneMinusSrcAlphaFactor} depthWrite={false} uniforms={uniforms}
        vertexShader="varying vec2 vAt; void main() { vAt = uv * 2. - 1.; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }"
        fragmentShader={`uniform vec3 uColour; varying vec2 vAt;
          float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
          void main() {
            float far = length(vAt);
            float lit = pow(max(0., 1. - far), 1.7) * 0.95 + (grain(gl_FragCoord.xy) - 0.5) * 0.02;
            gl_FragColor = vec4(uColour, clamp(lit, 0., 1.) * step(far, 1.));
            #include <colorspace_fragment>
          }`} />
    </mesh>
  );
}

/**
 * The ground is drawn before everything that stands on it, so no line of it can ever show on a piece. three.js draws all that is
 * transparent last, so to it the grid is solid, and it blends by itself. It lies under the shadow too, which would leave its lines out.
 */
const under = (grid: Mesh | null) => {
  if (!grid) return;
  grid.renderOrder = -1;
  Object.assign(grid.material as Material, {
    depthWrite: false, transparent: false, blending: CustomBlending,
    blendSrc: SrcAlphaFactor, blendDst: OneMinusSrcAlphaFactor, blendSrcAlpha: OneFactor, blendDstAlpha: OneMinusSrcAlphaFactor,
  });
};

/** Its shadow, made from the whole design, and again for each shape that a slider gives it. Not with each word of the chat: a new design may be rising just then. */
const Shade = memo(function Shade({ dark, colour, reach, moves, held, slow }: { held: boolean; slow: boolean; of: PartGeometry; dark: boolean; colour: string; reach: number; moves: boolean }) {
  return <ContactShade held={held} slow={slow} frames={moves ? Infinity : 1} position={[0, -0.1, 0]} opacity={dark ? 0.6 : 0.34} scale={reach * 5} blur={2.2} color={colour} far={Math.max(10, reach)} />;
});

export function View({ built, drawing, colour, room, plate, overview, sliced = false, sliceHeight = 0, look, sizes, cut, onCut, onTurned, dimmed, area, surface, canvas, choosing, parts = null, moved = null, children }: ViewProps) {
  const { own, geometry, adjusting, denseDragging, larger } = drawing;
  const held = drawing.previewing;
  // Keep the same drawing path over a known count and its adjacent estimates.
  // Remounting a separate component per part at those values causes hitches.
  const counts = Boolean(built?.of && built.mesh.parts?.length && Object.values(built.of.schema).some((s) => s.kind === "count"));
  const { resolution, slow } = useDragResolution(held, denseDragging, (built?.mesh.parts?.length ?? 0) > 1 || counts);
  // Avoid rebuilding per-part views twice on release. Restore them when the exact drawing arrives.
  const row = held && counts && geometry && parts && !dimmed && !sizes && !cut && !choosing && !area && !moved &&
    geometry.parts.length === parts.list.length && plainRow(parts, colour) && stationary(geometry);
  const complete = !geometry?.parts.length || geometry.parts.length === parts?.list.length;
  const editable = complete && built?.of && dense(built.of);
  const drag = useDragPlan(editable ? geometry?.mesh : undefined, denseDragging && !cut && !choosing && !area && !moved);
  const still = useReducedMotion();
  const dark = useDark();
  const scene = useScene(dark);
  const sides = own ? sizeOf(own.box) : null;
  const reach = sides ? Math.max((sides.length() / 2) * larger, 8) : 50;
  // A multipart assembly is not the arrangement on the build plate.
  const grid = useMemo(() => overview ? plateGrid(overview) : undefined, [overview]);
  const bed = grid?.size ?? (sliced || (geometry && !geometry.parts.length && !moved) ? plate : undefined);
  const onPlate = sliced || !!grid;
  const orbitRadius = bed ? Math.max(reach, Math.hypot(bed[0]!, bed[1]!, sliceHeight) / 2) : reach;
  const over = bed && sides && (sides.x * larger > bed[0]! + 0.01 || sides.y * larger > bed[1]! + 0.01);
  const spread = useRef(together());
  const fixed = useRef(together());
  const spot = area && !area.feature ? <AreaBox area={area} color={scene.measure} /> : null;
  return (
    <Held>
      <Canvas ref={canvas} className="canvas" frameloop="demand" dpr={resolution} gl={{ antialias: true, localClippingEnabled: true, preserveDrawingBuffer: true, alpha: true }} camera={{ fov: FIELD, near: 1, far: 6000, position: [150, 150, 240] }} aria-hidden="true">
        <hemisphereLight args={dark ? ["#ffffff", "#7f8aa8", 1.7] : ["#ffffff", "#b9b09a", 1.5]} />
        {/* at night two lights from behind draw a rim around the piece, so that dark plastic doesn't sink into the ground */}
        {dark ? <><directionalLight position={[-90, 14, -120]} intensity={1.7} color={scene.cool} /><directionalLight position={[130, 10, -70]} intensity={1.2} color={scene.warm} /></> : null}
        <directionalLight position={[60, 140, 90]} intensity={1.7} />
        <directionalLight position={[-90, 50, 40]} intensity={0.5} />
        <directionalLight position={[20, -120, 40]} intensity={0.5} />
        {!onPlate && geometry && built ? (
          <group ref={moved?.piece} rotation={[-Math.PI / 2, 0, 0]} onPointerDown={moved?.onTake}>
            <DragPlan.Provider value={drag}>
            <group position={[geometry.offset.x, geometry.offset.y, geometry.offset.z + 0.05]}>
              {row ? (
                <CountRow light={parts.light} geometry={geometry} colour={colour} surface={surface} dark={dark} />
              ) : parts && geometry.parts.length === parts.list.length ? (
                <Several key={built.kind} geometry={geometry} parts={parts} colour={colour} dimmed={dimmed} cut={cut} dark={dark} surface={surface} spreadRef={spread} larger={larger} area={area} spot={spot} shape={Shape} />
              ) : (
                <><Shape geometry={geometry} surface={surface} colour={colour} cut={cut} dimmed={dimmed} dark={dark} />{spot}</>
              )}
              {sizes && !parts?.moved && !moved ? <SizeLines geometry={geometry} colour={scene.measure} /> : null}
              {cut ? <CutHandle geometry={geometry} cut={cut} surface={surface} onCut={onCut} /> : null}
            </group>
            </DragPlan.Provider>
          </group>
        ) : null}
        {dark ? <Pool key={scene.pool} colour={scene.pool} reach={reach} /> : null}
        {/* it grows by its fading distance, so 2.2 is all that can be seen. Much more, and the graphics card draws its lines through the foot of a piece */}
        {overview && grid && geometry ? <PlateGrid grid={grid} overview={overview} geometry={geometry} colour={colour} dark={dark} shape={Shape} /> : bed ? <>
          <BuildPlate size={bed} />
          {!sliced && built ? <ContactShadows key={built.revision} name={SHADE}
            position={[0, 0.025, 0]} scale={Math.max(bed[0]!, bed[1]!)} far={Math.max(10, reach)}
            opacity={0.55} color="#100e0d" frames={1} resolution={512} blur={3} /> : null}
          {!sliced && over ? <PlateEdge size={bed} colour={scene.measure} /> : null}
        </> : <>
          <Grid ref={under} args={[2.2, 2.2]} position={[0, -0.2, 0]} cellSize={10} cellThickness={0.8} cellColor={scene.cell} sectionSize={50} sectionThickness={1.2} sectionColor={scene.section} fadeDistance={Math.max(300, reach * 9)} fadeStrength={1.5} infiniteGrid />
          {geometry && built ? <Shade held={held} slow={slow || denseDragging || counts} key={`${built.revision}${dark}`} of={geometry} colour={scene.shadow} dark={dark} reach={reach} moves={parts !== null || moved !== null} /> : null}
        </>}
        {children}
        {!onPlate && <AtWork geometry={own && asItStands(own)} surface={surface} dark={dark} colour={scene.measure} room={room} adjusting={adjusting} />}
        <SeesAll />
        <Turned onTurned={onTurned} />
        <OrbitControls makeDefault enabled={onPlate || !choosing} enableDamping={false} maxPolarAngle={bed ? Math.PI / 2 : Math.PI}
          minDistance={onPlate ? 12 : reach * 0.6} maxDistance={orbitRadius * 14} />
        <Camera of={built?.kind ?? ""} geometry={onPlate ? null : geometry} plate={bed} sliceHeight={grid?.height ?? sliceHeight} room={room} look={look} still={still} stands={onPlate ? 1 : moved?.away ?? (sizes ? STEP : 1)} spread={onPlate ? fixed : spread} percent={percentOf(built?.of?.edits) * larger} reach={orbitRadius} />
      </Canvas>
    </Held>
  );
}
