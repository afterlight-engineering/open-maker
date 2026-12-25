import { DoubleSide, Matrix4, Mesh, MeshBasicMaterial, PerspectiveCamera, Plane, Vector3 } from "three";
import type { Mesh as Corners } from "../api/types";
import plate from "../test/plate.json";
import { featuresOf, inWords } from "./features";
import { partGeometry } from "./geometry";
import { hitAt, meant, screenOf } from "./pick";

/** A plate of 40 × 20 × 10 mm. Its left corners are rounded, a hole of 6 mm goes through the middle, and one with a wider mouth stands at the right. */
const mesh: Corners = plate;
const found = featuresOf(mesh);
const words = (kind: string) => found.all.filter((one) => one.kind === kind).sort((a, b) => b.amount - a.amount).map(inWords);

describe("what a design is made of", () => {
  it("are its faces, with their sizes", () => {
    expect(words("face")).toEqual(["Flat face, 40 × 20 mm", "Flat face, 40 × 20 mm", "Flat face, 36 × 10 mm", "Flat face, 36 × 10 mm", "Flat face, 20 × 10 mm", "Flat face, 12 × 10 mm", "Rounding, radius 4 mm", "Rounding, radius 4 mm", "Flat face, 6 mm across"]);
  });

  it("have the same sizes when the design is turned", () => {
    const [cos, sin] = [Math.cos(Math.PI / 6), Math.sin(Math.PI / 6)];
    const turned = { ...mesh, vertices: mesh.vertices.map((one, at, all) => (at % 3 === 0 ? one * cos - all[at + 1]! * sin : at % 3 === 1 ? all[at - 1]! * sin + one * cos : one)) };
    const sizes = featuresOf(turned).all.filter((one) => one.kind === "face").sort((a, b) => b.amount - a.amount).map(inWords);
    expect(sizes).toEqual(words("face"));
  });

  it("are its holes, by how wide they are", () => {
    expect(words("hole")).toEqual(["Hole, 6 mm across", "Hole, 3 mm across", "Hole, 6 mm across"]);
    const [through] = found.holes;
    expect(through!.circle!.middle.toArray().map((one) => Math.round(one * 100) / 100 + 0)).toEqual([0, 0, 0]);
  });

  it("are its edges, each from corner to corner", () => {
    expect(words("edge").filter((one) => one.startsWith("Edge"))).toEqual([...Array(4).fill("Edge, 36 mm"), ...Array(2).fill("Edge, 20 mm"), ...Array(2).fill("Edge, 12 mm"), ...Array(2).fill("Edge, 10 mm")]);
    expect(words("edge").filter((one) => one.startsWith("Round"))).toEqual([...Array(4).fill("Round edge, 6 mm across"), ...Array(2).fill("Round edge, 3 mm across")]);
    expect(words("edge").filter((one) => one.startsWith("Curved"))).toEqual(Array(4).fill("Curved edge, 6.3 mm"));
  });

  it("gives every triangle to one of them", () => {
    expect([...found.faceOf].every((one) => found.all[one]?.kind !== "edge" && one >= 0)).toBe(true);
  });
});

describe("pointing", () => {
  const [width, height] = [800, 600];
  const camera = new PerspectiveCamera(30, width / height, 1, 1000);
  camera.up.set(0, 1, 0);
  camera.position.set(0, 0, 120); // from above
  camera.updateMatrixWorld();
  const shown = new Mesh(partGeometry(mesh).surface, new MeshBasicMaterial({ side: DoubleSide }));
  const screen = screenOf(camera, new Matrix4(), width, height);
  const at = (x: number, y: number, z = 5) => {
    const [sx, sy] = screen(new Vector3(x, y, z));
    return [sx, sy] as const;
  };
  const means = ([x, y]: readonly [number, number]) => {
    const one = meant(found, () => screen, hitAt(camera, shown, x, y, width, height), x, y);
    return one && inWords(one.feature);
  };

  it("at a face, beside an edge, on a rounding", () => {
    expect(means(at(-8, 5))).toBe("Flat face, 40 × 20 mm");
    expect(means(at(3, 10))).toBe("Edge, 36 mm");
    const [x, y] = at(3, 10);
    expect(means([x, y - 4])).toBe("Edge, 36 mm"); // a little beside the design
    expect(means([x, y - 20])).toBeNull();
    expect(means(at(-19, 9))).toBe("Curved edge, 6.3 mm");
  });

  it("into a hole and through it means the hole", () => {
    expect(means(at(0, 0))).toBe("Hole, 6 mm across");
    expect(means(at(3, 0))).toBe("Round edge, 6 mm across");
  });

  it("does not find what is cut away", () => {
    (shown.material as MeshBasicMaterial).clippingPlanes = [new Plane(new Vector3(0, 0, -1), 0)];
    const [x, y] = at(-8, 5);
    expect(hitAt(camera, shown, x, y, width, height)!.point.z).toBeCloseTo(-5);
    (shown.material as MeshBasicMaterial).clippingPlanes = [];
  });
});
