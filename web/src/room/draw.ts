import { BoxGeometry, BufferAttribute, BufferGeometry, CatmullRomCurve3, Color, ExtrudeGeometry, LatheGeometry, Matrix4, Mesh, Quaternion, Shape, TubeGeometry, Vector2, Vector3, type Material } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

/**
 * How everything around a design is made: a few plain solids, put together into one piece for each thing, so that a whole desk
 * costs the graphics chip only a handful of calls. In millimetres, Y up.
 */

/** The fine structure of a surface, from the one small picture in surfaces.ts. */
const FINE = { none: 0, wood: 1, grain: 2, cloth: 3, mottled: 4 } as const;

export interface Look {
  tone: string;
  /** 0 is a mirror, 1 is chalk. */
  rough?: number;
  metal?: number;
  fine?: keyof typeof FINE;
  /** How strongly it shows, and how wide its picture lies on the surface. */
  strong?: number;
  wide?: number;
}

export type Spot = [number, number, number];

/** Gathers solids and makes one of them. */
export class Solids {
  private readonly parts: { geometry: BufferGeometry; look: Look; at: Matrix4 }[] = [];

  add(geometry: BufferGeometry, look: Look, at: Matrix4 | Spot = [0, 0, 0]): this {
    this.parts.push({ geometry, look, at: at instanceof Matrix4 ? at : new Matrix4().makeTranslation(...at) });
    return this;
  }

  done(material: Material): Mesh {
    const count = this.parts.reduce((sum, { geometry }) => sum + geometry.getAttribute("position").count, 0);
    const faces = this.parts.reduce((sum, { geometry }) => sum + (geometry.index?.count ?? geometry.getAttribute("position").count), 0);
    const [spots, normals, tones, looks, fine] = [new Float32Array(count * 3), new Float32Array(count * 3), new Float32Array(count * 3), new Float32Array(count * 4), new Float32Array(count * 2)];
    const index = new Uint32Array(faces);
    let [first, face] = [0, 0];
    const [spot, normal, own] = [new Vector3(), new Vector3(), new Vector3()];
    for (const { geometry, look, at } of this.parts) {
      const [position, facing] = [geometry.getAttribute("position"), geometry.getAttribute("normal")];
      const own_tone = geometry.getAttribute("color") as BufferAttribute | undefined;
      const tone = new Color(look.tone);
      const turned = new Matrix4().extractRotation(at);
      const tile = look.wide ?? 64;
      for (let i = 0; i < position.count; i++) {
        spot.fromBufferAttribute(position, i);
        normal.fromBufferAttribute(facing, i);
        own.copy(normal);
        // its picture lies on it from the side that it faces most
        const [a, b, c] = [Math.abs(own.x), Math.abs(own.y), Math.abs(own.z)];
        const [u, v] = b >= a && b >= c ? [spot.x, spot.z] : a >= c ? [spot.z, spot.y] : [spot.x, spot.y];
        fine.set([u / tile, v / tile], (first + i) * 2);
        spot.applyMatrix4(at).toArray(spots, (first + i) * 3);
        normal.applyMatrix4(turned).normalize().toArray(normals, (first + i) * 3);
        tones.set(own_tone ? [tone.r * own_tone.getX(i), tone.g * own_tone.getY(i), tone.b * own_tone.getZ(i)] : [tone.r, tone.g, tone.b], (first + i) * 3);
        looks.set([look.rough ?? 0.75, look.metal ?? 0, FINE[look.fine ?? "none"], look.fine ? (look.strong ?? 0.3) : 0], (first + i) * 4);
      }
      if (geometry.index) for (let i = 0; i < geometry.index.count; i++) index[face++] = geometry.index.getX(i) + first;
      else for (let i = 0; i < position.count; i++) index[face++] = i + first;
      first += position.count;
      geometry.dispose();
    }
    const all = new BufferGeometry();
    all.setAttribute("position", new BufferAttribute(spots, 3));
    all.setAttribute("normal", new BufferAttribute(normals, 3));
    all.setAttribute("color", new BufferAttribute(tones, 3));
    all.setAttribute("look", new BufferAttribute(looks, 4));
    all.setAttribute("fine", new BufferAttribute(fine, 2));
    all.setIndex(new BufferAttribute(index, 1));
    const mesh = new Mesh(all, material);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }
}

/** Somewhere, turned by these angles around X, Y and Z, and as large as this. */
export const placed = (at: Spot, [x, y, z]: Spot = [0, 0, 0], size = 1) => new Matrix4().compose(new Vector3(...at), new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), y).multiply(new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), x)).multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), z)), new Vector3(size, size, size));

/** A block that stands on its foot. Its edges are a little round, as they are on everything real. */
export const block = (wide: number, high: number, deep: number, round = 0) => (round ? new RoundedBoxGeometry(wide, high, deep, 3, round) : new BoxGeometry(wide, high, deep)).translate(0, high / 2, 0);

/** Something turned on a lathe: pairs of radius and height. Where two pairs are the same there is an edge. */
export function turned(points: [number, number][], around = 48): BufferGeometry {
  return new LatheGeometry(points.map((each) => new Vector2(...each)), around);
}

/** A round bar through points. */
export const bar = (points: Spot[], radius: number, { closed = false, parts = 32, round = 10 } = {}) => new TubeGeometry(new CatmullRomCurve3(points.map((each) => new Vector3(...each)), closed), parts, radius, round, closed);

export function roundRect(wide: number, high: number, round: number, x = -wide / 2, y = -high / 2): Shape {
  const on = new Shape();
  const [far, top] = [x + wide, y + high];
  on.moveTo(x + round, y);
  on.lineTo(far - round, y);
  on.absarc(far - round, y + round, round, -Math.PI / 2, 0, false);
  on.lineTo(far, top - round);
  on.absarc(far - round, top - round, round, 0, Math.PI / 2, false);
  on.lineTo(x + round, top);
  on.absarc(x + round, top - round, round, Math.PI / 2, Math.PI, false);
  on.lineTo(x, y + round);
  on.absarc(x + round, y + round, round, Math.PI, Math.PI * 1.5, false);
  return on;
}

/** A flat shape made thick, its back at z = 0, its edges broken by this much. */
export const thick = (shape: Shape, deep: number, edge = 0) =>
  edge
    ? new ExtrudeGeometry(shape, { depth: deep - 2 * edge, bevelEnabled: true, bevelSize: edge, bevelOffset: -edge, bevelThickness: edge, bevelSegments: 3, curveSegments: 10 }).translate(0, 0, edge)
    : new ExtrudeGeometry(shape, { depth: deep, bevelEnabled: false, curveSegments: 10 });

/** Always the same numbers, so that a room looks the same each time that somebody comes in. */
export function dice(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 4294967296;
  };
}
