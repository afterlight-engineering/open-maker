import { Group, Vector3, type Camera, type Mesh } from "three";
import { works, type Doing } from "./doing";
import type { PartGeometry } from "../viewer/geometry";
import { Arrival } from "./arrival";
import { Arm, Head, dispose } from "./figures";
import { DAY, Lines, NIGHT, type Ink } from "./ink";
import { chance, draft, lampAt, type Chance, type Sheet } from "./sheet";

/**
 * The place where one sees that something is being made. It never pretends: while the AI thinks, the lamp sketches. When the
 * drawing library is at work, the sketch rises. When a try fails, it falls flat. When the design is there, the lamp goes away
 * and only the print head stays, small, beside it.
 */

/** The layer of everything here: only the camera sees it. It throws no shadow into the design's, and nobody can press on it. */
export const LAYER = 1;
const apart = (all: Group) => all.traverse((one) => one.layers.set(LAYER));

const soft = (t: number) => {
  const x = Math.min(1, Math.max(0, t));
  return x * x * (3 - 2 * x);
};
const toward = (is: number, goal: number, delta: number, seconds: number) => (goal > is ? Math.min(goal, is + delta / seconds) : Math.max(goal, is - delta / seconds));

/** So much room to each side does the lamp need with everything around it, in mm. */
const HALF = 108;

/** Where the print head may stand while the lamp draws: never between us and the sketch. */
const PLACES: [Spot3, ...Spot3[]] = [[66, 32, 12], [22, 38, -74], [60, 44, -42], [74, 24, 34]];
type Spot3 = readonly [number, number, number];

export class Workshop {
  readonly all = new Group();
  /** Lamp, sketch and print head. In a narrow window it is smaller. The design never is. */
  private readonly stage = new Group();
  private fit = 1;
  private readonly ink: Ink;
  private readonly arm: Arm;
  private readonly head: Head;
  private readonly lines: Lines;
  private readonly is: Chance;
  private place = PLACES[0];
  private sheet!: Sheet & { kind: number };
  private time = 0; // of this sheet
  private clock = 0;
  private doing: Doing = "nothing";
  private rise = 0;
  private sweep = -1000;
  private gone = 1;
  private rest = 1; // of the lamp: 1 folded up
  private there = 1; // 0 the lamp isn't in the picture
  private first = true;
  private about: { middle: Vector3; size: Vector3; radius: number } | null = null;
  private since = 0; // the last thing that happened
  private glance = 6;
  private arrival: Arrival | null = null;
  private leaving = false;
  private readonly pointer = new Vector3();
  private pointed = -100;

  private still = false;

  constructor(dark: boolean, seed = Math.floor(Math.random() * 1e9)) {
    this.ink = dark ? NIGHT : DAY;
    this.is = chance(seed);
    this.arm = new Arm(this.ink, new Vector3(-82, 0, -20));
    this.head = new Head(this.ink);
    this.lines = new Lines(this.ink);
    this.stage.add(this.lines.mesh, this.arm.all, ...this.arm.lights, this.head.all);
    this.all.add(this.stage);
    this.next();
    apart(this.all);
  }

  private next() {
    this.sheet = draft(this.is, [this.arm.aim.x, this.arm.aim.z], this.sheet?.kind ?? -1);
    this.lines.put(this.sheet.strokes);
    this.time = 0;
    this.rise = 0;
    this.gone = 1;
    this.sweep = -1000;
    this.lines.mesh.rotation.y = 0;
    // With each sketch the print head looks for another place: beside it, or behind it, where one sees its face.
    const others = PLACES.filter((one) => one !== this.place);
    this.place = others[Math.floor(this.is() * others.length)]!;
  }

  /** How far one sees to the left and to the right of the middle, in the mm of the picture. */
  fits(half: number) {
    const fit = Math.min(1, Math.max(0.55, half / HALF));
    if (this.clock === 0) this.stage.scale.setScalar(fit);
    this.fit = fit;
  }

  /** For whoever asked for less motion: one picture of each step, and nothing moves. */
  calm(still: boolean) {
    this.still = still;
  }

  /** Something happened. */
  tell(doing: Doing, first: boolean) {
    this.doing = doing;
    this.since = this.clock;
    this.first = first;
  }

  /** The design that is there, to stand beside it. When it is new, it arrives. */
  stands(geometry: PartGeometry | null, surface: Mesh | null, fresh: boolean) {
    this.arrival?.end(surface);
    if (this.arrival) this.all.remove(this.arrival.all);
    this.arrival = null;
    if (!geometry) {
      this.about = null;
      return;
    }
    const size = geometry.box.getSize(new Vector3());
    if (fresh) {
      this.arrival = new Arrival(this.ink, geometry, !this.about);
      this.all.add(this.arrival.all);
      apart(this.arrival.all);
      this.arrival.frame(0, surface);
    }
    this.about = { middle: new Vector3(0, size.z / 2, 0), size: new Vector3(size.x, size.z, size.y), radius: size.length() / 2 };
  }

  /** Where somebody points, on the ground of the picture. */
  points(at: Vector3) {
    this.pointer.copy(at);
    this.pointed = this.clock;
  }

