import { useThree } from "@react-three/fiber";
import { useEffect, useMemo, type RefObject } from "react";
import { BoxGeometry, EdgesGeometry, Raycaster, Vector2 } from "three";
import type { Material, Mesh, Vector3 } from "three";
import type { AreaSelection, Limits } from "../api/types";
import { samplePoints, summarise, type AreaHit, type AreaSummary, type ScreenRect } from "./area";

export type AreaPicker = (rect: ScreenRect) => AreaSummary | null;

const isClipped = (mesh: Mesh, point: Vector3) =>
  ((mesh.material as Material).clippingPlanes ?? []).some((plane) => plane.distanceToPoint(point) < 0);

/** Lives inside the Canvas: turns a screen rectangle into the visible part surface under it. */
export function AreaProbe({
  surface,
  facings,
  onReady,
}: {
  surface: RefObject<Mesh | null>;
  facings: Limits["facings"];
  onReady: (pick: AreaPicker | null) => void;
}) {
  const { camera, gl } = useThree();
  useEffect(() => {
    const raycaster = new Raycaster();
    const pointer = new Vector2();
    const pick: AreaPicker = (rect) => {
      const targets = surface.current ? [surface.current] : [];
      const { clientWidth: width, clientHeight: height } = gl.domElement;
      const hits: AreaHit[] = [];
      for (const [x, y] of samplePoints(rect)) {
        pointer.set((x / width) * 2 - 1, -(y / height) * 2 + 1);
        raycaster.setFromCamera(pointer, camera);
        // First surface that is actually drawn: Section and the reveal clip parts of the mesh away.
        const hit = raycaster.intersectObjects(targets, false).find((item) => !isClipped(item.object as Mesh, item.point));
        if (!hit?.face) continue;
        hits.push({ point: hit.object.worldToLocal(hit.point.clone()), normal: hit.face.normal.clone() });
      }
      return summarise(hits, facings);
    };
    onReady(pick);
    return () => onReady(null);
  }, [camera, gl, surface, facings, onReady]);
  return null;
}

const PAD_MM = 0.3;

/** The selected area as a box on the part, in the part's model frame. */
export function AreaBox({ area, color }: { area: AreaSelection; color: string }) {
  const [size, center] = useMemo(() => {
    const extent = area.max.map((value, index) => Math.max(value - (area.min[index] ?? 0), 0) + PAD_MM * 2) as [number, number, number];
    const middle = area.max.map((value, index) => (value + (area.min[index] ?? 0)) / 2) as [number, number, number];
    return [extent, middle];
  }, [area]);
  const box = useMemo(() => new BoxGeometry(...size), [size]);
  const edges = useMemo(() => new EdgesGeometry(box), [box]);
  useEffect(
    () => () => {
      box.dispose();
      edges.dispose();
    },
    [box, edges],
  );
  return (
    <group position={center}>
      <mesh geometry={box} renderOrder={10}>
        <meshBasicMaterial color={color} transparent opacity={0.1} depthWrite={false} depthTest={false} />
      </mesh>
      <lineSegments geometry={edges} renderOrder={11}>
        <lineBasicMaterial color={color} transparent opacity={0.95} depthTest={false} />
      </lineSegments>
    </group>
  );
}
