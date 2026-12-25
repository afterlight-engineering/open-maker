import { Vector3 } from "three";
import type { Mesh } from "../api/types";
import { massOf } from "./mass";
import { cornersAs, placed, spreadAs, waysToStand } from "./skin";
import { onTable, type Hand, type Table } from "./table";
import { answer, bodyOf, DESK, easiest, footOf, outline, type Body, type Ground, type Thing } from "./tip";
import { along, ball, both, box, cone, cup, cylinder, doughnut, lamp, phoneStand, roll, washer } from "./testing/shapes";
import { densityOf, roughly, saysWeight, together, weigh } from "./weight";

const [RIGHT, AWAY, LEFT] = [0, Math.PI / 2, Math.PI];
const GRIPS: Ground = { friction: 5 };

/** A piece as it is drawn, or on another of its sides. It is full, and like water: a gram for each cm³. */
function body(mesh: Mesh, things: Thing[] = [], way = 0): Body {
  const pose = waysToStand(mesh)[way]!;
  const { volume, centre, spread } = massOf(mesh);
  return bodyOf({ corners: cornersAs(mesh, pose), grams: volume / 1000, centre: placed(centre, pose), spread: spreadAs(spread, pose) }, things);
}

const pushed = (one: Body, ground: Ground, high: number, towards: number) => answer(one, ground, [one.centre[0], one.centre[1], high], towards);

describe("a mass", () => {
  it("cube has its volume, its middle and its spread, wherever it stands", () => {
    for (const at of [[0, 0, 0], [900, -700, 40]] as [number, number, number][]) {
      const cube = massOf(box(20, 20, 20, at));
      expect(cube.volume).toBeCloseTo(8000, 6);
      expect(cube.area).toBeCloseTo(2400, 6);
      cube.centre.forEach((value, axis) => expect(value).toBeCloseTo(at[axis]! + 10, 6));
      cube.spread.forEach((value, slot) => expect(value).toBeCloseTo([400 / 12, 0, 0, 400 / 12, 0, 400 / 12][slot]!, 5)); // a² / 12
    }
  });

  it("cone has its middle a quarter of the way up", () => {
    const { volume, centre, spread } = massOf(cone(30, 80));
    expect(volume / ((Math.PI * 900 * 80) / 3)).toBeCloseTo(1, 3);
    expect(centre[2]).toBeCloseTo(20, 6);
    expect(spread[5]).toBeCloseTo((3 / 80) * 80 ** 2, 3);
    expect(spread[0]).toBeCloseTo((3 / 20) * 900, 0);
  });

  it("ring has its middle where there is nothing", () => {
    const flat = massOf(washer(40, 30, 10));
    expect(flat.volume / (Math.PI * (1600 - 900) * 10)).toBeCloseTo(1, 3);
    const round = massOf(doughnut(40, 10));
    expect(round.volume / (2 * Math.PI ** 2 * 40 * 100)).toBeCloseTo(1, 2);
    expect(round.area / (4 * Math.PI ** 2 * 40 * 10)).toBeCloseTo(1, 2);
    for (const { centre } of [flat, round]) expect(Math.hypot(centre[0], centre[1])).toBeLessThan(1e-6);
  });

  it("is the same when its mesh is inside out, and nothing is no trouble", () => {
    const { vertices, indices } = cone(30, 80);
    expect(massOf({ vertices, indices: [...indices].reverse() }).volume).toBeCloseTo(massOf({ vertices, indices }).volume, 6);
    expect(massOf({ vertices: [], indices: [] }).volume).toBe(0);
    expect(weigh({ vertices: [], indices: [] }).grams).toBe(0);
  });
});

