import { Html, Line } from "@react-three/drei";
import { useFrame, useStore, useThree } from "@react-three/fiber";
import { useEffect, useRef, useState, type RefObject } from "react";
import { BackSide, Color, DoubleSide, SRGBColorSpace, Vector3, type Group, type Mesh, type PerspectiveCamera, type Plane } from "three";
import { number } from "../lib/words";
import { along, deepOf, frameOf, movedTo, type CutThrough } from "./cutting";
import type { PartGeometry } from "./geometry";
import { pressedAt, screenOf } from "./pick";
import { DRAWN_OVER, useTint } from "./Pointer";

const PRESS = 5;

/**
 * The colour of a cut face: the plastic's own, flat, with some white in it, or some black when it is light already. In one colour it is clearly no part
 * of the outside. With `several` it stays nearer to its own, so that one sees which part it belongs to.
 */
export function insideOf(colour: string, several = false): Color {
  const { r, g, b } = new Color(colour).getRGB({ r: 0, g: 0, b: 0 }, SRGBColorSpace);
  const much = several ? 0.15 : 0.4;
  const white = (Math.max(r, g, b) + Math.min(r, g, b)) / 2 > 0.55 ? 0 : much;
  const [red, green, blue] = [r, g, b].map((one) => one * (1 - much) + white) as [number, number, number];
  return new Color().setRGB(red, green, blue, SRGBColorSpace);
}

/** The cut face, and what was taken away as a faint shadow of itself. */
export function CutAway({ geometry, plane, colour, several }: { geometry: PartGeometry; plane: Plane; colour: string; several: boolean }) {
  const away = [plane.clone().negate()];
  return (
    <>
      <mesh geometry={geometry.surface} layers={DRAWN_OVER}>
        <meshBasicMaterial color={insideOf(colour, several)} side={BackSide} clippingPlanes={[plane]} polygonOffset polygonOffsetFactor={2} polygonOffsetUnits={2} />
      </mesh>
      {/* first only how far away it is: so that one sees one skin of it, and not all that lies behind each other */}
      <mesh geometry={geometry.surface} layers={DRAWN_OVER} renderOrder={2}>
        <meshBasicMaterial colorWrite={false} side={DoubleSide} clippingPlanes={away} />
      </mesh>
      <mesh geometry={geometry.surface} layers={DRAWN_OVER} renderOrder={3}>
        <meshStandardMaterial color={colour} transparent opacity={0.16} depthWrite={false} side={DoubleSide} clippingPlanes={away} roughness={0.9} />
      </mesh>
      <lineSegments geometry={geometry.edges} layers={DRAWN_OVER} renderOrder={4}>
        <lineBasicMaterial color={colour} transparent opacity={0.35} depthWrite={false} clippingPlanes={away} />
      </lineSegments>
    </>
  );
}

