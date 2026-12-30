import { useMemo } from "react";
import { CylinderGeometry, Float32BufferAttribute } from "three";

export interface SliceLayer {
  height: number;
  paths: Record<string, number[]>;
  widths?: Record<string, number[]>;
  moves: [role: string, segments: number][];
}

export function pathColour(role: string, filament: string | undefined) {
  if (role === "Travel") return "#808992";
  if (filament) return filament;
  if (/outer wall|perimeter/i.test(role)) return "#f29a45";
  if (/wall/i.test(role)) return "#f2c667";
  if (/support/i.test(role)) return "#64c890";
  if (/infill/i.test(role)) return "#9b87ee";
  if (/surface|bridge/i.test(role)) return "#60c6ea";
  if (/skirt|brim/i.test(role)) return "#d48fbf";
  return "#e0e6ea";
}

// One unit bead shared by all extrusions. Local X follows the move, Y is up.
const bead = new CylinderGeometry(0.5, 0.5, 1, 8).rotateZ(-Math.PI / 2);

// Shade the grooves where adjacent strands meet, even under diffuse light.
const normals = bead.getAttribute("normal");
const tones = new Float32Array(normals.count * 3);
for (let i = 0; i < normals.count; i++) {
  const tone = Math.abs(normals.getY(i) * normals.getZ(i)) > 0.4 ? 0.46 : 1;
  tones.fill(tone, i * 3, i * 3 + 3);
}
bead.setAttribute("color", new Float32BufferAttribute(tones, 3));

function coordinates(layers: SliceLayer[], roles: string[], wide: number, deep: number, nozzle: number, below: number) {
  return roles.map((role) => {
    const offsets = [0];
    for (const layer of layers) offsets.push(offsets.at(-1)! + (layer.paths[role]?.length ?? 0) / 6);
    const travel = role === "Travel";
    const data = new Float32Array(offsets.at(-1)! * (travel ? 6 : 16));
    for (const [index, layer] of layers.entries()) {
      const path = layer.paths[role] ?? [];
      const height = layer.height - (layers[index - 1]?.height ?? below);
      const thickness = height > 0 && height <= nozzle * 2 ? height : nozzle / 2;
      for (let i = 0, segment = offsets[index]!; i < path.length; i += 6, segment++) {
        const x = path[i]! - wide / 2, y = path[i + 2]!, z = deep / 2 - path[i + 1]!;
        const dx = path[i + 3]! - path[i]!, dy = path[i + 5]! - y, dz = path[i + 1]! - path[i + 4]!;
        if (travel) {
          data.set([x, y, z, x + dx, y + dy, z + dz], segment * 6);
          continue;
        }
        const width = layer.widths?.[role]?.[i / 6] || nozzle;
        const length = Math.hypot(dx, dz);
        if (!length) continue;
        // Overlap the tips at corners. G-code Z is the top of the deposited layer.
        const scale = 1 + width * 0.75 / length;
        data.set([
          dx * scale, dy, dz * scale, 0,
          0, thickness, 0, 0,
          -dz * width / length, 0, dx * width / length, 0,
          x + dx / 2, y + dy / 2 - thickness / 2, z + dz / 2, 1,
        ], segment * 16);
      }
    }
    return { role, offsets, data };
  });
}

interface Props {
  filament: string | undefined;
  layers: SliceLayer[];
  roles: string[];
  hidden: Set<string>;
  first: number;
  last: number;
  current: ReadonlyMap<string, number>;
  plate: readonly number[];
  below?: number;
  nozzle?: number | undefined;
}

export function SlicePaths({ filament, layers, roles, hidden, first, last, current, plate, below = 0, nozzle = 0.4 }: Props) {
  const [wide, deep] = [plate[0]!, plate[1]!];
  const groups = useMemo(() => coordinates(layers, roles, wide, deep, nozzle, below), [layers, roles, wide, deep, nozzle, below]);
  // Reuse the GPU buffers while scrubbing. Isolating one layer needs just its own range.
  const paths = useMemo(() => groups.map(({ role, offsets, data }) => {
    const start = offsets[first - 1]!;
    const buffer = first === 1 || role === "Travel" ? data : data.subarray(start * 16, offsets[first]! * 16);
    return { role, offsets, start, buffer };
  }), [groups, first]);
  return (
    <group>
      {paths.map(({ role, offsets, start, buffer }) => {
        const count = offsets[last - 1]! + (current.get(role) ?? 0) - start;
        const visible = count > 0 && !hidden.has(role);
        const color = pathColour(role, filament);
        if (role === "Travel") return <lineSegments key={role} visible={visible} frustumCulled={false}>
          <bufferGeometry drawRange={{ start: start * 2, count: count * 2 }}>
            <bufferAttribute attach="attributes-position" args={[buffer, 3]} />
          </bufferGeometry>
          <lineBasicMaterial color={color} transparent opacity={0.48} depthWrite={false} toneMapped={false} />
        </lineSegments>;
        return <instancedMesh key={role} args={[bead, undefined, 0]} count={count} visible={visible} frustumCulled={false}>
          <instancedBufferAttribute attach="instanceMatrix" args={[buffer, 16]} />
          <meshPhongMaterial color={color} vertexColors shininess={24} toneMapped={false} />
        </instancedMesh>;
      })}
    </group>
  );
}