  /** It is over. The print head says goodbye by flying off, and then nothing of this is left. */
  leave() {
    this.leaving = true;
    this.since = this.clock;
  }

  get left() {
    return this.leaving && this.head.scale < 0.02 && this.there <= 0 && (this.arrival?.over ?? true);
  }

  /** One picture further. Says whether there is another one to come. */
  frame(delta: number, camera: Camera, surface: Mesh | null): boolean {
    if (this.still) return this.pose(camera, surface);
    return this.go(delta, camera, surface);
  }

  /** The end of each movement at once: the sketch is drawn, or it stands. */
  private pose(camera: Camera, surface: Mesh | null): boolean {
    const [busy, drawn] = [works(this.doing), this.sheet.ends - 2.4];
    for (let i = 0; i < 60; i += 1) {
      this.time = drawn;
      this.go(0.05, camera, surface);
      if (this.leaving && this.left) break;
    }
    if (busy && this.first) this.time = drawn;
    return false;
  }

  private go(delta: number, camera: Camera, surface: Mesh | null): boolean {
    this.clock += delta;
    const { stage } = this;
    stage.scale.setScalar(stage.scale.x + ((this.first ? this.fit : 1) - stage.scale.x) * (1 - Math.exp(-7 * delta)));
    const eye = from.copy(camera.position).divideScalar(stage.scale.x);
    const ago = this.clock - this.since;
    const busy = works(this.doing);
    this.arrival?.frame(delta, surface);
    if (this.first && !this.leaving) this.sketching(delta, ago, busy);
    else this.beside(delta, ago);
    this.arm.all.visible = this.there > 0.01;
    this.arm.all.scale.setScalar(Math.max(0.001, soft(this.there)));
    this.arm.move(delta, soft(this.rest), this.clock, eye);
    this.head.move(delta, this.clock, eye);
    const is = this.lines.is;
    is.uTime.value = this.time;
    is.uRise.value = this.rise;
    is.uGone.value = this.gone;
    is.uSweep.value = this.sweep;
    // While the library is at work, what stands there turns slowly, so that one sees it from all sides.
    if (this.rise > 0.9 && this.doing === "drawing") this.lines.mesh.rotation.y += delta * 0.34 * soft((ago - 1) / 1.5);
    is.uScan.value = this.rise > 0.6 ? (0.5 - 0.5 * Math.cos(ago * 1.7)) * (this.sheet.high + 12) - 6 : -100;
    return busy || this.leaving || ago < 2.2;
  }

  private sketching(delta: number, ago: number, busy: boolean) {
    const { arm, head, sheet } = this;
    this.there = toward(this.there, 1, delta, 0.4);
    this.rest = toward(this.rest, busy ? 0 : 1, delta, busy ? 1 : 0.5);
    arm.on = toward(arm.on, busy ? 1 : 0, delta, busy ? 0.35 : 0.25);
    const asks = this.doing === "asking";
    head.asleep = toward(head.asleep, busy || asks ? 0 : 1, delta, 0.35);
    head.scale = 1;
    if (!busy) {
      this.gone = toward(this.gone, 0, delta, 0.35);
      head.heat = toward(head.heat, 0, delta, 0.3);
      // It has nothing to do and sits down. With a question it looks over to where that stands.
      head.goal.set(28, 15, 26);
      if (asks) head.looks.set(260, 60, 40);
      else head.looks.set(28, 0, 90);
      return;
    }
    const drawing = this.doing === "drawing";
    const failed = this.doing === "failed";
    // A sketch stands up as soon as the drawing library is at work, and falls flat when that gave no shape.
    this.rise = toward(this.rise, drawing ? 1 : 0, delta, drawing ? 1.1 : 0.35);
    const awake = this.rest < 0.35;
    if (awake && (this.rise <= 0 || drawing)) this.time += delta * (drawing && this.time < sheet.ends ? 2.6 : 1);
    const light = lampAt(sheet, this.time);
    if (drawing) {
      arm.aim.lerp(middle.set(2, this.rise * sheet.high * 0.16, 0), 1 - Math.exp(-4 * delta));
      arm.wide += (0.95 - arm.wide) * (1 - Math.exp(-5 * delta));
    } else if (this.time < sheet.ends && this.sweep < -500) {
      if (light.draws) arm.aim.set(light.at[0], 0, light.at[1]);
      else arm.aim.lerp(middle.set(light.at[0], 0, light.at[1]), 1 - Math.exp(-22 * delta));
      arm.wide += (light.wide - arm.wide) * (1 - Math.exp(-(light.draws ? 16 : 7) * delta));
    }
    // It has looked at it, and it isn't good enough: the light goes over it once, and it is gone.
    if (!drawing && (this.time >= sheet.ends || failed) && this.sweep < -500 && this.rise <= 0) this.sweep = -72;
    if (this.sweep > -500) {
      this.sweep += delta * 150;
      arm.aim.lerp(middle.set(Math.max(-34, Math.min(62, this.sweep + 6)), 0, 4), 1 - Math.exp(-16 * delta));
      arm.wide += (0.55 - arm.wide) * (1 - Math.exp(-9 * delta));
      if (this.sweep > 84) this.next();
    }
    // The print head keeps beside the light and watches it. Now and then it looks at whoever sits there.
    head.heat = toward(head.heat, drawing ? 1 : 0, delta, 0.4);
    const around = this.clock * 0.13;
    const [x, y, z] = this.place;
    head.goal.set(Math.min(78, Math.max(x, arm.aim.x * 0.4 + x)) + Math.sin(around * 2.3) * 5, y + this.rise * 12 + Math.sin(around * 3.1) * 4, z * (1 + this.rise * 0.15) + arm.aim.z * 0.3 + Math.cos(around * 1.7) * 7);
    this.watch(delta, arm.aim, this.doing === "saying" && ago < 2.5);
    if (failed && ago < 1.2) head.goal.x += Math.sin(ago * 16) * 5 * (1.2 - ago);
  }

