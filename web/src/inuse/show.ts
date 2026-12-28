import { Vector3 } from "three";
import type { Eye } from "../viewer/eye";
import type { Room } from "../viewer/View";
import { Pace } from "./pace";
import { Theatre, type Played, type Scenario } from "./theatre";

/** So many pictures are put together for one, step by step, once nothing moves. */
const FINER = [8, 32];
/** In milliseconds. The old picture goes over into the new one. */
const OVER = 550;
/** First the room grows out of the design, and while it does the camera begins to step back. The way out is the same, backwards and faster. */
const OPENS = { all: 1300, room: [0, 850], camera: [280, 1300] } as const;
const CLOSES = { all: 700, room: [220, 700], camera: [0, 480] } as const;
/** So many points a picture has at most: as many as a sharp screen of a laptop, and fewer on what one holds in the hand. */
const POINTS = { large: 5_000_000, small: 2_200_000 };
/** More than two points for each one of the layout nobody sees. */
const SHARP = 2;
/** With fewer points than this for each one of the layout, the dark corners are left out as well. */
const PLAIN = 1;
/** Fewer than this it never has. */
const LEAST = 0.64;
/** What this graphics card has managed until now. The next scene goes on with it. */
let pace: Pace | null = null;

const clamp = (one: number) => Math.min(1, Math.max(0, one));
const soft = (one: number) => { const s = clamp(one); return s * s * s * (s * (6 * s - 15) + 10); };

/** What was on the screen until now stays over the new picture, and goes. */
class Veil {
  private going: Animation | null = null;
  constructor(private readonly on: HTMLCanvasElement, private readonly under: HTMLCanvasElement) {}

  /** As it is this very moment, also in the middle of the last change. */
  hold() {
    const { on, under } = this;
    const left = this.going ? Number(getComputedStyle(on).opacity) : 0;
    const kept = document.createElement("canvas");
    [kept.width, kept.height] = [under.width, under.height];
    const both = kept.getContext("2d");
    if (!both || !under.width) return;
    both.drawImage(under, 0, 0);
    if (left > 0 && on.width) {
      both.globalAlpha = left;
      both.drawImage(on, 0, 0, kept.width, kept.height);
    }
    this.going?.cancel();
    this.going = null;
    [on.width, on.height] = [kept.width, kept.height];
    on.getContext("2d")?.drawImage(kept, 0, 0);
    on.style.opacity = "1";
  }

  go(lasts: number) {
    const { on } = this;
    if (!on.width || on.style.opacity !== "1") return;
    on.style.opacity = "0";
    const going = (this.going = on.animate?.([{ opacity: 1 }, { opacity: 0 }], { duration: lasts, easing: "ease-in-out" }) ?? null);
    going?.addEventListener("finish", () => { if (this.going === going) this.going = null; });
  }
}

/** A way that is gone in a while: from what it is now to an end. */
interface Going {
  began: number;
  room: [from: number, to: number];
  camera: [from: number, to: number];
  times: typeof OPENS | typeof CLOSES;
  done?: () => void;
}

/**
 * The design in use, on the page. One stage plays, and when there is another one, by night or in another place, the picture goes over
 * softly. All of them share what the graphics card holds, so the next one is there quickly.
 */
export class Show {
  plays = true;
  private stage: Theatre | null = null;
  private renderer: Theatre["renderer"] | null = null;
  private coming = 0;
  private building: Promise<void> | null = null;
  private long = 1;
  private at = 0; // the second of the scene that is on the screen
  private frame = 0;
  private was = 0;
  private finer = 0;
  private fits = false;
  private readonly pixels: number;
  private readonly pace: Pace;
  private over: Room = { left: 0, right: 0, top: 0, bottom: 0 };
  private readonly veil: Veil;
  private readonly watch: ResizeObserver;
  private going: Going | null = null;
  /** How far the room has grown, and how far the camera has gone, from 0 to 1. */
  private grown = 0;
  private gone = 0;

  /** `eye`: from where somebody has looked until now. Without it, or for somebody who wants no movement, it is simply there. */
  constructor(private readonly canvas: HTMLCanvasElement, veil: HTMLCanvasElement, private readonly picture: HTMLElement, private readonly eye: Eye | null) {
    this.veil = new Veil(veil, canvas);
    this.pixels = Math.min(SHARP, window.devicePixelRatio || 1);
    const held = window.matchMedia?.("(pointer: coarse)").matches ?? false;
    this.pace = pace ??= new Pace(held ? POINTS.small : POINTS.large);
    this.picture.style.visibility = "hidden";
    this.watch = new ResizeObserver(() => { this.fits = false; });
    this.watch.observe(canvas);
    this.was = performance.now();
    this.frame = requestAnimationFrame(this.next);
  }

  get empty() {
    return this.stage === null;
  }

  get moves() {
    return this.stage?.moves ?? false;
  }

  /** Another stage. The old one plays until everything is there for it. `false`: meanwhile there came yet another one. */
  async put(played: Played, says: Scenario): Promise<boolean> {
    const mine = (this.coming += 1);
    const next = new Theatre(this.renderer ?? this.canvas, played, says);
    this.renderer = next.renderer;
    await (this.building = next.ready());
    const before = this.stage;
    if (mine !== this.coming) {
      next.dispose(before ?? next);
      return false;
    }
    this.long = says.long;
    if (!before) this.begin();
    else {
      this.veil.hold();
      Object.assign(next.by, before.by);
      next.turn(0, 0);
      if (!before.moves && next.moves) this.at = 0; // now it is known how it moves: it sets out from where it stands
    }
    this.at %= this.long;
    this.stage = next;
    this.fits = false;
    this.draw();
    before?.dispose(next);
    this.veil.go(OVER);
    return true;
  }