/** An arrow that moves the cut, with how deep it is, and a frame that shows where. A press on the design puts the cut there. */
export function CutHandle({ geometry, cut, surface, onCut }: { geometry: PartGeometry; cut: CutThrough; surface: RefObject<Mesh | null>; onCut: (cut: CutThrough) => void }) {
  const colour = useTint("--cobalt");
  const place = useRef<Group>(null);
  const [held, setHeld] = useState(false);
  const { camera, gl, invalidate } = useThree();
  const store = useStore();
  const { box } = geometry;
  const { handle, corners } = frameOf(cut, box);
  const now = useRef({ cut, box, onCut });
  const grabbed = useRef(false);
  useEffect(() => {
    now.current = { cut, box, onCut };
    invalidate();
  });
  // As large as a finger, however far away it is.
  useFrame(() => {
    if (!place.current) return;
    const far = place.current.getWorldPosition(new Vector3()).distanceTo(camera.position);
    place.current.scale.setScalar((far * Math.tan(((camera as PerspectiveCamera).fov * Math.PI) / 360) * 2) / gl.domElement.clientHeight);
  });

  useEffect(() => {
    const canvas = gl.domElement;
    let from: [number, number] | null = null;
    const down = (event: PointerEvent) => void (from = event.button === 0 ? [event.clientX, event.clientY] : null);
    const up = (event: PointerEvent) => {
      if (grabbed.current) return void (grabbed.current = false);
      if (!from || !surface.current || Math.hypot(event.clientX - from[0], event.clientY - from[1]) > PRESS) return;
      const { left, top, width, height } = canvas.getBoundingClientRect();
      const point = pressedAt(camera, surface.current, event.clientX - left, event.clientY - top, width, height);
      const { cut, box, onCut } = now.current;
      if (point) onCut(movedTo(cut, box, surface.current.parent!.parent!.worldToLocal(point)[cut.axis])); // beside the stretching, in real millimetres
    };
    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointerup", up);
    return () => {
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointerup", up);
    };
  }, [camera, gl, surface]);

  const grab = (event: { stopPropagation: () => void; nativeEvent: PointerEvent }) => {
    event.stopPropagation();
    grabbed.current = true;
    const { clientX, clientY, pointerId } = event.nativeEvent;
    const { clientWidth: width, clientHeight: height } = gl.domElement;
    const world = place.current!.parent!.matrixWorld;
    const screen = screenOf(camera, world, width, height);
    const [x, y, far] = screen(handle);
    const way = new Vector3(cut.axis === "x" ? 1 : 0, cut.axis === "y" ? 1 : 0, cut.axis === "z" ? 1 : 0);
    const [nx, ny] = screen(handle.clone().add(way));
    const perMm = height / (2 * far * Math.tan(((camera as PerspectiveCamera).fov * Math.PI) / 360));
    const began = handle[cut.axis];
    const orbit = store.getState().controls as unknown as { enabled: boolean } | null;
    if (orbit) orbit.enabled = false;
    setHeld(true);
    const canvas = gl.domElement;
    canvas.setPointerCapture(pointerId);
    const go = (moved: PointerEvent) => now.current.onCut(movedTo(now.current.cut, now.current.box, began + along([moved.clientX - clientX, moved.clientY - clientY], [nx - x, ny - y], perMm)));
    const end = () => {
      canvas.removeEventListener("pointermove", go);
      canvas.removeEventListener("pointerup", end);
      canvas.removeEventListener("pointercancel", end);
      if (orbit) orbit.enabled = true;
      setHeld(false);
    };
    canvas.addEventListener("pointermove", go);
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
  };
  const cursor = (what: string) => () => void store.getState().gl.domElement.style.setProperty("cursor", what);
  useEffect(() => () => void gl.domElement.style.removeProperty("cursor"), [gl]);

  // Drawn along Y, and turned to where the cut goes.
  const turned: Record<CutThrough["axis"], [number, number, number]> = { x: [0, 0, -Math.PI / 2], y: [0, 0, 0], z: [Math.PI / 2, 0, 0] };
  return (
    <>
      <Line points={corners} color={colour} lineWidth={1.4} transparent opacity={0.55} layers={DRAWN_OVER} />
      <group ref={place} position={handle}>
        <group rotation={turned[cut.axis]}>
          {[1, -1].map((way) => (
            <mesh key={way} position={[0, way * 19, 0]} rotation={[way > 0 ? 0 : Math.PI, 0, 0]} renderOrder={12} layers={DRAWN_OVER}>
              <coneGeometry args={[8.5, 15, 24]} />
              <meshBasicMaterial color={colour} depthTest={false} transparent />
            </mesh>
          ))}
          <mesh renderOrder={12} layers={DRAWN_OVER}>
            <cylinderGeometry args={[2.6, 2.6, 26, 16]} />
            <meshBasicMaterial color={colour} depthTest={false} transparent />
          </mesh>
          {/* what one catches: more than one sees */}
          <mesh onPointerDown={grab} onPointerOver={cursor("grab")} onPointerOut={cursor("")} layers={DRAWN_OVER}>
            <cylinderGeometry args={[17, 17, 64, 12]} />
            <meshBasicMaterial transparent opacity={0} depthWrite={false} />
          </mesh>
        </group>
        <Html center zIndexRange={[3, 0]} className="size-mark cut-mark" style={{ translate: "0 -34px" }}>
          <span data-held={held || undefined}>{number(Number(deepOf(cut, box).toFixed(1)))} mm</span>
        </Html>
      </group>
    </>
  );
}

/** One sees what is drawn over the design and can take it. Its shadow on the ground knows nothing of it. */
export function SeesAll() {
  const { camera, raycaster, invalidate } = useThree();
  useEffect(() => {
    for (const one of [camera, raycaster]) one.layers.enable(DRAWN_OVER);
    invalidate();
  }, [camera, raycaster, invalidate]);
  return null;
}