describe("the weight", () => {
  it("of a cube with a skin and a loose filling is what one reckons by hand", () => {
    // 40 mm wide, a skin of 0.9 mm, and 15 of 100 inside: 64000 - 38.2³ + 0.15 · 38.2³ mm³ is 16.6 cm³. In PLA that is 20.6 g.
    const { grams, from, to } = weigh(box(40, 40, 40));
    expect(grams / 20.6).toBeCloseTo(1, 1);
    expect(from).toBeLessThan(grams);
    expect(to).toBeGreaterThan(grams);
  });

  it("of a wall that is thinner than its two skins is that of a full one", () => {
    const { grams, from, to, centre } = weigh(box(100, 1.4, 50), 1.24);
    for (const one of [grams, from, to]) expect(one).toBeCloseTo(7 * 1.24, 6);
    expect(centre[2]).toBeCloseTo(25, 6);
  });

  it("lies where the walls are: a thin mast counts for more than its size", () => {
    // Full, its middle would be 30.6 mm high. The middle of its surface is 35.6 mm high, and 35 of 100 of the plastic lie there on top.
    const mast = both(box(60, 60, 60), box(4, 4, 100, [28, 28, 60.01]));
    expect(massOf(mast).centre[2]).toBeCloseTo(30.6, 1);
    expect(weigh(mast).centre[2]).toBeCloseTo(30.6 + 0.35 * 5, 1);
  });

  it("is that of the filament that was chosen", () => {
    expect([{}, { material: "PETG-CF" }, { material: "abs" }, { material: "PLA", density: 1.31 }, { material: "Nylon" }].map(densityOf)).toEqual([1.24, 1.27, 1.04, 1.31, 1.24]);
    expect(weigh(box(40, 40, 40), 1.04).grams / weigh(box(40, 40, 40), 1.24).grams).toBeCloseTo(1.04 / 1.24, 6);
  });

  it("of two parts is that of both, about the middle of both", () => {
    const [low, high] = [box(20, 20, 20), box(20, 20, 20, [0, 0, 20])];
    const of = (mesh: Mesh) => ({ ...massOf(mesh), grams: massOf(mesh).volume });
    const whole = massOf(box(20, 20, 40));
    const all = together([of(low), of(high)]);
    all.centre.forEach((value, axis) => expect(value).toBeCloseTo(whole.centre[axis]!, 6));
    all.spread.forEach((value, slot) => expect(value).toBeCloseTo(whole.spread[slot]!, 5));
  });

  it("is said as a range", () => {
    expect([7.3, 73.4, 734, 0.52].map(roughly)).toEqual([7, 73, 730, 0.5]);
    expect(saysWeight(weigh(box(40, 40, 40)))).toMatch(/^\d+ to \d+ g$/);
    expect(saysWeight(weigh(box(100, 1.4, 50)))).toBe("9 g");
  });
});

