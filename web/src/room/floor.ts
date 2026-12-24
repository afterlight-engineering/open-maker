import { BoxGeometry, CylinderGeometry, Group, PlaneGeometry } from "three";
import { block, dice, placed, Solids, turned, type Look } from "./draw";
import type { Surfaces } from "./surfaces";

/** A polished stone floor by a wall with lime wash, for what is too large for a desk. The floor is at y = 0. */
export function floor(make: Surfaces, wall: number): Group {
  const lime: Look = { tone: "#e9dcc2", rough: 0.95, fine: "grain", strong: 0.16, wide: 210 };
  const room = new Solids()
    .add(new PlaneGeometry(9000, 3200).translate(0, 1600, wall), lime)
    .add(new PlaneGeometry(6000, 3200).rotateY(Math.PI / 2).translate(-4500, 1600, wall + 3000), lime)
    .add(new PlaneGeometry(6000, 3200).rotateY(-Math.PI / 2).translate(4500, 1600, wall + 3000), lime)
    .add(new PlaneGeometry(9000, 6000).rotateX(-Math.PI / 2).translate(0, 0, wall + 3000), { tone: "#8f8778", rough: 0.42, fine: "mottled", strong: 0.3, wide: 520 })
    .add(new BoxGeometry(9000, 110, 14).translate(0, 55, wall + 7), { tone: "#7d7567", rough: 0.5, fine: "mottled", strong: 0.2, wide: 300 })
    .done(make.painted);
  room.castShadow = false;
  return new Group().add(room);
}

export const POT = { high: 200, wide: 240 };
/** A pot of terracotta with earth in it. */
export function pot(make: Surfaces): Group {
  const { high, wide } = POT;
  const round = wide / 2;
  const clay: Look = { tone: "#b56a48", rough: 0.92, fine: "mottled", strong: 0.4, wide: 160 };
  return new Group().add(new Solids()
    .add(turned([[0, 0], [round * 0.62, 0], [round * 0.66, 4], [round * 0.9, high - 44], [round * 0.9, high - 42], [round, high - 42], [round, high - 3], [round - 3, high], [round - 12, high], [round - 14, high - 4], [round - 16, high - 26]], 64), clay)
    .add(turned([[0, high - 24], [round - 15, high - 26]], 48), { tone: "#4a3426", rough: 1, fine: "mottled", strong: 0.8, wide: 40 })
    .done(make.painted));
}

export const STOOL = { high: 440, wide: 330 };
/** A wooden stool with a woven seat, as high as a chair. */
export function stool(make: Surfaces): Group {
  const { high, wide } = STOOL;
  const wood: Look = { tone: "#c79a6c", rough: 0, fine: "wood", strong: 0.25 };
  const frame = new Solids();
  const foot = wide / 2 - 22;
  // a leg is made lying, as its grain runs along it, and then stood up
  for (const x of [-1, 1]) for (const z of [-1, 1]) frame.add(new CylinderGeometry(17, 13, high, 24).rotateZ(-Math.PI / 2).translate(high / 2, 0, 0), wood, placed([x * foot, 0, z * foot], [0, 0, Math.PI / 2]));
  for (const [up, thin] of [[high - 32, 13], [high * 0.42, 10]] as const) {
    for (const side of [-1, 1]) {
      frame.add(new CylinderGeometry(thin, thin, 2 * foot, 18).rotateZ(Math.PI / 2), wood, [0, up, side * foot]);
      frame.add(new CylinderGeometry(thin, thin, 2 * foot, 18).rotateZ(Math.PI / 2), wood, placed([side * foot, up - 26, 0], [0, Math.PI / 2, 0]));
    }
  }
  const rope = new Solids();
  const chance = dice(31);
  const strands = 34;
  for (let one = 0; one < strands; one += 1) {
    const at = -foot + ((one + 0.5) * 2 * foot) / strands;
    const tone = chance() > 0.5 ? "#d8c39a" : "#cfb789";
    rope.add(new CylinderGeometry(4.4, 4.4, 2 * foot + 24, 10).rotateX(Math.PI / 2), { tone, rough: 0.95, fine: "cloth", strong: 0.5, wide: 24 }, placed([at, high - 14 + (one % 2) * 3, 0], [0, (chance() - 0.5) * 0.01, 0]));
    rope.add(new CylinderGeometry(4.4, 4.4, 2 * foot + 24, 10).rotateZ(Math.PI / 2), { tone, rough: 0.95, fine: "cloth", strong: 0.5, wide: 24 }, [0, high - 13 + ((one + 1) % 2) * 3, at]);
  }
  rope.add(block(2 * foot, 10, 2 * foot, 4), { tone: "#c2ab7c", rough: 1, fine: "cloth", strong: 0.6, wide: 24 }, [0, high - 26, 0]);
  return new Group().add(frame.done(make.wood), rope.done(make.painted));
}
