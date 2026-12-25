import { Raycaster, Vector3, type Matrix4, type Mesh, type Object3D } from "three";
import { easeInOut } from "../viewer/motion";
import { PACE, type Table } from "./table";
import { answer, reached, sides, stands, type Body, type Flat, type Ground } from "./tip";

/**
 * Once, when the card opens, a small hand shows what one can do here: it comes, gives the design one gentle push near its top, and goes.
 * It pushes with the same sums as a person does, so what one sees is what would happen. It only pushes, and it stops long before the
 * design could fall. What only slid goes back by itself, as with "Put it back".
 */

/** In seconds: the hand comes, pushes, gives way, and goes. */
const COMES = 0.5;
const PUSHES = 0.6;
const GIVES_WAY = 0.5;
const GOES = 0.5;
/** It leans it by so much at most, in radians, and never by more than this share of what would bring it over. */
const LEANS = 0.09;
const SHARE = 0.3;
const TOO_FAR = 0.6;
/** Or lets it slide so far, in shares of its size. */
const SLIDES = 0.08;
/** Where it may be touched, the best first: near its top and in its middle. In shares of its height, and of its size to the side. */
const SPOTS = [0.92, 0.85, 0.75, 0.65, 0.5, 0.4, 0.3]
  .flatMap((high) => [0, 0.1, -0.1, 0.2, -0.2, 0.35, -0.35, 0.5, -0.5].map((aside) => ({ high, aside })))
  .sort((a, b) => Math.abs(a.aside) - a.high - (Math.abs(b.aside) - b.high));

export interface Itself {
  /** The next `seconds`. How far away the hand is: 0 touches it, 1 is not there. Null once all is as before. */
  go: (seconds: number) => number | null;
}

/** `on` is the spot that the hand touches. Nothing for what falls over by itself, or with hardly any push. */
export function itself(body: Body, ground: Ground, table: Table, on: Vector3, towards: number): Itself | null {
  if (!stands(body)) return null;
  const { slides, lifts, over } = answer(body, ground, on.toArray(), towards);
  if (over < 0.02 * body.grams) return null;
  const falls = Math.atan2(reached(body, towards).inside, body.centre[2]);
  const moves = slides < lifts ? SLIDES * table.reach : on.z * Math.min(LEANS, SHARE * falls);
  const far = table.ahead(Math.min(slides, lifts) / body.grams) + moves;
  const way = new Vector3(Math.cos(towards), Math.sin(towards), 0);
  let t = 0;
  let back: { from: ReturnType<Table["here"]>; t: number } | null = null;
  return {
    go(seconds) {
      t += seconds;
      if (t < COMES) return 1 - easeInOut(t / COMES);
      if (!back) {
        const pushed = t - COMES;
        const share = pushed < PUSHES ? easeInOut(pushed / PUSHES) : 1 - easeInOut((pushed - PUSHES) / GIVES_WAY);
        const to = on.clone().addScaledVector(way, far * share);
        const ahead = to.clone().sub(on.clone().applyMatrix4(table.pose())).dot(way);
        if (pushed < PUSHES + GIVES_WAY && (pushed < PUSHES || ahead > 0) && table.moved.leans < TOO_FAR * falls) {
          table.go(seconds * PACE, { on, to: [to.x, to.y] });
          return 0;
        }
        back = { from: table.here(), t };
      }
      const share = Math.min(1, (t - back.t) / GOES);
      table.back(easeInOut(share), back.from);
      return share < 1 ? easeInOut(share) : null;
    },
  };
}

/**
 * Which way it pushes: square onto a side of the foot, across the picture so that one sees it, and there where it tips most easily.
 * `right` is to the right in the picture and `away` is away from the eye, both on the ground. Pushed towards the eye, the hand would be behind the design.
 */
export function across({ foot, centre }: Body, right: Flat, away: Flat): number | null {
  const ways = sides(foot, centre).map(({ out: [x, y], inside }) => {
    const seen = Math.abs(x * right[0] + y * right[1]);
    const hidden = x * away[0] + y * away[1] < -0.1;
    return { towards: Math.atan2(y, x), seen, hard: inside / (seen * (hidden ? 0.4 : 1)) };
  });
  const seen = ways.filter((one) => one.seen > 0.5);
  return seen.length ? seen.reduce((best, one) => (one.hard < best.hard ? one : best)).towards : null;
}

/** The spot where a hand meets the design, or what stands on it, when it comes that way. `upright` turns the picture's frame into the one of the sums. */
export function spotOn(designs: Object3D[], upright: Matrix4, { centre, top }: Body, reach: number, towards: number): Vector3 | null {
  const picture = upright.clone().invert();
  const way = new Vector3(Math.cos(towards), Math.sin(towards), 0);
  for (const one of designs) one.updateWorldMatrix(true, true);
  for (const { high, aside } of SPOTS) {
    const from = new Vector3(centre[0] - way.y * aside * reach, centre[1] + way.x * aside * reach, high * top).addScaledVector(way, -4 * reach);
    const ray = new Raycaster(from.applyMatrix4(picture), way.clone().transformDirection(picture));
    const hit = ray.intersectObjects(designs, true).find(({ object }) => (object as Mesh).isMesh && object.visible);
    if (hit) return hit.point.applyMatrix4(upright);
  }
  return null;
}
