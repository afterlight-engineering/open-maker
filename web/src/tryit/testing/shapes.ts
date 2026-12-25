import { ShapeUtils, Vector2 } from "three";
import type { Mesh } from "../../api/types";
import { massOf } from "../mass";

/** Shapes whose answers stand in every book, for the tests. */
type Ring = [number, number, number][];

/** A closed shape from rings of corners that lie over each other. A ring of one corner is a tip. */
function skin(rings: Ring[], closed = false): Mesh {
  const vertices: number[] = [];
  const indices: number[] = [];
  const starts = rings.map((ring) => (ring.forEach((corner) => vertices.push(...corner)), vertices.length / 3 - ring.length));
  const many = Math.max(...rings.map((ring) => ring.length));
  const at = (ring: number, corner: number) => starts[ring]! + (rings[ring]!.length === 1 ? 0 : corner % many);
  for (let ring = 0; ring < rings.length - (closed ? 0 : 1); ring++) {
    const next = (ring + 1) % rings.length;
    for (let corner = 0; corner < many; corner++) {
      const [a, b, c, d] = [at(ring, corner), at(ring, corner + 1), at(next, corner + 1), at(next, corner)];
      if (a !== b) indices.push(a, b, c);
      if (c !== d) indices.push(a, c, d);
    }
  }
  return { vertices, indices };
}

const circle = (r: number, z: number, many: number): Ring => (r === 0 ? [[0, 0, z]] : Array.from({ length: many }, (_, at) => [r * Math.cos((2 * Math.PI * at) / many), r * Math.sin((2 * Math.PI * at) / many), z]));

export const box = (x: number, y: number, z: number, [ox, oy, oz] = [0, 0, 0]): Mesh => {
  const square = (h: number): Ring => [[ox, oy, h], [ox + x, oy, h], [ox + x, oy + y, h], [ox, oy + y, h]];
  return skin([[[ox + x / 2, oy + y / 2, oz]], square(oz), square(oz + z), [[ox + x / 2, oy + y / 2, oz + z]]]);
};

export const cone = (r: number, high: number, many = 360): Mesh => skin([circle(0, 0, many), circle(r, 0, many), circle(0, high, many)]);

export const cylinder = (r: number, high: number, many = 360): Mesh => skin([circle(0, 0, many), circle(r, 0, many), circle(r, high, many), circle(0, high, many)]);

export const ball = (r: number, many = 90): Mesh => skin(Array.from({ length: many / 2 + 1 }, (_, at) => circle(at % (many / 2) ? r * Math.sin((2 * Math.PI * at) / many) : 0, r - r * Math.cos((2 * Math.PI * at) / many), many)));

/** A cylinder that lies on its round side. */
export const roll = (r: number, long: number, many = 360): Mesh => {
  const { vertices, indices } = cylinder(r, long, many);
  return { vertices: vertices.map((_, at) => (at % 3 === 0 ? vertices[at + 2]! : at % 3 === 1 ? vertices[at - 1]! : vertices[at - 1]! + r)), indices };
};

/** A flat ring, like a washer. */
export const washer = (outside: number, inside: number, high: number, many = 360): Mesh => skin([circle(inside, 0, many), circle(outside, 0, many), circle(outside, high, many), circle(inside, high, many)], true);

/** A ring that is round all over, like a doughnut, lying on the ground. */
export const doughnut = (far: number, thick: number, many = 180): Mesh => skin(Array.from({ length: many }, (_, at) => circle(far + thick * Math.sin((2 * Math.PI * at) / many), thick - thick * Math.cos((2 * Math.PI * at) / many), many)), true);

/** Two shapes as one mesh. They must not touch each other. */
export const both = (a: Mesh, b: Mesh): Mesh => ({ vertices: [...a.vertices, ...b.vertices], indices: [...a.indices, ...b.indices.map((at) => at + a.vertices.length / 3)] });

/** Shapes that people print, for the tests. The slot of the stand leans back by 15 degrees and is 12 mm wide. */
export const cup = (wide: number, high: number, wall: number, many = 180): Mesh => skin([circle(0, 0, many), circle(wide / 2, 0, many), circle(wide / 2, high, many), circle(wide / 2 - wall, high, many), circle(wide / 2 - wall, wall, many), circle(0, wall, many)]);

/** An outline, seen from the right as y and z, drawn out along x. */
export function along(wide: number, sides: [y: number, z: number][]): Mesh {
  const ends = [-wide / 2, wide / 2].map((x): Ring => sides.map(([y, z]) => [x, y, z]));
  const { vertices, indices } = skin(ends);
  const many = sides.length;
  for (const [a, b, c] of ShapeUtils.triangulateShape(sides.map(([y, z]) => new Vector2(y, z)), [])) indices.push(a!, c!, b!, a! + many, b! + many, c! + many);
  const mesh = { vertices, indices };
  if (massOf(mesh).volume <= 0) throw new Error("It has no inside");
  return mesh;
}

export const phoneStand = (): Mesh => along(80, [[-45, 0], [45, 0], [45, 8], [30, 70], [23, 70], [11, 14], [-3, 14], [-6, 24], [-12, 24], [-12, 8], [-45, 8]]);

/** A foot of 100 x 100 x 10 mm, a post at its left edge, and a head that reaches out beyond its right one. */
export const lamp = (out = 60): Mesh => [box(100, 100, 10, [-50, -50, 0]), box(10, 10, 190, [-45, -5, 10.0001]), box(40, 40, 20, [out - 20, -20, 200.0002])].reduce(both);