  room(over: Room) {
    this.over = over;
    this.fits = false;
  }

  /** So many seconds on or back. */
  step(by: number) {
    this.at = (((this.at + by) % this.long) + this.long) % this.long;
    if (this.stage) this.stage.moved = true;
  }

  turn(round: number, high: number) {
    this.stage?.turn(round, high);
  }

  nearer(times: number) {
    this.stage?.nearer(times);
  }

  /** Back to where one came from. */
  leave(): Promise<void> {
    if (!this.stage || !this.eye) return Promise.resolve();
    return new Promise((done) => {
      this.going = { began: performance.now(), room: [this.grown, 0], camera: [this.gone, 0], times: CLOSES, done };
    });
  }

  end() {
    cancelAnimationFrame(this.frame);
    this.watch.disconnect();
    this.coming += 1;
    if (this.stage) this.stage.dispose(this.stage);
    this.stage = null;
    const all = () => {
      this.renderer?.dispose();
      this.renderer?.forceContextLoss(); // a browser has sixteen for a page. Then it takes away the oldest, and that is the one of the design itself
    };
    void (this.building ?? Promise.resolve()).then(all, all); // not in the middle of getting something ready
  }

  private begin() {
    this.picture.style.visibility = "";
    [this.grown, this.gone] = this.eye ? [0, 0] : [1, 1];
    if (this.eye) this.going = { began: performance.now(), room: [0, 1], camera: [0, 1], times: OPENS };
  }

  /** The size is set and the picture drawn in one go: with another size the canvas is empty, and nobody may see that. */
  private draw(many = 1) {
    const { stage, canvas } = this;
    if (!stage || !canvas.clientWidth || !canvas.clientHeight) return false; // right after it opened the page may not have laid it out
    if (!this.fits) {
      this.fits = true;
      const [width, height] = [canvas.clientWidth, canvas.clientHeight];
      const pixels = Math.min(this.pixels, Math.sqrt(this.pace.most / (width * height)));
      stage.size(width, height, pixels, this.over, pixels >= PLAIN || pixels === this.pixels);
    }
    stage.from = this.eye && this.gone < 1 ? { eye: this.eye, gone: this.gone } : null;
    stage.draw(this.at, many);
    return true;
  }

  private readonly next = () => {
    this.frame = requestAnimationFrame(this.next);
    const { stage } = this;
    const now = performance.now();
    const step = Math.min(0.1, (now - this.was) / 1000);
    this.was = now;
    if (!stage) return;
    const goes = this.go(now);
    if (this.plays && stage.moves && this.grown === 1) {
      this.at = (this.at + step) % this.long;
      this.finer = 0;
      this.hurry(step);
      this.draw();
    } else if (goes || stage.moved || !this.fits) {
      this.finer = 0;
      this.draw();
    } else if (this.finer < FINER.length) {
      this.veil.hold();
      this.draw(FINER[this.finer]!);
      this.veil.go(OVER / 2);
      this.finer += 1;
    }
  };

  /** Too slow for a while: from now on with fewer points. That, too, goes over softly. */
  private hurry(step: number) {
    const { width, height, clientWidth, clientHeight } = this.canvas;
    if (!this.pace.after(step, width * height, LEAST * clientWidth * clientHeight)) return;
    this.veil.hold();
    this.fits = false;
    this.veil.go(OVER);
  }

  /** The room grows or goes, and the camera with it. */
  private go(now: number): boolean {
    const { going } = this;
    if (!going) return false;
    const past = now - going.began;
    const how = ([from, to]: [number, number], [begins, ends]: readonly [number, number]) => from + (to - from) * soft((past - begins) / (ends - begins));
    this.grown = how(going.room, going.times.room);
    this.gone = how(going.camera, going.times.camera);
    const { clientWidth: width, clientHeight: height } = this.canvas;
    const { left, right, top, bottom } = this.over;
    // where the design stands right now
    const from = this.eye?.aside ?? { x: 0, y: 0 };
    const middle = (whole: number, before: number, after: number) => whole / 2 - (before + (after - before) * this.gone);
    const [x, y] = [middle(width, from.x, (right - left) / 2), middle(height, from.y, (bottom - top) / 2)];
    const far = this.grown * Math.hypot(Math.max(x, width - x), Math.max(y, height - y)) * 1.7;
    const mask = this.grown >= 1 ? "" : `radial-gradient(circle at ${x.toFixed(1)}px ${y.toFixed(1)}px, #000 ${(far * 0.58).toFixed(1)}px, transparent ${far.toFixed(1)}px)`;
    this.picture.style.setProperty("mask-image", mask);
    this.picture.style.setProperty("-webkit-mask-image", mask);
    if (past >= going.times.all) {
      this.going = null;
      going.done?.();
    }
    return true;
  }
}

/** From behind a wall, or from below, there would be nothing to see of a room: then the camera is in its place at once. */
export function fromHere(eye: Eye | null): Eye | null {
  if (!eye) return null;
  const { x, y, z } = new Vector3().subVectors(eye.position, eye.target);
  const [turn, high] = [Math.atan2(x, z), Math.atan2(y, Math.hypot(x, z))].map((one) => (one * 180) / Math.PI) as [number, number];
  return Math.abs(turn) <= 65 && high > -2 && high < 75 ? eye : null;
}
