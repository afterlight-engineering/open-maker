import { Vector3 } from "three";
import plate from "../test/plate.json";
import { featuresOf } from "./features";
import { added, apart, pointOf, saysOf, type End } from "./measuring";

const { holes, edges, all } = featuresOf(plate);
const end = (x: number, y: number, z: number): End => ({ at: new Vector3(x, y, z), seen: new Vector3(x, z, -y) });
/** The design seen straight from above, 1 mm a point: the screen is its x and y. */
const above = (point: Vector3) => [point.x, point.y, 1] as const;

describe("measuring between two points", () => {
  it("measures from the middle of a hole, at the depth where it was pressed", () => {
    const hole = holes[0]!;
    const { middle, axis, radius } = hole.circle!;
    const wall = middle.clone().add(new Vector3(radius, 0, 0)).addScaledVector(axis, 1);
    expect(pointOf({ feature: hole, point: wall }, above, 0, 0).distanceTo(middle.clone().addScaledVector(axis, 1))).toBeCloseTo(0);
  });

  it("takes the end of an edge when the press is near it, and the place on it otherwise", () => {
    const edge = edges.find((one) => !one.closed && one.size === "36 mm")!;
    const [first, last] = [edge.line[0]!, edge.line.at(-1)!];
    const near = first.clone().lerp(last, 0.05);
    const [x, y] = above(near);
    expect(pointOf({ feature: edge, point: near }, above, x, y).toArray()).toEqual(first.toArray());
    const middle = first.clone().lerp(last, 0.5);
    const [across, down] = above(middle);
    expect(pointOf({ feature: edge, point: middle }, above, across, down).toArray()).toEqual(middle.toArray());
  });

  it("snaps to the closer end when both ends are within reach", () => {
    const edge = edges.find((one) => !one.closed && one.size === "36 mm")!;
    const [first, last] = [edge.line[0]!, edge.line.at(-1)!];
    const small = (point: Vector3) => [point.distanceTo(first) / 3, 0, 1] as const;
    const nearLast = first.clone().lerp(last, 0.9);
    expect(pointOf({ feature: edge, point: nearLast }, small, 11, 0)).toEqual(last);
  });

  it("takes the place itself on a face", () => {
    const face = all.find((one) => one.kind === "face")!;
    const here = new Vector3(3, 4, 5);
    expect(pointOf({ feature: face, point: here }, above, 3, 4)).not.toBe(here);
    expect(pointOf({ feature: face, point: here }, above, 3, 4).toArray()).toEqual([3, 4, 5]);
  });

  it("begins anew after two ends", () => {
    const [a, b, c] = [end(0, 0, 0), end(1, 0, 0), end(2, 0, 0)];
    expect(added([], a)).toEqual([a]);
    expect(added([a], b)).toEqual([a, b]);
    expect(added([a, b], c)).toEqual([c]);
  });

  it("says how far apart, straight and along each direction of the design", () => {
    expect(apart(new Vector3(0, 0, 0), new Vector3(-3, 4, 12))).toEqual({ long: 13, across: 3, deep: 4, high: 12 });
    expect(saysOf([])).toMatch(/^Press two points/);
    expect(saysOf([end(0, 0, 0)])).toBe("And now the second point.");
    expect(saysOf([end(0, 0, 0), end(20, 30.04, 12.25)])).toBe("38.1 mm apart: 20 across, 30 deep, 12.3 high.");
  });
});