describe("tipping", () => {
  it("knows what stands on the ground", () => {
    expect(outline([[0, 0], [4, 0], [2, 0], [4, 4], [0, 4], [2, 2]])).toEqual([[0, 0], [4, 0], [4, 4], [0, 4]]);
    const legs = [[0, 0], [30, 0], [30, 30], [0, 30]].map(([x, y]) => box(4, 4, 20, [x!, y!, 0])).reduce(both);
    expect(footOf(cornersAs(legs, waysToStand(legs)[0]!))).toHaveLength(4);
  });

  it("a cube takes a push of half its weight at the top", () => {
    const { alone, lifts, over, slides } = pushed(body(box(20, 20, 20)), { friction: 0.6 }, 20, RIGHT);
    expect(alone).toBe(false);
    expect(lifts).toBeCloseTo(4, 6); // 8 g · 10 mm / 20 mm
    expect(over).toBeCloseTo(4, 6);
    expect(slides).toBeCloseTo(4.8, 6); // 8 g · 0.6
  });

  it.each([["a wall", 200, 0.8, 100], ["a rail", 400, 1, 10], ["a long plate", 1000, 60, 1]] as const)("%s that is very thin has all its corners, and tips where one reckons by hand", (_, long, wide, high) => {
    const one = body(box(long, wide, high));
    expect(one.corners).toHaveLength(8);
    expect(one.foot).toHaveLength(4);
    expect(pushed(one, GRIPS, high, AWAY).lifts / one.grams).toBeCloseTo(wide / 2 / high, 4);
  });

  it("a cone takes its weight times its foot by its height", () => {
    const one = body(cone(30, 80));
    expect(one.grams).toBeCloseTo((Math.PI * 900 * 80) / 3000, 1); // 75.4 g
    expect(pushed(one, DESK, 80, 1.234).over).toBeCloseTo((one.grams * 30) / 80, 1); // 28.3 g
    expect(easiest(one).any).toBe(true);
  });

  it("a lamp that leans out tips to where it leans, and that is what one reckons by hand", () => {
    // Foot 100 g at 0, post 19 g at -40, head 32 g at 60: its middle is (0 - 760 + 1920) / 151 = 7.68 mm to the right, 42.32 mm from the edge.
    const one = body(lamp());
    // the picture has the middle of the outline at 0, and the lamp reaches from -50 to 80: 15 mm further left
    expect(one.grams).toBeCloseTo(151, 6);
    expect(one.centre[0]).toBeCloseTo(7.68 - 15, 2);
    expect(easiest(one)).toEqual({ towards: 0, any: false });
    expect(pushed(one, DESK, 220, RIGHT).over).toBeCloseTo((151 * 42.32) / 220, 1); // 29 g
    expect(pushed(one, DESK, 220, LEFT).over).toBeCloseTo((151 * 57.68) / 220, 1); // 39.6 g
  });

  it("a lamp that leans out too far falls by itself, and it says to which side", () => {
    const { alone, side } = pushed(body(lamp(260)), DESK, 220, LEFT);
    expect(alone).toBe(true);
    expect(side.out).toEqual([1, 0]);
    expect(side.inside).toBeCloseTo(50 - (32 * 260 - 760) / 151, 1); // 0.07 mm beyond it
  });

  it("a slanted push needs more way to the side that it falls over", () => {
    expect(pushed(body(box(20, 20, 20)), DESK, 20, Math.PI / 6).over).toBeCloseTo((8 * 10) / Math.cos(Math.PI / 6) / 20, 6);
  });

  it("counts what stands on it, and where", () => {
    const thing = (x: number, z: number): Thing => ({ id: "x", says: "a weight", grams: 8, centre: [x, 0, z], corners: [[x, 0, z]] });
    const cube = box(20, 20, 20);
    expect(pushed(body(cube, [thing(0, 30)]), DESK, 20, RIGHT).over).toBeCloseTo(8, 6); // heavier, so it takes more
    expect(pushed(body(cube, [thing(8, 30)]), DESK, 20, RIGHT).over).toBeCloseTo((16 * 6) / 20, 6);
    expect(pushed(body(cube, [thing(30, 30)]), DESK, 20, RIGHT)).toMatchObject({ alone: true, over: 0 });
  });

  it("what is wide at the top leans on it first, and takes more to go right over", () => {
    // A block of 40 x 40 x 20 mm that carries a plate of 100 x 100 x 4 mm, and in its middle a thin mast up to 80 mm.
    const { lifts, over } = pushed(body(mushroom()), GRIPS, 80, RIGHT);
    expect(lifts / body(mushroom()).grams).toBeCloseTo(20 / 80, 4);
    expect(over).toBeGreaterThan(lifts * 1.3);
  });

  it("finds the other sides on which a piece can stand", () => {
    expect(waysToStand(box(20, 20, 20))).toHaveLength(1);
    expect(waysToStand(box(10, 60, 100))).toHaveLength(3);
    expect(waysToStand(cylinder(20, 60, 60))).toHaveLength(1); // on its round side it would roll away
    const lying = body(box(10, 60, 100), [], 1);
    expect(lying.centre[2]).toBeCloseTo(5, 6);
    expect(lying.foot).toHaveLength(4);
  });
});

