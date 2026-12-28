import { Line } from "@react-three/drei";
import { useMemo } from "react";
import { Path, Vector3 } from "three";

/** The edge of the printer’s bed, as large as it really is, with the design in its middle. `over`: something stands out over it, and then it shines through the design. */
export function Plate({ size, colour, over }: { size: readonly number[]; colour: string; over: boolean }) {
  const [wide, deep] = [size[0]!, size[1]!];
  const edge = useMemo(() => {
    const [x, y, r] = [wide / 2, deep / 2, Math.min(8, wide / 10, deep / 10)];
    const path = new Path().moveTo(r - x, -y).lineTo(x - r, -y).quadraticCurveTo(x, -y, x, r - y).lineTo(x, y - r).quadraticCurveTo(x, y, x - r, y).lineTo(r - x, y).quadraticCurveTo(-x, y, -x, y - r).lineTo(-x, r - y).quadraticCurveTo(-x, -y, r - x, -y);
    return path.getPoints(6).map(({ x, y }) => new Vector3(x, -0.15, y));
  }, [wide, deep]);
  return <Line points={edge} color={colour} lineWidth={1.6} transparent opacity={0.7} depthTest={!over} renderOrder={over ? 5 : 0} />;
}
