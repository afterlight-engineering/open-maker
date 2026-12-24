import { Box3, Matrix4, Quaternion, Vector3 } from "three";

/** A curve that comes back to where it began, as its first waves: the real halves, then the imaginary ones. `open_maker/scene/ways.py` makes them. */
type Waves = [real: number[][], imaginary: number[][]];

/** How one stiff solid travels while a size goes once through its round. In the program's own millimetres, Z up. */
export interface Way {
  axis: number[];
  /** Whole turns about its axis. */
  turns: number;
  /** What it turns besides, as a quaternion with w first. */
  turn: Waves;
  /** Where its middle is. */
  at: Waves;
}

/** The same for what goes in jerks, such as a spring that snaps back: where its middle is and how it is turned (w first), place by place. */
export interface Places {
  /** From 0 to 1, closer to each other where it jerks. */
  places: number[];
  /** The last one is the first again, one round later. */
  spots: number[][];
}

export interface Travelling {
  part: string;
  /** Which solid of this part: two gears may be one part. */
  k: number;
  /** Its triangles in the mesh of the version. */
  first: number;
  triangles: number;
  middle: number[];
  /** It doesn't keep its shape, so nobody knows how it would move: it stays as it was drawn. */
  changes: boolean;
  way: Way | Places | null;
}

export interface Ways {
  size: string;
  /** It goes on where it ends. Otherwise it swings to and fro. */
  round: boolean;
  /** Where in the round the version was drawn, from 0 to 1. */
  stands: number;
  steps: number;
  /** The second size that it was drawn with, once that is found out. */
  second?: string;
  solids: (Travelling & { second?: number[][] })[];
}

/** The values of a curve after this share of one round, from 0 to 1. `steps`: how many drawings it was made from. */
function along([real, imaginary]: Waves, steps: number, share: number): number[] {
  const sum = real[0]!.map(() => 0);
  for (let k = 0; k < real.length; k += 1) {
    const much = k === 0 || (steps % 2 === 0 && k === steps / 2) ? 1 : 2;
    const [c, s] = [much * Math.cos(2 * Math.PI * k * share), much * Math.sin(2 * Math.PI * k * share)];
    for (let one = 0; one < sum.length; one += 1) sum[one]! += real[k]![one]! * c - imaginary[k]![one]! * s;
  }
  return sum;
}

/** What lies between two places: smooth, and never beyond them. `between` in `ways.py` does the same. */
function between({ places, spots }: Places, share: number): number[] {
  const last = places.length - 2;
  let at = last;
  while (at > 0 && places[at]! > share) at -= 1;
  const [first, end] = [spots[0]!, spots[last + 1]!];
  // it goes round, so before the first piece is the last one. After one turn the four numbers may have the other sign
  const same = first[3]! * end[3]! + first[4]! * end[4]! + first[5]! * end[5]! + first[6]! * end[6]! < 0 ? -1 : 1;
  const wide = (one: number) => places[one + 1]! - places[one]!;
  const steep = (one: number, k: number) => (spots[one + 1]![k]! - spots[one]![k]!) / wide(one);
  const middle = (a: number, b: number) => (a * b > 0 ? (2 * a * b) / (a + b) : 0);
  const w = wide(at);
  const s = (share - places[at]!) / w;
  return first.map((_, k) => {
    const turned = k < 3 ? 1 : same;
    const here = steep(at, k);
    const left = middle(at === 0 ? steep(last, k) * turned : steep(at - 1, k), here);
    const right = middle(here, at === last ? steep(0, k) * turned : steep(at + 1, k));
    return (1 + 2 * s) * (1 - s) ** 2 * spots[at]![k]! + s * (1 - s) ** 2 * w * left + s * s * (3 - 2 * s) * spots[at + 1]![k]! + s * s * (s - 1) * w * right;
  });
}

const [spun, left, axis, at] = [new Quaternion(), new Quaternion(), new Vector3(), new Vector3()];
const AS_LARGE = new Vector3(1, 1, 1);

/** Where the solid is after this share of one round, seen from the drawing at its beginning. */
export function poseAlong({ way, middle }: Travelling, steps: number, share: number, into = new Matrix4()): Matrix4 {
  if (!way) return into.identity();
  if ("places" in way) {
    const [px, py, pz, w, x, y, z] = between(way, ((share % 1) + 1) % 1) as [number, number, number, number, number, number, number];
    spun.set(x, y, z, w).normalize();
    at.fromArray(middle).applyQuaternion(spun).negate().add(axis.set(px, py, pz));
    return into.compose(at, spun, AS_LARGE);
  }
  const [w, x, y, z] = along(way.turn, steps, share) as [number, number, number, number];
  spun.setFromAxisAngle(axis.fromArray(way.axis), 2 * Math.PI * way.turns * share).multiply(left.set(x, y, z, w).normalize());
  const there = along(way.at, steps, share);
  at.fromArray(middle).applyQuaternion(spun).negate().add(axis.fromArray(there));
  return into.compose(at, spun, AS_LARGE);
}

/** Around a solid as it is drawn, or as it is bent. Exactly: a box that is turned would be larger than what is in it. */
export function boxOf({ corners, bent }: { corners: Float32Array; bent?: Matrix4 }): Box3 {
  const [box, corner] = [new Box3(), new Vector3()];
  for (let one = 0; one < corners.length; one += 3) {
    corner.fromArray(corners, one);
    box.expandByPoint(bent ? corner.applyMatrix4(bent) : corner);
  }
  return box;
}

/** The same for the solid as the version has it, which may stand anywhere in the round. */
export function poseFrom(one: Travelling, { steps, stands }: Pick<Ways, "steps" | "stands">): (share: number, into?: Matrix4) => Matrix4 {
  const back = poseAlong(one, steps, stands).invert();
  return (share, into = new Matrix4()) => poseAlong(one, steps, share, into).multiply(back);
}
