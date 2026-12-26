import { Box3, Matrix4, Vector3 } from "three";
import { approach, easeInOut } from "../viewer/motion";
import type { Step } from "./said";

/** In seconds: a part is seen beside the design, it goes to its place, and the design is set down again. */
const [WAITS, GOES, RESTS] = [0.5, 1.5, 0.5];
const A_WORD = 0.28;
/** The eye steps back when the steps are opened, and forward again at the end. */
const ENTERS = 0.5;
const TURNS = 1.5; // of a part that is screwed in
const AXES = ["x", "y", "z"] as const;
/** A part comes in from a side when at least this much of its way is level: more than about 17° from upright. */
const SIDEWAYS = 0.3;

/** How long a step takes, with enough time to read it. */
export const lasts = ({ says, careful }: Step) => Math.max(WAITS + GOES + RESTS, `${says} ${careful}`.split(" ").length * A_WORD);

export interface Standing {
  poses: Matrix4[];
  /** Which parts one sees by now. */
  there: boolean[];
  far: number;
  shift: Vector3;
  /** While a part comes in from a side: from where, in the design's directions. Only what comes from the side counts, not from above or below. */
  faces: Vector3 | null;
}

/**
 * Where one is in the steps, and what brings one further. It lives outside of React: the line and the 3D view listen to it by themselves, and
 * nothing else has to be drawn again with each picture.
 */
export class Walk {
  /** 2 means that two steps are done, and 2.5 that the third one is half over. The first one stands there from the beginning. */
  at = 1;
  /** It goes on by itself until there. */
  until = 1;
  /** From 0 to 1: how far one has come in. */
  seen = 0;
  private through = false;
  private wants = 0;
  private frame = 0;
  private last = 0;
  private readonly hearing = new Set<() => void>();

  constructor(readonly steps: Step[], private readonly still: boolean) {}

  listen = (tell: () => void) => {
    this.hearing.add(tell);
    return () => void this.hearing.delete(tell);
  };

  enter = () => this.go(1, 1);
  /** All of it stands there, and the eye comes back. */
  leave = () => this.go(this.steps.length, 0, true);
  play = () => {
    if (this.at >= this.steps.length) this.at = 1;
    this.until = this.steps.length;
    this.through = true;
    this.run();
  };
  pause = () => this.pull(this.at);
  /** Somebody pulls the line. */
  pull = (at: number) => {
    this.at = this.until = at;
    this.through = false;
    this.run();
  };
  /** One sees this step happen once. Whoever let all of them play goes on from there. */
  go = (step: number, wants = 1, done = this.still) => {
    const to = Math.min(this.steps.length, Math.max(1, step));
    this.wants = wants;
    this.at = done || to === 1 ? to : to - 1 + 1e-6;
    if (!wants || this.at === this.steps.length) this.through = false;
    this.until = this.through ? this.steps.length : to;
    this.run();
  };
  onward = (by: 1 | -1) => this.go(Math.ceil(this.at) + by);
  stop = () => {
    window.cancelAnimationFrame(this.frame);
    this.frame = 0;
  };

  private run() {
    this.stop();
    this.last = performance.now();
    this.frame = window.requestAnimationFrame(this.tick);
    this.tell();
  }

  private readonly tell = () => this.hearing.forEach((one) => one());

  private readonly tick = (time: number) => {
    const passed = Math.min(0.1, Math.max(0, time - this.last) / 1000);
    this.last = time;
    this.seen = this.still ? this.wants : approach(this.seen, this.wants, passed, ENTERS);
    if (this.at < this.until) {
      const now = Math.floor(this.at);
      this.at = Math.min(this.until, now + 1, this.at + passed / lasts(this.steps[now]!));
    } else this.through = false;
    this.frame = this.at < this.until || this.seen !== this.wants ? window.requestAnimationFrame(this.tick) : 0;
    this.tell();
  };