const mushroom = () => [box(100, 100, 4, [-30, -30, 20.0001]), box(3, 3, 56, [18.5, 18.5, 24.0002])].reduce(both, box(40, 40, 20));

/** A push that doesn't get weaker, at this height. Until it moves for good, or for two seconds. */
function push(one: Body, ground: Ground, high: number, towards: number, grams: number): Table {
  const table = onTable(one, ground);
  const hand: Hand = { on: new Vector3(one.centre[0], one.centre[1], high), to: [1e5 * Math.cos(towards), 1e5 * Math.sin(towards)], strong: grams / one.grams };
  for (let time = 0; time < 2 && table.moved.leans < 0.3 && Math.hypot(...table.moved.way) < 15; time += 0.02) table.go(0.02, hand);
  return table;
}
const settled = (table: Table) => {
  for (let time = 0; time < 12 && !table.rests; time += 0.02) table.go(0.02, null);
  expect(table.rests).toBe(true);
  return table;
};

describe("the hand on the table", () => {
  const SHAPES: [string, Mesh][] = [["a cube", box(40, 40, 40)], ["a tall box", box(20, 60, 100)], ["a cone", cone(30, 80, 90)], ["a lamp", lamp()], ["a cup", cup(70, 95, 3)], ["a flat ring", washer(40, 30, 10, 90)], ["a phone stand", phoneStand()], ["a mushroom", mushroom()]];

  it.each(SHAPES)("moves %s with as much as the sums say, and with less it stands", (_, mesh) => {
    const one = body(mesh);
    for (const ground of [DESK, GRIPS]) {
      for (const high of [one.top, one.top * 0.4]) {
        for (const towards of [RIGHT, 1, AWAY, LEFT, 4]) {
          const { lifts, slides } = pushed(one, ground, high, towards);
          const enough = Math.min(lifts, slides);
          if (enough > 3 * one.grams) continue; // nobody pushes a flat ring over at its edge
          const still = push(one, ground, high, towards, enough * 0.94).moved;
          expect(still.leans).toBeLessThan(0.01);
          expect(Math.hypot(...still.way)).toBeLessThan(0.5);
          const { leans, way } = push(one, ground, high, towards, enough * 1.06).moved;
          if (lifts < slides) expect(leans).toBeGreaterThan(0.05);
          else expect(way[0] * Math.cos(towards) + way[1] * Math.sin(towards)).toBeGreaterThan(5);
        }
      }
    }
  }, 60_000);

  it("lets a tall box fall on its side and lie there, and never through the ground", () => {
    const one = body(box(10, 60, 100));
    const table = push(one, DESK, 100, RIGHT, 0.12 * one.grams);
    for (let time = 0; time < 3; time += 0.02) {
      table.go(0.02, null);
      const pose = table.pose();
      expect(Math.min(...one.corners.map((corner) => new Vector3(...corner).applyMatrix4(pose).z))).toBeGreaterThan(-0.05);
    }
    expect(settled(table).moved.leans).toBeCloseTo(Math.PI / 2, 2);
  });

  it("comes back when one lets go too soon, and goes on when it is over its edge", () => {
    const one = body(box(20, 60, 100)); // it falls from atan(10 / 50) = 11.3 degrees on
    for (const [degrees, falls] of [[8, false], [14, true]] as const) {
      const table = onTable(one, GRIPS);
      for (let to = 0; to < 60 && table.moved.leans < (degrees * Math.PI) / 180; to += 0.2) table.go(0.02, { on: new Vector3(0, 0, 100), to: [to, 0] }); // slowly
      settled(table);
      expect(table.moved.leans > 1).toBe(falls);
    }
  });

  it("held still while it leans, takes as much as the sums say, also when the hand pulls to a corner", () => {
    const one = body(box(20, 60, 100));
    const table = onTable(one, GRIPS);
    const on = new Vector3(0, 0, 80);
    for (let time = 0; time < 3; time += 0.02) table.go(0.02, { on, to: [Math.min(16, 20 * time), Math.min(5, 10 * time)] });
    const [centre, hand] = [new Vector3(...one.centre), on].map((spot) => spot.clone().applyMatrix4(table.pose())) as [Vector3, Vector3];
    expect(table.moved.leans).toBeGreaterThan(0.05);
    expect(table.pull[0]).toBeCloseTo((10 - centre.x) / hand.z, 2); // it turns over its edge at 10 mm
    expect(table.pull[1]).toBeGreaterThan(0.1); // and the ground holds this
  });

  it("turns a long one that is taken at its end, and none that is only taken by its front, and what stands by itself needs no hand", () => {
    const one = body(box(80, 20, 20));
    for (const [on, to, turns] of [[[35, 0, 5], [35, 25], true], [[0, -10, 5], [25, -10], false]] as const) {
      const table = onTable(one, DESK);
      for (let time = 0; time < 1; time += 0.02) table.go(0.02, { on: new Vector3(...on), to });
      expect(table.moved.turned > 0.3).toBe(turns);
    }
    expect(onTable(one, DESK).rests).toBe(true);
    expect(settled(onTable(body(lamp(300)), DESK)).moved.leans).toBeGreaterThan(0.3); // this one falls by itself
  });

  it.each([10, 30, 45, 80])("a wall that is very thin and stands slantwise, by %d degrees, stands as well", (degrees) => {
    const [turn, { vertices, indices }] = [(degrees * Math.PI) / 180, box(200, 0.8, 100)];
    const slanted = Array.from({ length: vertices.length / 3 }, (_, at) => vertices.slice(3 * at, 3 * at + 3) as [number, number, number]).flatMap(([x, y, z]) => [x * Math.cos(turn) - y * Math.sin(turn), x * Math.sin(turn) + y * Math.cos(turn), z]);
    const one = body({ vertices: slanted, indices });
    expect(one.corners).toHaveLength(8);
    expect(one.foot).toHaveLength(4);
  });

  it.each([["a ball", ball(20)], ["a large ball", ball(80, 48)], ["a roll", roll(15, 60)], ["a large roll", roll(60, 200, 90)], ["a cone on its side", cone(30, 80)]])("lets %s come to rest, and only where it stays", (_, mesh) => {
    const one = body(mesh);
    const table = push(one, DESK, one.top, RIGHT, one.grams);
    for (let time = 0; time < 4 && !table.rests; time += 0.02) table.go(0.02, null);
    expect(table.rests).toBe(true); // or the picture is drawn for ever, and the battery is empty
    const lay = table.here();
    table.go(1.5, null);
    expect(table.here().at.distanceTo(lay.at)).toBeLessThan(0.1 * one.top);
  });

  it("looks no longer than a few seconds at what still moves by itself", () => {
    const one = body(box(40, 40, 10));
    const table = onTable(one, { friction: 0 }); // on ice
    for (let time = 0; time < 1; time += 0.02) table.go(0.02, { on: new Vector3(20, 20, 5), to: [1e5, 20] });
    table.go(4, null);
    expect(table.rests).toBe(false);
    table.go(1.1, null);
    expect(table.rests).toBe(true);
  });

  it("goes back to exactly how it stood", () => {
    const one = body(phoneStand());
    const table = settled(push(one, DESK, one.top, AWAY, one.grams));
    const from = table.here();
    for (const share of [0.3, 0.7, 1]) table.back(share, from);
    expect(table.rests).toBe(true);
    expect([table.moved.leans, table.moved.turned, ...table.moved.way].every((one) => Math.abs(one) < 1e-9)).toBe(true);
    table.go(1, null);
    expect(table.moved.leans).toBeLessThan(1e-3);
  });
});

it("draws a stand from its outline with an inside", () => expect(massOf(along(10, [[0, 0], [10, 0], [10, 10], [0, 10]])).volume).toBeCloseTo(1000, 6));
