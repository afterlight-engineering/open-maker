import { BufferAttribute, BufferGeometry, Group, Matrix4, Mesh as Drawn, Vector3 } from "three";
import type { Mesh } from "../api/types";
import { across, itself, spotOn } from "./itself";
import { massOf } from "./mass";
import { cornersAs, placed, spreadAs, waysToStand } from "./skin";
import { onTable } from "./table";
import { ball, box, cone, cup, lamp, phoneStand, roll, washer } from "./testing/shapes";
import { thingsFor, type Kind } from "./things";
import { bodyOf, DESK, easiest, reached, type Flat, type Thing } from "./tip";
import { weigh } from "./weight";

const UPRIGHT = new Matrix4().makeRotationX(-Math.PI / 2);
const BACK = UPRIGHT.clone().invert();
/** From the front, and from the corner from which one looks at first. */
const FRONT: [Flat, Flat] = [[1, 0], [0, 1]];
const CORNER: [Flat, Flat] = [[0.85, 0.527], [-0.527, 0.85]];

/** All of it, as the picture does it: on the table, and in the picture. */
function shown(mesh: Mesh, { eye = CORNER, kind }: { eye?: [Flat, Flat]; kind?: Kind } = {}) {
  const pose = waysToStand(mesh)[0]!;
  const { grams, centre } = weigh(mesh);
  const things: Thing[] = kind ? [thingsFor(mesh, pose)[kind]!] : [];
  const body = bodyOf({ corners: cornersAs(mesh, pose), grams, centre: placed(centre, pose), spread: spreadAs(massOf(mesh).spread, pose) }, things);
  const table = onTable(body, DESK);
  const geometry = new BufferGeometry().setAttribute("position", new BufferAttribute(new Float32Array(mesh.vertices), 3)).setIndex([...mesh.indices]);
  const design = new Group().add(new Drawn(geometry));
  design.applyMatrix4(UPRIGHT.clone().multiply(pose));
  const towards = across(body, ...eye);
  const on = towards === null ? null : spotOn([design], BACK, body, table.reach, towards);
  return { body, table, towards, on, goes: on && itself(body, DESK, table, on, towards!) };
}

/** Until it is over: how long, how far it leant and slid, and how it ended. */
function played({ goes, table }: ReturnType<typeof shown>, seconds = 1 / 60) {
  let [time, leans, slides, touched] = [0, 0, 0, 0];
  for (let far: number | null = 1; far !== null && time < 10; time += seconds) {
    far = goes!.go(seconds);
    leans = Math.max(leans, table.moved.leans);
    slides = Math.max(slides, Math.hypot(...table.moved.way));
    if (far === 0) touched += seconds;
    expect(far === null || (far >= 0 && far <= 1)).toBe(true);
  }
  return { time, leans, slides, touched };
}

const tall = box(24, 60, 120, [-12, -30, 0]);
const SHAPES: [string, Mesh, Kind?][] = [["a tall box", tall], ["a cube", box(40, 40, 40, [-20, -20, 0])], ["a lamp", lamp()], ["a cone", cone(20, 80)], ["a cup", cup(70, 95, 3)], ["a stand", phoneStand()], ["a stand with a phone", phoneStand(), "phone"], ["a ring", washer(40, 30, 10)], ["a thin wall", box(90, 6, 80, [-45, -3, 0])], ["a tower", box(12, 12, 200, [-6, -6, 0])], ["a ball", ball(30)], ["a roll", roll(20, 60)]];

describe("the hand that shows how it goes", () => {
  it.each(SHAPES)("%s: one push that one sees, about two seconds, and then it stands exactly as before", (_, mesh, kind) => {
    for (const eye of [FRONT, CORNER]) {
      for (const seconds of [1 / 120, 1 / 60, 1 / 20]) {
        const one = shown(mesh, { eye, ...(kind ? { kind } : {}) });
        expect(one.goes).not.toBeNull();
        const { time, leans, slides, touched } = played(one, seconds);
        expect(time).toBeGreaterThan(1.4);
        expect(time).toBeLessThan(2.4);
        expect(touched).toBeGreaterThan(0.4);
        expect(leans).toBeLessThan(0.2);
        expect(Math.max(leans * one.on!.z, slides)).toBeGreaterThan(0.012 * one.table.reach);
        one.table.pose().elements.forEach((value, slot) => expect(value).toBeCloseTo(new Matrix4().elements[slot]!, 9));
        expect(one.table.rests).toBe(true);
      }
    }
  });

  it("only pushes, and stays far from what would bring it over, on any ground", () => {
    for (const friction of [0.1, 0.4, 1, 5]) {
      for (const mesh of [tall, lamp(), box(12, 12, 200, [-6, -6, 0]), cone(20, 80)]) {
        const { body, table, on, towards } = shown(mesh);
        const again = onTable(body, { friction });
        const goes = itself(body, { friction }, again, on!, towards!)!;
        const falls = Math.atan2(reached(body, towards!).inside, body.centre[2]);
        const way = [Math.cos(towards!), Math.sin(towards!)] as const;
        for (let far: number | null = 1; far !== null; ) {
          far = goes.go(1 / 60);
          expect(again.moved.leans).toBeLessThan(0.5 * falls);
          if (far === 0) expect(again.pull[0] * way[0] + again.pull[1] * way[1]).toBeGreaterThan(-0.02);
        }
        expect(again.moved.leans).toBeLessThan(1e-6);
        expect(table.rests).toBe(true); // the other one was never touched
      }
    }
  });

  it("stays away from what falls over by itself, and from what stands on a hair", () => {
    for (const mesh of [lamp(400), box(2, 60, 120, [-1, -30, 0])]) {
      const { body, table } = shown(mesh);
      expect(itself(body, DESK, table, new Vector3(0, 0, body.top), easiest(body).towards)).toBeNull();
    }
  });

  it("pushes across the picture, there where it tips most easily, and from the side that one sees", () => {
    const { body } = shown(tall); // narrow from left to right
    const isTo = (towards: number | null, [x, y]: Flat) => {
      expect(Math.cos(towards!)).toBeCloseTo(x, 6);
      expect(Math.sin(towards!)).toBeCloseTo(y, 6);
    };
    isTo(across(body, ...CORNER), [-1, 0]); // from the right, where one looks from
    isTo(across(body, [-0.85, -0.527], [0.527, -0.85]), [1, 0]); // and from behind the other way round
    expect(Math.abs(Math.sin(across(body, [0, 1], [-1, 0])!))).toBeCloseTo(1, 6); // seen from its side: along it, as one sees nothing of the other way
    isTo(across(shown(lamp()).body, ...FRONT), [1, 0]); // it leans out to the right
  });

  it("touches the design itself, near its top", () => {
    for (const [, mesh, kind] of SHAPES) {
      const { on, body } = shown(mesh, kind ? { kind } : {});
      const high = Math.max(...cornersAs(mesh, waysToStand(mesh)[0]!).map(([, , z]) => z));
      expect(on!.z).toBeGreaterThan(0.6 * high);
      expect(on!.z).toBeLessThan(high);
      expect(Math.hypot(on!.x, on!.y)).toBeLessThan(Math.max(...body.corners.map(([x, y]) => Math.hypot(x, y))) + 1e-6);
    }
  });
});
