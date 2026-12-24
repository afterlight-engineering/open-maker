import { Vector3 } from "three";
import both from "./ways.fixture.json";
import { poseAlong, poseFrom, type Travelling } from "./ways";

/** Made by `open_maker/scene/ways.py`: a crank with its rod, its piston and two gears, and a lid that snaps shut beside a wheel. Where it has a point of each solid, the page has it too. */
it.each(["smooth", "jerks"] as const)("moves every solid as the server worked it out: %s", (kind) => {
  const said = both[kind];
  expect(said.points.length).toBeGreaterThan(9);
  for (const { solid, share, from_, begin, version } of said.points) {
    const one = said.solids[solid] as unknown as Travelling;
    const near = (point: Vector3, to: number[]) => expect(point.distanceTo(new Vector3().fromArray(to)), `${one.part} ${share}`).toBeLessThan(0.01);
    near(new Vector3().fromArray(from_).applyMatrix4(poseAlong(one, said.steps, share)), begin);
    near(new Vector3().fromArray(from_).applyMatrix4(poseFrom(one, said)(share)), version);
  }
});

it("leaves a solid alone that has no way", () => {
  const still = { part: "Stand", k: 0, first: 0, triangles: 12, middle: [1, 2, 3], changes: false, way: null };
  expect(poseFrom(still, { steps: 12, stands: 0.3 })(0.8).elements).toEqual(poseAlong(still, 12, 0).elements);
});
