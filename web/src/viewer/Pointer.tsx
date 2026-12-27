import { Line } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, type RefObject } from "react";
import { BufferAttribute, BufferGeometry, DoubleSide, type Group, type Material, type MeshBasicMaterial, type Mesh as Shown } from "three";
import type { Mesh } from "../api/types";
import { useTold, type Teller } from "../lib/teller";
import { useDark } from "../start/look";
import { featuresOf, type Feature } from "./features";
import { partGeometry } from "./geometry";
import { hitAt, meant, screenOf, type Hit, type Pointed, type Screen, type Where } from "./pick";

/** Answers what lies under a place on the screen. */
export interface Finder {
  at: (x: number, y: number) => Pointed | null;
  hit: (x: number, y: number) => Hit | null;
  /** `null` when it is hidden. */
  screen: (feature: Feature) => Screen | null;
}

/** What draws this triangle: the design, or in one with several parts that part, and `null` while it is hidden. */
export const drawnBy = (surface: Shown, triangle: number): Shown | null => {
  const { partAt } = surface.userData as { partAt?: (triangle: number) => Shown | null };
  return partAt ? partAt(triangle) : surface;
};

/** Lives inside the picture, because only there one knows from where it is looked at. */
export function Pointer({ surface, mesh, onReady }: { surface: RefObject<Shown | null>; mesh: Mesh | null; onReady: (finder: Finder | null) => void }) {
  const { camera, gl } = useThree();
  useEffect(() => {
    if (!mesh) return;
    const wide = () => [gl.domElement.clientWidth, gl.domElement.clientHeight] as const;
    const where = (): Where => {
      const known = new Map<Shown, Screen>();
      return (triangle) => {
        const shown = surface.current && drawnBy(surface.current, triangle);
        if (!shown) return null;
        const before = known.get(shown);
        if (before) return before;
        const screen = screenOf(camera, shown.matrixWorld, ...wide());
        known.set(shown, screen);
        return screen;
      };
    };
    const hit = (x: number, y: number) => (surface.current ? hitAt(camera, surface.current, x, y, ...wide()) : null);
    onReady({ screen: (feature) => where()(feature.on), hit, at: (x, y) => (surface.current ? meant(featuresOf(mesh), where(), hit(x, y), x, y) : null) });
    return () => onReady(null);
  }, [camera, gl, mesh, onReady, surface]);
  return null;
}

/** On this layer lies what is only drawn over a design: it throws no shadow. */
export const DRAWN_OVER = 1;

/** A colour of the page, for the picture. It follows the look. */
export function useTint(name: `--${string}`): string {
  const dark = useDark();
  return useMemo(() => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || (dark ? "#4068ff" : "#2448ff"), [name, dark]);
}

/** What the pointer is on glows. */
export function HoverGlow({ on, ...rest }: { on: Teller<Feature | null>; surface: RefObject<Shown | null>; mesh: Mesh }) {
  const feature = useTold(on);
  return feature ? <Glow feature={feature} strength={0.45} {...rest} /> : null;
}

/** A face, a hole or an edge in another tint. */
export function Glow({ feature, surface, mesh, strength }: { feature: Feature; surface: RefObject<Shown | null>; mesh: Mesh; strength: number }) {
  const colour = useTint("--glow");
  const { invalidate } = useThree();
  const geometry = useMemo(() => {
    if (!feature.triangles.length) return null;
    const all = partGeometry(mesh).surface.getAttribute("position").array;
    const own = new Float32Array(feature.triangles.length * 9);
    feature.triangles.forEach((triangle, at) => own.set(all.subarray(triangle * 9, triangle * 9 + 9), at * 9));
    const made = new BufferGeometry();
    made.setAttribute("position", new BufferAttribute(own, 3));
    return made;
  }, [feature, mesh]);
  useEffect(() => {
    invalidate();
    return () => {
      geometry?.dispose();
      invalidate();
    };
  }, [geometry, invalidate, feature]);
  const place = useRef<Group>(null);
  const tint = useRef<MeshBasicMaterial>(null);
  useFrame(() => {
    if (!surface.current || !place.current) return;
    const shown = drawnBy(surface.current, feature.on);
    place.current.visible = shown !== null;
    if (!shown) return;
    place.current.matrix.copy(shown.matrixWorld); // it lies where the design lies, and is cut where that is cut
    if (tint.current) tint.current.clippingPlanes = (shown.material as Material).clippingPlanes;
  });
  return (
    <group ref={place} matrixAutoUpdate={false}>
      {geometry ? (
        <mesh geometry={geometry} renderOrder={5} layers={DRAWN_OVER}>
          <meshBasicMaterial ref={tint} color={colour} transparent opacity={strength} side={DoubleSide} depthWrite={false} polygonOffset polygonOffsetFactor={-1} polygonOffsetUnits={-1} />
        </mesh>
      ) : (
        <Line points={feature.line} color={colour} lineWidth={4.5} transparent opacity={Math.min(1, strength * 2.2)} depthTest={false} renderOrder={6} layers={DRAWN_OVER} />
      )}
    </group>
  );
}