  /** The part that something bought is just being put into. `null`: every part looks as always. */
  get holds(): number | null {
    const { do: does, parts } = this.steps[Math.ceil(this.at) - 1]!;
    return does === "fasten" && this.at % 1 ? parts[0]! : null;
  }

  /** From where the part of this step comes, while it comes, when that is more from a side than from above or below. */
  get faces(): Vector3 | null {
    const { from, do: does } = this.steps[Math.ceil(this.at) - 1]!;
    if (!(this.at % 1) || !from || does === "fasten") return null;
    const way = new Vector3(...(from as [number, number, number]));
    return Math.hypot(way.x, way.y) >= SIDEWAYS * way.length() ? way : null;
  }

  stand(boxes: Box3[], whole: Box3): Standing {
    const { poses, there } = standing(this.steps, boxes, whole.min.z, this.at, this.still);
    // Each step at the moment when its part begins to move: that is all that will ever be seen. So the eye steps back once, and is calm while the parts come in.
    const farthest = this.steps.map((step, at) => standing(this.steps, boxes, whole.min.z, at + WAITS / lasts(step), this.still).poses);
    const all = [...boxes, ...farthest.flatMap((some) => boxes.map((box, one) => box.clone().applyMatrix4(some[one]!)))];
    const middle = all.reduce((sum, box) => sum.union(box), new Box3()).getCenter(new Vector3());
    const reach = Math.max(...all.map(({ min, max }) => new Vector3(...AXES.map((axis) => Math.max(middle[axis] - min[axis], max[axis] - middle[axis]))).length()));
    const eased = easeInOut(this.seen);
    return { poses, there, faces: this.faces, far: 1 + (Math.max(1, (2 * reach) / whole.getSize(new Vector3()).length()) - 1) * eased, shift: middle.sub(whole.getCenter(new Vector3())).multiplyScalar(eased) };
  }
}

/** Where each part is. What is there stands on the table, also when its lowest part is still missing, and it is lifted while something comes from below. */
export function standing(steps: Step[], boxes: Box3[], table: number, at: number, still = false): Pick<Standing, "poses" | "there"> {
  const now = Math.ceil(at) - 1;
  const step = steps[now]!;
  const passed = (at - now) * lasts(step);
  const comes = step.do === "fasten" ? [] : step.parts;
  const before = new Set(steps.slice(0, now).flatMap((one) => one.parts));
  const lowest = (some: Iterable<number>) => Math.min(...[...some].map((one) => boxes[one]!.min.z));
  const from = new Vector3(...((step.from ?? [0, 0, 0]) as [number, number, number]));

  const [stood, stands] = [table - lowest(before.size ? before : comes), table - lowest([...before, ...comes])];
  const lifted = Math.max(stood, stands, comes.length ? table - lowest(comes) - from.z : stood);
  const over = at === now + 1 || still;
  const up = over ? stands : passed < WAITS + GOES ? stood + (lifted - stood) * easeInOut(passed / WAITS) : lifted + (stands - lifted) * easeInOut((passed - WAITS - GOES) / RESTS);
  const left = over || !step.from ? 0 : 1 - easeInOut((passed - WAITS) / GOES);

  const pose = (box: Box3, one: number) => {
    const stands = new Matrix4().makeTranslation(0, 0, up);
    if (!left || !comes.includes(one)) return stands;
    const away = stands.multiply(new Matrix4().makeTranslation(from.clone().multiplyScalar(left)));
    if (step.do !== "screw") return away;
    const middle = box.getCenter(new Vector3());
    return away.multiply(new Matrix4().makeTranslation(middle))
      .multiply(new Matrix4().makeRotationAxis(from.clone().normalize(), left * TURNS * 2 * Math.PI))
      .multiply(new Matrix4().makeTranslation(middle.negate()));
  };
  return {
    poses: boxes.map(pose),
    // Nothing comes up through the table: it is seen once the design is high enough.
    there: boxes.map((box, one) => before.has(one) || (comes.includes(one) && box.min.z + from.z * left + up > table - 0.5)),
  };
}
