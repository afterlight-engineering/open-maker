import { useMemo } from "react";

export interface SliceLayer {
  height: number;
  paths: Record<string, number[]>;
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

function coordinates(layers: SliceLayer[], roles: string[], wide: number, deep: number) {
  return roles.map((role) => {
    const offsets = [0];
    for (const layer of layers) offsets.push(offsets.at(-1)! + (layer.paths[role]?.length ?? 0) / 3);
    const points = new Float32Array(offsets.at(-1)! * 3);
    for (const [index, layer] of layers.entries()) {
      const path = layer.paths[role] ?? [];
      for (let i = 0, at = offsets[index]! * 3; i < path.length; i += 3, at += 3) {
        points[at] = path[i]! - wide / 2;
        points[at + 1] = path[i + 2]!;
        points[at + 2] = deep / 2 - path[i + 1]!;
      }
    }
    return { role, offsets, points };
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
}

export function SlicePaths({ filament, layers, roles, hidden, first, last, current, plate }: Props) {
  const [wide, deep] = [plate[0]!, plate[1]!];
  const groups = useMemo(() => coordinates(layers, roles, wide, deep), [layers, roles, wide, deep]);
  return (
      <group>
        {groups.map(({ role, offsets, points }) => {
          const start = offsets[first - 1]!;
          const end = offsets[last - 1]! + (current.get(role) ?? 0) * 2;
          const count = end - start;
          return <lineSegments key={role} visible={count > 0 && !hidden.has(role)} frustumCulled={false}>
            <bufferGeometry drawRange={{ start, count }}>
              <bufferAttribute attach="attributes-position" args={[points, 3]} />
            </bufferGeometry>
            <lineBasicMaterial color={pathColour(role, filament)} transparent={role === "Travel"} opacity={role === "Travel" ? 0.48 : 1} toneMapped={false} />
          </lineSegments>;
        })}
      </group>
  );
}
