import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Plane, Raycaster, Vector2, Vector3, type Mesh } from "three";
import type { PartGeometry } from "../viewer/geometry";
import { useReducedMotion } from "../viewer/motion";
import { useDoing, useSeen } from "./doing";
import { screen } from "./ink";
import { Quiet } from "./Quiet";
import { LAYER, Workshop } from "./workshop";

interface AtWorkProps {
  adjusting?: boolean;
  geometry: PartGeometry | null;
  surface: RefObject<Mesh | null>;
  dark: boolean;
  /** The light on the bed, in the colour of the theme. */
  colour: string;
  /** What the panels take of the picture, in points. */
  room: { left: number; right: number; top: number; bottom: number };
}

const EMPTY = 71; // mm
/**
 * Coming soon: the lamp that sketches what the AI thinks about, with the print head beside it (workshop.ts). It isn't fine enough
 * yet, so for now there is only a quiet light on the bed (Quiet.tsx). `true` shows the lamp again.
 */
const LAMP: boolean = false;

/** Lives inside the 3D view while something is being made, and leaves by itself when it is over. */
export function AtWork(props: AtWorkProps) {
  const { doing } = useDoing();
  const seen = useSeen();
  const [here, setHere] = useState(false);
  if (seen && doing !== "nothing" && !here) setHere(true);
  if (!seen && here) setHere(false);
  if (!here || !seen) return null;
  const left = () => setHere(false);
  return LAMP ? <Scene {...props} onLeft={left} /> : <Quiet {...props} onLeft={left} />;
}

function Scene({ geometry, surface, dark, room, onLeft, adjusting = false }: Omit<AtWorkProps, "colour"> & { onLeft: () => void }) {
  const { doing, step, first } = useDoing();
  const { camera, gl, invalidate, size } = useThree();
  const workshop = useMemo(() => new Workshop(dark), [dark]);
  useEffect(() => camera.layers.enable(LAYER), [camera]);
  // The camera stands so that a sphere of EMPTY fits into the smaller side of what is free (Camera in View.tsx).
  const [wide, high] = [size.width - room.left - room.right, size.height - room.top - room.bottom];
  useEffect(() => workshop.fits((EMPTY * wide) / Math.max(1, Math.min(wide, high))), [high, wide, workshop]);
  const shown = useRef<PartGeometry | null | undefined>(undefined);
  const still = useReducedMotion() || adjusting;
  useEffect(() => {
    workshop.calm(still);
    invalidate();
  }, [invalidate, still, workshop]);
  useEffect(() => () => workshop.dispose(surface.current), [surface, workshop]);
  useEffect(() => {
    // A design that was there before anything began has long arrived.
    workshop.stands(geometry, surface.current, !still && shown.current !== undefined && shown.current !== geometry);
    shown.current = geometry;
    invalidate();
  }, [geometry, invalidate, still, surface, workshop]);
  useEffect(() => {
    if (doing === "nothing") workshop.leave();
    else workshop.tell(doing, first);
    invalidate();
  }, [doing, first, invalidate, step, workshop]);

  // Where the pointer is, a hand above the ground: the print head looks there now and then.
  useEffect(() => {
    const [ray, plane, at, on] = [new Raycaster(), new Plane(new Vector3(0, 1, 0), -18), new Vector2(), new Vector3()];
    const move = (event: PointerEvent) => {
      const box = gl.domElement.getBoundingClientRect();
      ray.setFromCamera(at.set(((event.clientX - box.left) / box.width) * 2 - 1, 1 - ((event.clientY - box.top) / box.height) * 2), camera);
      if (ray.ray.intersectPlane(plane, on)) workshop.points(on);
    };
    window.addEventListener("pointermove", move, { passive: true });
    return () => window.removeEventListener("pointermove", move);
  }, [camera, gl, workshop]);

  useFrame((state, delta) => {
    gl.getDrawingBufferSize(screen.uScreen.value);
    screen.uFine.value = gl.getPixelRatio();
    if (workshop.frame(Math.min(delta, 0.05), state.camera, surface.current)) state.invalidate();
    if (workshop.left) onLeft();
  });
  return <primitive object={workshop.all} />;
}