  private readonly gaze = new Vector3();
  private watch(delta: number, at: Vector3, speaks: boolean) {
    this.glance -= delta;
    if (this.glance < -1.5) this.glance = 7 + this.is() * 8;
    const out = this.glance < 0 && this.clock - this.pointed < 5;
    this.gaze.lerp(out ? middle.copy(this.pointer).divideScalar(this.stage.scale.x) : speaks ? middle.set(190, 60, 60) : middle.copy(at), 1 - Math.exp(-9 * delta));
    this.head.looks.copy(this.gaze);
  }

  /** A design is there and stays in full view. Only the print head comes to it. */
  private beside(delta: number, ago: number) {
    const { arm, head } = this;
    // What stood there as light sinks to the ground and goes out, while the real edges light up in the same place.
    this.rise = toward(this.rise, 0, delta, 0.32);
    this.gone = toward(this.gone, 0, delta, 0.42);
    // The lamp shines on its lines, and makes way as soon as they rise.
    const lights = this.there > 0 && !this.leaving && (this.arrival?.lies ?? false);
    if (lights) {
      arm.aim.lerp(middle.set(0, 0, 0), 1 - Math.exp(-6 * delta));
      arm.wide += (1 - arm.wide) * (1 - Math.exp(-5 * delta));
    } else {
      arm.on = toward(arm.on, 0, delta, 0.9);
      this.rest = toward(this.rest, 1, delta, 0.55);
      this.there = toward(this.there, this.rest > 0.5 ? 0 : this.there, delta, 0.35);
    }
    head.asleep = toward(head.asleep, 0, delta, 0.3);
    if (this.leaving) {
      head.scale *= Math.exp(-7 * delta);
      head.goal.y += delta * 90;
      return;
    }
    const about = this.about;
    if (!about) return;
    const { middle: heart, size, radius } = about;
    head.scale += (Math.min(1, Math.max(0.42, radius / 78)) - head.scale) * (1 - Math.exp(-4 * delta));
    const out = 15 * head.scale;
    const round = this.clock * 0.55;
    if (this.doing === "drawing") {
      // Close to it, up and down along its side, with a warm tip.
      head.heat = toward(head.heat, 1, delta, 0.3);
      const way = this.clock * 1.35;
      head.goal.set(Math.cos(way) * (size.x / 2 + out * 0.4), size.y * (0.55 + 0.4 * Math.sin(this.clock * 0.9)) + out, Math.sin(way) * (size.z / 2 + out * 0.4) + out * 0.5);
      this.watch(delta, middle.set(head.goal.x * 0.4, head.goal.y - out, head.goal.z * 0.4), false);
    } else if (this.doing === "looking" && ago < 4.4) {
      // Once around it, and it stops a moment at each of the four sides.
      head.heat = toward(head.heat, 0, delta, 0.3);
      const side = Math.min(4, ago / 1.1);
      const turn = (Math.floor(side) + soft((side % 1) * 1.6)) * (Math.PI / 2) + 0.9;
      head.goal.set(Math.cos(turn) * (radius * 0.95 + out), heart.y + out * 0.6, Math.sin(turn) * (radius * 0.95 + out));
      this.watch(delta, heart, false);
    } else if (this.doing === "checking" && ago < 3.2) {
      // Down at its foot, where a print begins.
      head.heat = toward(head.heat, 0, delta, 0.3);
      const t = soft(ago / 3);
      head.goal.set((t - 0.5) * (size.x + 2 * out), 14 * head.scale, size.z / 2 + out * 1.3);
      this.watch(delta, middle.set(head.goal.x, 0, 0), false);
    } else {
      head.heat = toward(head.heat, 0, delta, 0.3);
      head.goal.set(size.x / 2 + out * 1.7 + Math.sin(round) * 5, size.y * 0.86 + out * 0.6 + Math.sin(round * 1.7) * 4, size.z / 2 * 0.4 + out);
      this.watch(delta, heart, this.doing === "saying" && ago < 2.5);
    }
  }

  dispose(surface: Mesh | null) {
    this.arrival?.end(surface);
    if (this.arrival) this.all.remove(this.arrival.all); // its lines belong to the design
    dispose(this.all);
  }
}
const [middle, from] = [new Vector3(), new Vector3()];
