import type { Mesh } from "../api/types";
import plate from "../test/plate.json";
import { partGeometry } from "./geometry";
import { glowing, through } from "./glow";

/** A patch of a lithophane: a point every 0.2 mm, rising and falling as a photo makes it. */
function patch(count = 12): { vertices: number[]; indices: number[] } {
  const vertices: number[] = [];
  const indices: number[] = [];
  for (let row = 0; row < count; row += 1) for (let column = 0; column < count; column += 1) vertices.push(column * 0.2, ((row + column) % 2) * 0.3, row * 0.2);
  for (let row = 0; row + 1 < count; row += 1) {
    for (let column = 0; column + 1 < count; column += 1) {
      const at = row * count + column;
      indices.push(at, at + 1, at + count + 1, at, at + count + 1, at + count);
    }
  }
  return { vertices, indices };
}

/** The plate, and a lithophane beside it. */
function both(): { mesh: Mesh; plateTriangles: number } {
  const lamp = patch();
  const plateTriangles = plate.indices.length / 3;
  const before = plate.vertices.length / 3;
  return {
    plateTriangles,
    mesh: {
      vertices: [...plate.vertices, ...lamp.vertices],
      indices: [...plate.indices, ...lamp.indices.map((one) => one + before)],
      parts: [
        { name: "Plate", triangles: plateTriangles, size_mm: [40, 20, 10], lies_on: "bottom", opens: null },
        { name: "Lithophane", triangles: lamp.indices.length / 3, size_mm: [2.2, 0.3, 2.2], lies_on: "bottom", opens: null, relief: { style: "flat", width: 2.2, height: 2.2 } },
      ],
    },
  };
}

describe("a lithophane in the view", () => {
  it("has no lines in its photo, and the rest of the design keeps its own", () => {
    const { mesh, plateTriangles } = both();
    const alone = partGeometry(plate as Mesh);
    const drawn = partGeometry(mesh);
    expect([...drawn.sides].filter((side) => side >= plateTriangles * 3)).toEqual(
      [...drawn.sides].filter((side) => side >= plateTriangles * 3 && drawn.solid.across[side]! < 0), // only where it is open
    );
    expect([...drawn.sides].filter((side) => side < plateTriangles * 3)).toEqual([...alone.sides]);
  });

  it("is shaded smooth, and the rest stays flat as machined parts are drawn", () => {
    const { mesh, plateTriangles } = both();
    const { surface, flat } = partGeometry(mesh);
    const normals = surface.getAttribute("normal").array as Float32Array;
    expect(Array.from(normals.slice(0, plateTriangles * 9))).toEqual(Array.from(flat.slice(0, plateTriangles * 9)));
    // a point in the middle of the patch has one normal, whichever of its triangles it is drawn in
    const middle = plate.vertices.length / 3 + 6 * 12 + 6;
    const seen = new Set<string>();
    mesh.indices.forEach((corner, at) => {
      if (corner === middle) seen.add(Array.from(normals.slice(at * 3, at * 3 + 3), (one) => one.toFixed(4)).join());
    });
    expect(seen.size).toBe(1);
    // and the triangles still know their own leaning, for what is pointed at
    expect(flat.slice(plateTriangles * 9, plateTriangles * 9 + 3)).not.toEqual(normals.slice(plateTriangles * 9, plateTriangles * 9 + 3));
  });

  it("lit, is near white where it is thinnest and near dark where it is thickest, as the lit picture of My lithophanes", () => {
    const onScreen = (thickness: number) => through(thickness).map((one) => one ** (1 / 2.2));
    expect(onScreen(0.8)).toEqual([1, 1, 1]);
    expect(onScreen(3)[0]).toBeCloseTo(Math.exp(-1.0 * 2.2) ** (1 / 2.2), 6);
    expect(onScreen(3)[0]).toBeLessThan(0.4); // a third as bright, as a photo of our lamp shows it
    const [red, green, blue] = onScreen(3);
    expect(red).toBeGreaterThan(green!); // and warm: blue fades first in the plastic
    expect(green).toBeGreaterThan(blue!);
    expect(onScreen(1.9)[0]).toBeGreaterThan(0.55); // the grey of a background
    const curved = glowing({ style: "curved", inner_radius: 76.554, arc: 90, height: 96.25 });
    expect(curved.defines).toHaveProperty("CURVED");
    expect(curved.uniforms.uInner!.value).toBe(76.554);
    expect(curved.toneMapped).toBe(false);
  });
});
