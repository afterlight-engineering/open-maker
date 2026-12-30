import { Html } from "@react-three/drei";
import { useMemo, type ComponentType } from "react";
import { useFrame } from "@react-three/fiber";
import { useReducedMotion } from "./motion";
import { Matrix4, Vector2, Vector3 } from "three";
import type { Paint } from "../filaments/look";
import { eachOf } from "../parts/each";
import type { ShapeProps } from "../parts";
import type { PlateOverview } from "../printing/usePlates";
import type { PartGeometry } from "./geometry";
import { usePlateDrag } from "./usePlateDrag";
import { BuildPlate } from "./Plate";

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

export function displayedPart({ axes: a, center: [x, y, z], offset = [0, 0] }: PlateOverview["placements"][number], size: number[], middle: Vector3) {
  return new Matrix4().set(
    a[0]!, a[1]!, a[2]!, x + offset[0] - size[0]! / 2,
    a[3]!, a[4]!, a[5]!, y + offset[1] - size[1]! / 2,
    a[6]!, a[7]!, a[8]!, z + 0.05,
    0, 0, 0, 1,
  ).multiply(new Matrix4().makeTranslation(-middle.x, -middle.y, -middle.z));
}

function makeSweep(height: number, plate: number | undefined) {
  let phase = 0;
  // Fiber copies each uniform wrapper. The material and the animation must
  // share the vector inside it for the rendered band to move.
  const uniforms = { band: { value: new Vector2(0, Math.max(0.65, height * 0.16)) } };
  return { plate, uniforms, advance(delta: number) {
    phase += Math.min(delta, 0.05) * 2.2;
    uniforms.band.value.x = height * (0.5 - 0.5 * Math.cos(phase));
  } };
}

// An activity light on the actual mesh, independent of layer numbers or elapsed progress.
function useSliceLight(height: number, plate: number | undefined) {
  const still = useReducedMotion();
  const sweep = useMemo(() => makeSweep(height, plate), [height, plate]);
  useFrame(({ invalidate }, delta) => {
    if (!sweep.plate || !height || still) return;
    sweep.advance(delta);
    invalidate();
  });
  return height && !still ? sweep.uniforms : null;
}

// Feather both sides of the light directly on the surface, including curved walls.
const vertex = `
  varying float elevation;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    elevation = world.y;
    gl_Position = projectionMatrix * viewMatrix * world;
  }`;
const fragment = `
  uniform vec2 band;
  varying float elevation;
  void main() {
    float d = abs(elevation - band.x) / band.y;
    float glow = 1.0 - smoothstep(0.0, 1.0, d);
    float core = 1.0 - smoothstep(0.0, 0.16, d);
    gl_FragColor = vec4(0.76, 0.96, 1.0, 0.46 * glow + 0.50 * core);
  }`;

export function PlateGrid({ grid, overview, geometry, colour, dark, shape: Shape }: {
  grid: ReturnType<typeof plateGrid>; overview: PlateOverview; geometry: PartGeometry;
  colour: Paint; dark: boolean; shape: ComponentType<ShapeProps>;
}) {
  const { size, selected, choose, count, edit } = overview;
  const { start, moving } = usePlateDrag(overview, grid.positions);
  const placements = moving ? overview.placements.map((one, i) => i !== moving.index ? one : {
    ...one, plate: moving.plate, center: [moving.x, moving.y, one.center[2]] as [number, number, number],
  }) : overview.placements;
  const mutedPart: Paint = { hexes: [dark ? "#777777" : "#aaaaaa"], finish: "matte" };
  const height = Math.max(0, ...placements.filter((p) => p.plate === overview.slicing).map((p) => 2 * p.center[2]));
  const light = useSliceLight(height, overview.slicing);
  const parts = geometry.parts.length ? eachOf(geometry) : [];
  const byName = new Map(geometry.parts.map(({ name }, index) => [name, parts[index]!]));
  return <BuildPlate size={size} dark={dark}>{(sheet, muted) => grid.positions.map((position, index) => {
    const number = index + 1;
    const onPlate = placements.filter((one) => one.plate === number);
    const active = number === (moving?.plate ?? overview.slicing ?? selected);
    return <group key={number} position={position} onClick={(event) => {
      event.stopPropagation();
      if (event.delta >= 4 || overview.locked) return;
      if (!active && onPlate.length) choose(number);
      else edit?.clear?.();
    }}>
      {active ? sheet : muted}
      <group rotation={[-Math.PI / 2, 0, 0]}>
        {onPlate.map((one) => {
          const piece = geometry.parts.length ? byName.get(one.name) : geometry;
          if (!piece) return null;
          const index = placements.indexOf(one);
          const box = byName.get(one.name)?.own ?? geometry.box;
          return <group key={index} matrixAutoUpdate={false} matrix={displayedPart(one, size, box.getCenter(new Vector3()))}
            onPointerDown={(event) => start(event, index)}
            onPointerOver={(event) => {
              if (!edit || edit.loading || overview.locked || event.buttons) return;
              const canvas = event.nativeEvent.target;
              if (canvas instanceof HTMLCanvasElement) canvas.style.cursor = "grab";
            }}
            onPointerOut={(event) => {
              const canvas = event.nativeEvent.target;
              if (canvas instanceof HTMLCanvasElement && canvas.style.cursor === "grab") canvas.style.cursor = "";
            }}
            onContextMenu={(event) => {
              if (!edit || overview.locked || edit.loading || moving) return;
              event.stopPropagation();
              event.nativeEvent.preventDefault();
              edit.pick(index, { x: event.clientX, y: event.clientY });
            }}
            onClick={(event) => {
              if (!overview.edit || overview.locked || event.delta >= 4) return;
              event.stopPropagation();
              overview.edit.pick(index, undefined, event.shiftKey || event.ctrlKey || event.metaKey || ("pointerType" in event.nativeEvent && event.nativeEvent.pointerType === "touch"));
            }}>
            <Shape selected={moving ? moving.index === index : edit?.selection.includes(index) ?? false} geometry={piece} surface={null} colour={active ? colour.parts?.[one.name] ?? colour : mutedPart} cut={null} dimmed={false} dark={dark} />
            {light && number === overview.slicing && <mesh geometry={piece.surface} scale={[...piece.stretch]}>
              <shaderMaterial uniforms={light} vertexShader={vertex} fragmentShader={fragment} transparent depthWrite={false}
                polygonOffset polygonOffsetFactor={-1} polygonOffsetUnits={-1} toneMapped={false} />
            </mesh>}
          </group>;
        })}
      </group>
      {count > 1 && <Html center position={[0, 2, size[1] / 2]} zIndexRange={[2, 1]}>
          <button className="card plate-label" type="button" aria-pressed={active} disabled={overview.locked || !onPlate.length} onClick={() => choose(number)}
            aria-description={onPlate.map((one) => one.name).join(", ")}>Plate {number}{!onPlate.length && " · Empty"}</button>
      </Html>}
    </group>;
  })}</BuildPlate>;
}
