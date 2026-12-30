import { Html } from "@react-three/drei";
import type { ComponentType } from "react";
import { Matrix4, Vector3 } from "three";
import type { Paint } from "../filaments/look";
import { eachOf } from "../parts/each";
import type { ShapeProps } from "../parts";
import type { PlateOverview } from "../printing/usePlates";
import type { PartGeometry } from "./geometry";
import { BuildPlate, PlateEdge } from "./Plate";

/** Space between plates is for viewing only. Each file has its own origin. */
export function plateGrid({ size: [width, depth], placements, count }: PlateOverview) {
  const columns = Math.ceil(Math.sqrt(count)), rows = Math.ceil(count / columns);
  const gap = Math.max(width, depth) * 0.18;
  const height = Math.max(...placements.map(({ center }) => center[2] * 2));
  const size = [columns * (width + gap) - gap, rows * (depth + gap) - gap, height];
  const positions = Array.from({ length: count }, (_, index) => {
    const row = Math.floor(index / columns);
    const across = Math.min(columns, count - row * columns);
    return new Vector3((index % columns - (across - 1) / 2) * (width + gap), 0, (row - (rows - 1) / 2) * (depth + gap));
  });
  return { positions, size, height };
}

export function displayedPart({ axes: a, center: [x, y, z] }: PlateOverview["placements"][number], size: number[], middle: Vector3) {
  return new Matrix4().set(
    a[0]!, a[1]!, a[2]!, x - size[0]! / 2,
    a[3]!, a[4]!, a[5]!, y - size[1]! / 2,
    a[6]!, a[7]!, a[8]!, z + 0.05,
    0, 0, 0, 1,
  ).multiply(new Matrix4().makeTranslation(-middle.x, -middle.y, -middle.z));
}

export function PlateGrid({ grid, overview, geometry, colour, dark, shape: Shape }: {
  grid: ReturnType<typeof plateGrid>; overview: PlateOverview; geometry: PartGeometry;
  colour: Paint; dark: boolean; shape: ComponentType<ShapeProps>;
}) {
  const { placements, size, selected, choose, count } = overview;
  const parts = eachOf(geometry);
  const byName = new Map(geometry.parts.map(({ name }, index) => [name, parts[index]!]));
  return <BuildPlate size={size}>{(sheet) => grid.positions.map((position, index) => {
    const number = index + 1;
    const onPlate = placements.filter((one) => one.plate === number);
    const active = number === selected;
    return <group key={number} position={position} onClick={(event) => {
      event.stopPropagation();
      if (event.delta < 4 && !active && !overview.locked) choose(number);
    }}>
      {sheet}
      <group rotation={[-Math.PI / 2, 0, 0]}>
        {onPlate.map((one) => {
          const piece = byName.get(one.name);
          if (!piece) return null;
          return <group key={one.name} matrixAutoUpdate={false} matrix={displayedPart(one, size, piece.own.getCenter(new Vector3()))}>
            <Shape geometry={piece} surface={null} colour={colour.parts?.[one.name] ?? colour} cut={null} dimmed={false} dark={dark} />
          </group>;
        })}
      </group>
      {count > 1 && <>
        {active && <PlateEdge size={size} colour={dark ? "#748fff" : "#3655f7"} />}
        <Html center position={[0, 2, size[1] / 2]} zIndexRange={[2, 1]}>
          <button className="card plate-label" type="button" aria-pressed={active} disabled={overview.locked} onClick={() => choose(number)}
            aria-description={onPlate.map((one) => one.name).join(", ")}>Plate {number}</button>
        </Html>
      </>}
    </group>;
  })}</BuildPlate>;
}
