import { BufferAttribute, CanvasTexture, CatmullRomCurve3, CylinderGeometry, Group, Mesh, PlaneGeometry, Quaternion, Shape, ShapeGeometry, SphereGeometry, SRGBColorSpace, TorusGeometry, Vector3, type BufferGeometry, type Object3D } from "three";
import { bar, block, dice, placed, roundRect, Solids, thick, turned, type Look, type Spot } from "./draw";
import { ball, type Surfaces } from "./surfaces";

/**
 * Things that everybody knows the size of, at their true size in millimetres. Each stands on y = 0 with its middle at 0. All of
 * them are our own, and there is no brand and no real title on any.
 */

export interface Made {
  on: Object3D;
  /** How far it reaches from its middle, for standing beside something, and how high. */
  reach: number;
  high: number;
  /** What it is, with its real size, as one says it: "a phone in its cover, 78 × 163 mm". */
  says: string;
}

const CREAM = "#efe8d8";
const STEEL: Look = { tone: "#c9c9c6", rough: 0.24, metal: 1 };
const BRASS: Look = { tone: "#c49a4e", rough: 0.32, metal: 1 };
const DARK: Look = { tone: "#24262b", rough: 0.5 };

const group = (...all: Object3D[]) => new Group().add(...all);

/* A phone */

export const PHONE = { wide: 78, high: 163, deep: 11 };

/** Its foot is at 0, its back at z = 0 and its screen looks towards +z. */
export function phone(make: Surfaces, dark: boolean): Made {
  const { wide, high, deep } = PHONE;
  const body = new Solids()
    .add(thick(roundRect(wide, high, 13, -wide / 2, 0), deep - 0.4, 2.2), { tone: "#34415c", rough: 0.55, fine: "grain", strong: 0.1 })
    .add(thick(roundRect(wide - 5, high - 5, 11, (5 - wide) / 2, 2.5), 0.7), { tone: "#14161b", rough: 0.12 }, [0, 0, deep - 0.7])
    .add(block(1.2, 20, 3.4, 0.5), { tone: "#2a3550", rough: 0.4 }, [wide / 2, 108, deep / 2])
    .done(make.painted);
  const [across, up] = [wide - 9, high - 9];
  const face = new ShapeGeometry(roundRect(across, up, 9, -across / 2, 0), 8);
  const places = face.getAttribute("uv");
  for (let i = 0; i < places.count; i++) places.setXY(i, places.getX(i) / across + 0.5, places.getY(i) / up);
  const screen = new Mesh(face, make.screen(phoneScreen(dark), dark ? 0.62 : 0.95));
  screen.position.set(0, 4.5, deep + 0.12);
  return { on: group(body, screen), reach: wide / 2, high, says: `a phone in its cover, ${wide} × ${high} mm` };
}

function phoneScreen(dark: boolean): CanvasTexture | null {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [438, 948];
  const on = canvas.getContext("2d");
  if (!on) return null;
  const sky = on.createLinearGradient(0, 0, 0, 948);
  const tones: [number, string][] = dark ? [[0, "#0b1230"], [0.5, "#27356b"], [0.69, "#5c5a8c"], [0.7, "#141d38"], [1, "#0a1022"]] : [[0, "#33406b"], [0.45, "#b98a94"], [0.68, "#f3c08d"], [0.7, "#5f6f5c"], [1, "#39463c"]];
  for (const [at, tone] of tones) sky.addColorStop(at, tone);
  on.fillStyle = sky;
  on.fillRect(0, 0, 438, 948);
  on.fillStyle = dark ? "#e9edff" : "#ffd98a";
  on.beginPath();
  if (dark) on.arc(318, 392, 34, 0, 7);
  else on.arc(219, 654, 86, Math.PI, 0);
  on.fill();
  // hills, one behind the other
  for (const [low, high, tone] of dark ? ([[690, 26, "#1a2547"], [760, 34, "#111a35"]] as const) : ([[690, 26, "#5b6b57"], [770, 34, "#445245"]] as const)) {
    on.fillStyle = tone;
    on.beginPath();
    on.moveTo(0, 948);
    for (let x = 0; x <= 438; x += 6) on.lineTo(x, low + Math.sin(x / 71 + low) * high + Math.sin(x / 31) * high * 0.24);
    on.lineTo(438, 948);
    on.fill();
  }
  on.fillStyle = "#fffdf6";
  on.textAlign = "center";
  on.font = '500 116px "Space Grotesk Variable", "Space Grotesk", sans-serif';
  on.fillText(dark ? "9:40" : "7:20", 219, 256);
  on.font = '400 36px "Space Grotesk Variable", "Space Grotesk", sans-serif';
  on.fillText("Saturday", 219, 132);
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  map.anisotropy = 8;
  return map;
}

/* What stands on a desk */

/** A steel tumbler of chai, 95 high. */
export function tumbler(make: Surfaces): Made {
  const cup: [number, number][] = [[0, 0], [27, 0], [29.5, 1], [30.6, 3.4], [31.2, 8], [35.6, 62], [36.4, 63], [36.6, 65], [35.9, 66], [38, 90], [39.8, 93.2], [40.2, 94.4], [39.6, 95.2], [38.4, 94.8], [37, 91], [35.4, 78], [30, 9], [28, 6], [0, 6]];
  const on = new Solids().add(turned(cup, 64), STEEL).add(turned([[0, 81.6], [33.6, 81.6], [34.6, 82], [35.6, 83]], 48), { tone: "#a9713f", rough: 0.22 });
  // milk that has drawn to the edge
  const foam = dice(5);
  for (let i = 0; i < 26; i++) {
    const [way, far] = [foam() * 6.283, 31.5 + foam() * 2.6];
    on.add(new SphereGeometry(0.7 + foam() * 1.1, 8, 5), { tone: "#dcb58a", rough: 0.35 }, [Math.cos(way) * far, 81.7, Math.sin(way) * far]);
  }
  return { on: on.done(make.painted), reach: 41, high: 95, says: "a tumbler of chai, 95 mm high" };
}

const GREENS = ["#5f7d3a", "#71904a", "#4f6c34", "#86a256"];

/** One leaf, folded a little along its middle, hanging from its stem at 0. */
function leaf(size: number, wide = 1, curl = 1): BufferGeometry {
  const outline = new Shape();
  outline.moveTo(0, 0);
  outline.bezierCurveTo(-0.16 * wide, 0.12, -0.52 * wide, 0.1, -0.5 * wide, -0.24);
  outline.bezierCurveTo(-0.48 * wide, -0.62, -0.12 * wide, -0.78, 0, -1);
  outline.bezierCurveTo(0.12 * wide, -0.78, 0.48 * wide, -0.62, 0.5 * wide, -0.24);
  outline.bezierCurveTo(0.52 * wide, 0.1, 0.16 * wide, 0.12, 0, 0);
  // the outline alone has no middle to fold along, so it is laid over a net
  const [across, along] = [8, 14];
  const net = new PlaneGeometry(1, 1, across, along);
  const [spots, tones] = [net.getAttribute("position"), new Float32Array((across + 1) * (along + 1) * 3)];
  const rim = outline.getPoints(24);
  const half = (y: number) => {
    let most = 0;
    for (let i = 1; i < rim.length; i++) {
      const [a, b] = [rim[i - 1]!, rim[i]!];
      if ((a.y - y) * (b.y - y) > 0 || a.y === b.y) continue;
      most = Math.max(most, Math.abs(a.x + ((b.x - a.x) * (y - a.y)) / (b.y - a.y)));
    }
    return most;
  };
  for (let i = 0; i < spots.count; i++) {
    const [u, v] = [spots.getX(i) * 2, 0.5 - spots.getY(i)];
    const y = 0.085 - v * 1.085;
    const x = u * half(Math.max(-0.999, Math.min(0.084, y)));
    const vein = Math.abs(Math.sin((v * 7 - Math.abs(u) * 1.6) * Math.PI));
    spots.setXYZ(i, x * size, y * size, (Math.abs(x) * 0.42 - y * y * 0.24 * curl + vein * 0.008) * size);
    // lighter along the middle and at the veins
    const light = 1 + 0.34 * Math.max(0, 1 - Math.abs(u) * 5) + (vein < 0.2 ? 0.1 : 0) - 0.12 * Math.abs(u);
    tones.set([light, light, light * 0.94], i * 3);
  }
  net.setAttribute("color", new BufferAttribute(tones, 3));
  net.computeVertexNormals();
  return net;
}

const VINES: Spot[][] = [
  [[0, 20, 0], [2, 90, 1], [6, 146, 3], [30, 206, 14], [70, 226, 26]],
  [[-3, 26, 2], [-4, 96, 0], [-6, 148, 0], [-32, 214, -8], [-46, 262, -4]],
  [[2, 30, -3], [0, 100, -2], [4, 150, 0], [4, 214, 6], [18, 276, 10]],
  [[0, 24, 4], [-2, 100, 4], [-8, 146, 6], [-44, 172, 30], [-74, 142, 44]],
];

/** Leaves along a stem, each on a small stalk of its own. */
function vine(on: Solids, points: Spot[], v: number, parts: number[], size: [number, number], chance: () => number, thickness = 1.5) {
  on.add(bar(points, thickness, { parts: 28, round: 7 }), { tone: "#7c8c52", rough: 0.6 });
  const way = new CatmullRomCurve3(points.map((each) => new Vector3(...each)));
  for (const [i, part] of parts.entries()) {
    const at = way.getPoint(part);
    const side = i % 2 ? 0.75 : -0.75;
    on.add(leaf(size[0] + chance() * (size[1] - size[0])), { tone: GREENS[(v + i) % 4]!, rough: 0.42 }, placed([at.x, at.y, at.z], [-0.5 + i * 0.11, (v * 1.9 + i * 2.3) % 6.28, side + v * 0.1]));
  }
}

/** A money plant in an old bottle of water, about 280 high. */
export function bottlePlant(make: Surfaces): Made {
  const on = new Solids();
  const chance = dice(3);
  for (const [v, points] of VINES.entries()) vine(on, points, v, [0.66, 0.8, 0.92, 1], [44, 64], chance);
  // its roots, in the water
  for (let i = 0; i < 7; i++) on.add(bar([[0, 34, 0], [(chance() - 0.5) * 18, 22, (chance() - 0.5) * 18], [(chance() - 0.5) * 34, 7, (chance() - 0.5) * 34]], 0.6, { parts: 8, round: 5 }), { tone: "#c9b68a", rough: 0.8 });
  const bottle = new Mesh(turned([[0, 0.4], [31, 0.4], [35, 2.4], [36, 6], [36, 80], [34, 89], [27, 99], [17.5, 108], [15, 116], [14.6, 137], [17, 139], [17.4, 143], [16, 146], [13.4, 145]], 56), make.glass);
  const water = new Mesh(turned([[0, 3], [31, 3.4], [33.6, 7], [33.8, 70], [0, 70]], 48), make.water);
  water.renderOrder = 1;
  bottle.renderOrder = 2;
  return { on: group(on.done(make.painted), water, bottle), reach: 40, high: 280, says: "a money plant in a bottle" };
}

const LINEN = ["#8b3a2e", "#d9cdb4", "#2f4a52", "#7a7343", "#b9784a", "#39406b"];

/** Three books in linen, one on the other. No titles: whoever looks may think of their own. */
export function books(make: Surfaces, first = 0): Made {
  const on = new Solids();
  const sizes: [number, number, number, number][] = [[212, 26, 148, 0.05], [198, 19, 132, -0.09], [178, 22, 118, 0.13]];
  let foot = 0;
  for (const [i, [wide, high, deep, turn]] of sizes.entries()) {
    const at = placed([i * 5 - 4, foot, i * -3], [0, turn, 0]);
    const tone = LINEN[(first + i) % LINEN.length]!;
    const cloth: Look = { tone, rough: 0.86, fine: "cloth", strong: 0.42, wide: 48 };
    const put = (geometry: BufferGeometry, look: Look, spot: Spot) => on.add(geometry.translate(...spot), look, at);
    put(block(wide, 2.6, deep, 0.9), cloth, [0, 0, 0]);
    put(block(wide, 2.6, deep, 0.9), cloth, [0, high - 2.6, 0]);
    // the back is round, and looks at us
    put(new CylinderGeometry(high / 2 - 0.1, high / 2 - 0.1, wide, 20, 1, false, -Math.PI / 2, Math.PI).rotateZ(Math.PI / 2).scale(1, 1, 0.34), cloth, [0, high / 2, deep / 2 - 2.4]);
    for (const x of [-0.36, 0.36]) put(new CylinderGeometry(high / 2 + 0.25, high / 2 + 0.25, 3, 20, 1, true, -Math.PI / 2, Math.PI).rotateZ(Math.PI / 2).scale(1, 1, 0.35), { tone: i === 1 ? "#8d6b34" : "#cfae6c", rough: 0.45, metal: 0.6 }, [x * wide, high / 2, deep / 2 - 2.4]);
    put(block(wide - 7, high - 5.4, deep - 6), { tone: "#e9dfc8", rough: 0.95, fine: "wood", strong: 0.24, wide: 40 }, [0, 2.7, -0.5]);
    foot += high;
  }
  return { on: on.done(make.painted), reach: 128, high: foot, says: "three books" };
}

/** A mug as everybody has one, 94 high, half full of tea. */
export function mug(make: Surfaces): Made {
  const glaze: Look = { tone: "#e6dac6", rough: 0.34, fine: "mottled", strong: 0.1, wide: 90 };
  const on = new Solids()
    .add(turned([[0, 2], [27, 2], [28, 0.4], [29, 0], [33, 0], [34.6, 0.6], [38, 4], [40, 10], [41, 18], [42, 40], [42, 91], [41.4, 93.2], [40.2, 94], [39, 93.4], [38.4, 91.6], [38, 40], [36, 16], [30, 8], [0, 7]], 72), glaze)
    .add(turned([[0, 66], [37.6, 66], [38.2, 66.7]], 56), { tone: "#9a5a2c", rough: 0.16 });
  const round: Spot[] = Array.from({ length: 13 }, (_, one) => {
    const angle = -1.25 + (2.5 * one) / 12;
    return [30 + 36 * Math.cos(angle), 50 + 30 * Math.sin(angle), 0];
  });
  // the handle is flatter than it is wide, and grows out of the wall
  on.add(bar(round, 5.6, { parts: 48, round: 16 }).scale(1, 1, 1.35), glaze);
  return { on: on.done(make.painted), reach: 58, high: 94, says: "a mug, 94 mm high" };
}

/** Reading glasses, put down open. */
export function glasses(make: Surfaces): Made {
  const horn: Look = { tone: "#5a3a28", rough: 0.28, fine: "mottled", strong: 0.5, wide: 26 };
  const on = new Solids();
  const lenses = [];
  for (const side of [-1, 1]) {
    const rim = roundRect(52, 40, 15).getSpacedPoints(48).slice(0, -1).map(({ x, y }): Spot => [side * 35 + x, y + 21.8, 0]);
    on.add(bar(rim, 1.8, { closed: true, parts: 96, round: 10 }), horn);
    on.add(bar([[side * 62, 33, -1], [side * 65, 33, -8], [side * 65, 32, -40], [side * 63, 30, -88], [side * 60, 21, -112], [side * 58, 2.4, -132]], 2, { parts: 40, round: 8 }), horn);
    const lens = new Mesh(new ShapeGeometry(roundRect(50, 38, 14), 10), make.glass);
    lens.position.set(side * 35, 21.8, 0.4);
    lenses.push(lens);
  }
  on.add(bar([[-10, 26, 0], [-5, 29.4, 1], [5, 29.4, 1], [10, 26, 0]], 1.8, { parts: 16, round: 10 }), horn);
  return { on: group(on.done(make.painted), ...lenses), reach: 68, high: 43, says: "a pair of glasses" };
}

/** A handwoven mat with stripes at both ends and a fringe. Its top is at y = 0. */
export function mat(make: Surfaces, wide: number, deep: number): Object3D {
  const THICK = 1.4;
  const cotton: Look = { tone: "#efe6d2", rough: 0.96, fine: "cloth", strong: 0.6, wide: 34 };
  const on = new Solids().add(block(wide, THICK, deep, 0.5), cotton, [0, -THICK, 0]);
  for (const side of [-1, 1]) for (const at of [15, 22, 26, 41]) on.add(block(3, 0.3, deep - 0.6), { ...cotton, tone: "#465a85" }, [side * (wide / 2 - at), -0.05, 0]);
  const chance = dice(12);
  const many = Math.round(deep / 5.5);
  for (let one = 0; one < many; one += 1) {
    const z = -deep / 2 + ((one + 0.5) * deep) / many;
    for (const side of [-1, 1]) {
      const [lean, long] = [(chance() - 0.5) * 7, 13 + chance() * 5];
      on.add(bar([[side * (wide / 2 - 1), -THICK / 2, z], [side * (wide / 2 + long * 0.5), -THICK / 2 - 0.1, z + lean * 0.3], [side * (wide / 2 + long), -THICK + 0.6, z + lean]], 0.75, { parts: 6, round: 5 }), { tone: "#e4d8bf", rough: 1 });
    }
  }
  return on.done(make.painted);
}

/** An open notebook would be read; this one is shut, with a ribbon and a pencil on it. */
export function notebook(make: Surfaces): Made {
  const on = new Solids()
    .add(block(148, 1.6, 210, 0.7), { tone: "#5d6538", rough: 0.8, fine: "cloth", strong: 0.32, wide: 48 })
    .add(block(143, 9.4, 205), { tone: "#ece3cd", rough: 0.95, fine: "wood", strong: 0.22, wide: 30 }, [1, 1.5, 0])
    .add(block(148, 1.6, 210, 0.7), { tone: "#5d6538", rough: 0.8, fine: "cloth", strong: 0.32, wide: 48 }, [0, 10.8, 0])
    .add(block(5, 0.5, 222), { tone: "#c9a463", rough: 0.6 }, [34, 12.4, 5]);
  return { on: on.done(make.painted), reach: 129, high: 13, says: "a notebook, 148 × 210 mm" };
}

/* Pens and brushes: each stands on its foot at 0, along Y */

export interface Upright extends Made {
  radius: number;
}

export function pencil(make: Surfaces, tone = "#b8432f", long = 168): Upright {
  const on = new Solids()
    // it stands on its blunt end, with the point up
    .add(new CylinderGeometry(3.75, 3.75, long - 24, 6).toNonIndexed().translate(0, (long - 24) / 2, 0), { tone, rough: 0.35 })
    .add(new CylinderGeometry(1.15, 3.75, 18, 24).translate(0, long - 15, 0), { tone: "#d9b482", rough: 0.8, fine: "wood", strong: 0.4 })
    .add(new CylinderGeometry(0.25, 1.15, 6, 12).translate(0, long - 3, 0), { tone: "#33343a", rough: 0.5 })
    .add(new CylinderGeometry(3.78, 3.78, 4, 6).translate(0, 4, 0), { tone: "#e9dcc0", rough: 0.4 });
  for (const part of [0]) void part;
  return { on: on.done(make.painted), reach: 4, high: long, radius: 3.8, says: `a pencil, ${long} mm` };
}

export function pen(make: Surfaces, tone = "#2b3d6e", long = 142): Upright {
  const on = new Solids()
    .add(turned([[0, 0], [2.6, 0.3], [3.9, 3], [4.05, 10], [4.05, long * 0.6], [3.9, long * 0.6 + 0.6]], 24), { tone, rough: 0.3 })
    .add(turned([[4.06, long * 0.6 + 0.4], [4.06, long * 0.6 + 3.4]], 24), BRASS)
    .add(turned([[4, long * 0.6 + 3.4], [3.95, long * 0.92], [3.4, long - 3], [2.2, long - 0.4], [0, long]], 24), { tone, rough: 0.3 })
    .add(block(2, long * 0.27, 1.3, 0.5), BRASS, [0, long * 0.68, 4.9])
    .add(block(2, 3.4, 2.6, 0.5), BRASS, [0, long * 0.92, 4.1]);
  return { on: on.done(make.painted), reach: 5, high: long, radius: 4.1, says: `a pen, ${long} mm` };
}

export function paintbrush(make: Surfaces): Upright {
  const long = 178;
  const on = new Solids()
    .add(turned([[0, 0], [1.6, 0.6], [2.2, 6], [2.6, 40], [3.7, 96], [3.4, 122], [2.9, 130]], 20), { tone: "#c98a4b", rough: 0.4, fine: "wood", strong: 0.4 })
    .add(turned([[3, 129], [3.3, 131], [3.6, 148]], 20), STEEL)
    .add(turned([[3.5, 147], [4.1, 156], [3, 168], [0.4, long]], 20), { tone: "#5b3f2a", rough: 0.9, fine: "wood", strong: 0.6 });
  return { on: on.done(make.painted), reach: 5, high: long, radius: 4.1, says: `a paintbrush, ${long} mm` };
}

/** Its bristles are up, as it stands to dry. */
export function toothbrush(make: Surfaces): Upright {
  const long = 188;
  const handle = new CatmullRomCurve3([[0, 6, 0], [0.4, 60, 1], [-0.6, 112, -1.2], [0, 150, 0.6], [0, long - 5, 0]].map((each) => new Vector3(...(each as Spot))));
  const thickness = (part: number) => (part < 0.62 ? 5.6 - part * 0.6 : Math.max(2.5, 5.2 - (part - 0.62) * 12));
  const body = bar([[0, 0, 0], [0, 1, 0]], 1, { parts: 60, round: 14 });
  const spots = body.getAttribute("position");
  for (let i = 0; i <= 60; i++)
    for (let j = 0; j <= 14; j++) {
      const at = i * 15 + j;
      const [part, way] = [i / 60, (j / 14) * Math.PI * 2];
      const middle = handle.getPoint(part);
      const wide = thickness(part) * Math.sqrt(Math.max(0, Math.min(1, part * 26, (1 - part) * 34)));
      spots.setXYZ(at, middle.x + Math.cos(way) * wide * (part > 0.8 ? 1.7 : 1), middle.y, middle.z + Math.sin(way) * wide * (part > 0.8 ? 0.8 : 1));
    }
  body.computeVertexNormals();
  const on = new Solids().add(body, { tone: "#d9b98a", rough: 0.6, fine: "wood", strong: 0.35 });
  const chance = dice(9);
  for (let row = 0; row < 9; row++)
    for (const x of [-2.9, -1, 1, 2.9]) on.add(new CylinderGeometry(0.85, 0.75, 10.5 + chance() * 0.7, 6).rotateX(Math.PI / 2), { tone: row % 3 === 1 ? "#6f9a93" : "#f3efe4", rough: 0.8 }, [x, long - 31 + row * 2.9, 6.6]);
  return { on: on.done(make.painted), reach: 13, high: long, radius: 6, says: `a toothbrush, ${long} mm` };
}

/* Small things that lie */

/** A house key and a scooter key on one ring, lying on their back, with their middle at 0: 36 × 66. */
export function keys(make: Surfaces): Made {
  const on = new Solids();
  const dull: Look = { tone: "#b9b7ae", rough: 0.35, metal: 1 };
  const flat = (geometry: BufferGeometry, look: Look, [x, z, turn]: Spot, up = 0) => on.add(geometry.rotateX(-Math.PI / 2), look, placed([x, up, z], [0, turn, 0]));
  on.add(new TorusGeometry(12, 0.9, 10, 40).rotateX(Math.PI / 2), dull, placed([0, 1.6, -20], [0.05, 0, 0]));
  const blade = (long: number, wide: number, cuts: number[]) => {
    const shape = new Shape();
    shape.moveTo(-wide / 2, 0);
    shape.lineTo(-wide / 2, -long);
    shape.lineTo(0, -long - wide * 0.4);
    shape.lineTo(wide / 2, -long);
    for (const [i, cut] of cuts.entries()) {
      const y = -long + ((i + 0.5) / cuts.length) * long * 0.72;
      shape.lineTo(wide / 2 - cut, y);
      shape.lineTo(wide / 2, y + long * 0.05);
    }
    shape.lineTo(wide / 2, 0);
    return shape;
  };
  // the scooter key, with a black grip
  flat(thick(roundRect(21, 30, 7), 7, 1.6), DARK, [-8, 0, -0.18]);
  flat(thick(blade(32, 7, [1.2, 2.4, 1.6, 2.6]), 2, 0.2), dull, [-5.2, 14, -0.18], 2.4);
  // the house key, of brass
  flat(thick(roundRect(23, 22, 9), 2.2, 0.4), BRASS, [11, -1, 0.34]);
  flat(thick(blade(30, 6.4, [1.8, 1, 2.2, 1.4]), 2, 0.2), BRASS, [7.6, 9, 0.34], 0.1);
  return { on: on.done(make.painted), reach: 38, high: 8, says: "a bunch of keys" };
}

/** Two rings that lie, the larger one with a green stone. */
export function ring(make: Surfaces, stone: boolean): Made {
  const [round, thin] = stone ? [9.6, 1.05] : [8.6, 0.95];
  const on = new Solids().add(new TorusGeometry(round, thin, 14, 56).rotateX(Math.PI / 2), { ...BRASS, tone: "#d9b060", rough: 0.16 }, [0, thin, 0]);
  if (stone) on.add(new SphereGeometry(3.1, 6, 5), { tone: "#2f6b57", rough: 0.08 }, [0, 2.9, round + 1.4]).add(new TorusGeometry(2.9, 0.6, 8, 24), { ...BRASS, tone: "#d9b060", rough: 0.16 }, placed([0, 2.6, round + 1.1], [0.3, 0, 0]));
  return { on: on.done(make.painted), reach: round + thin, high: 4, says: "a ring, 19 mm wide" };
}

/** A glass marble with a twist of colour in it. */
export function marble(make: Surfaces, tone: string, radius = 7): Made {
  const twist = new Solids();
  for (let i = 0; i < 3; i++) {
    const way = (i / 3) * Math.PI * 2;
    twist.add(bar(Array.from({ length: 9 }, (_, k): Spot => { const [up, turn] = [(k / 8 - 0.5) * 1.5 * radius, way + (k / 8) * 2.6]; const far = Math.sqrt(Math.max(0, radius * radius * 0.62 - up * up)) * 0.62; return [Math.cos(turn) * far, up, Math.sin(turn) * far]; }), 1.1, { parts: 18, round: 6 }), { tone, rough: 0.3 });
  }
  const core = new Solids().add(ball(radius * 0.99), { tone, rough: 0.05 });
  void core;
  const shell = new Mesh(ball(radius), make.water);
  shell.castShadow = true;
  const on = group(twist.done(make.painted), shell);
  on.quaternion.setFromAxisAngle(new Vector3(1, 0.4, 0.2).normalize(), 0.9);
  return { on, reach: radius, high: 2 * radius, says: `a marble, ${2 * radius} mm` };
}

export const LIGHT = { wide: 37, high: 22 };
/** A tea light with an LED: no flame, so it may stand in plastic. */
export function teaLight(make: Surfaces): Made {
  const on = new Solids()
    .add(turned([[0, 0], [18, 0], [18.5, 0.8], [18.5, 14.4], [17.6, 15.4], [14, 15], [8, 13.6], [0, 13.2]], 48), { tone: "#f0e9da", rough: 0.6 })
    .done(make.painted);
  const flame = new Mesh(turned([[0, 13], [2.6, 14], [3.6, 16.4], [2.9, 19], [1.2, 21.2], [0, 22]], 20), make.glow("#ffb253", 5));
  flame.name = "light";
  return { on: group(on, flame), reach: 19, high: LIGHT.high, says: "an LED tea light, 37 mm wide" };
}

/* Plants for a pot */

/** A rosette of thick leaves, `wide` across. */
export function succulent(make: Surfaces, wide: number): Made {
  const on = new Solids();
  const chance = dice(21);
  const size = wide / 2;
  for (let i = 0; i < 34; i++) {
    const part = i / 33; // from the outside in
    const long = size * (0.98 - part * 0.62);
    const petal = new SphereGeometry(1, 14, 8);
    const spots = petal.getAttribute("position");
    const tones = new Float32Array(spots.count * 3);
    for (let k = 0; k < spots.count; k++) {
      const [x, y, z] = [spots.getX(k), spots.getY(k), spots.getZ(k)];
      const along = (z + 1) / 2;
      const broad = Math.sin(Math.min(1, along * 1.18) * Math.PI * 0.86) * 0.3 + 0.05;
      spots.setXYZ(k, x * broad * long, y * 0.095 * long + (along * along - along * 0.5) * long * 0.2, along * long);
      const tip = Math.max(0, along - 0.72) * 2.2;
      tones.set([1 + tip * 0.7, 1 - tip * 0.32, 1 - tip * 0.12], k * 3);
    }
    petal.setAttribute("color", new BufferAttribute(tones, 3));
    petal.computeVertexNormals();
    on.add(petal, { tone: part > 0.6 ? "#a3ba80" : "#7f9f70", rough: 0.55, fine: "mottled", strong: 0.14 }, placed([0, size * (0.1 + part * 0.24), 0], [-0.12 - part * 1.12, i * 2.39996 + chance() * 0.1, 0]));
  }
  return { on: on.done(make.painted), reach: size, high: size * 0.9, says: "a small succulent" };
}

/** Round leaves on long stalks out of the earth, `wide` across and somewhat higher. */
export function pottedPlant(make: Surfaces, wide: number): Made {
  const on = new Solids();
  const chance = dice(12);
  const many = 17;
  const reach = Math.max(46, wide * 0.92);
  for (let i = 0; i < many; i++) {
    const part = i / (many - 1);
    const way = i * 2.39996;
    const far = reach * (0.2 + 0.8 * Math.sqrt(part));
    const high = reach * (1.62 - part * 0.95) + chance() * 12;
    const start: Spot = [Math.cos(way) * wide * 0.13 * part, -4, Math.sin(way) * wide * 0.13 * part];
    const top = new Vector3(Math.cos(way) * far, high, Math.sin(way) * far);
    on.add(bar([start, [Math.cos(way) * far * 0.36, high * 0.62, Math.sin(way) * far * 0.36], top.toArray()], 1.15, { parts: 16, round: 6 }), { tone: i % 3 ? "#8a9a5a" : "#9a7f5c", rough: 0.6 });
    const size = reach * (0.34 + chance() * 0.14);
    // a leaf hangs outwards from the end of its stalk
    on.add(leaf(size * 1.25, 1.12, 0.8), { tone: GREENS[i % 4]!, rough: 0.4 }, placed(top.toArray(), [-1.12 + part * 0.5 + (chance() - 0.5) * 0.3, Math.PI / 2 - way, 0]));
  }
  return { on: on.done(make.painted), reach: reach * 1.3, high: reach * 1.8, says: "a small plant" };
}

/* Our lamp, the one that stands on the start page */

export interface Lamp extends Made {
  /** Where its bulb is, and what it looks at, when it stands at 0 with its arm towards +x. */
  bulb: Vector3;
  aim: Vector3;
}

export function lamp(make: Surfaces, lit: boolean): Lamp {
  const paint: Look = { tone: CREAM, rough: 0.42 };
  const on = new Solids();
  const [knee, neck] = [new Vector3(-62, 268, 0), new Vector3(104, 372, 0)];
  const foot = new Vector3(0, 40, 0);
  on.add(block(150, 24, 116, 8), paint).add(turned([[0, 24], [27, 24], [27, 27], [24, 30], [9, 31], [9, 40], [0, 40]], 36), BRASS);
  for (const z of [-7, 7]) {
    on.add(bar([[foot.x, foot.y, z], [knee.x, knee.y, z]], 4.2, { parts: 2, round: 14 }), paint);
    on.add(bar([[knee.x, knee.y, z], [neck.x, neck.y, z]], 3.8, { parts: 2, round: 14 }), paint);
  }
  for (const [at, round] of [[foot, 11], [knee, 11], [neck, 9]] as const) on.add(new CylinderGeometry(round, round, 26, 28).rotateX(Math.PI / 2), BRASS, [at.x, at.y, 0]);
  // its shade, which looks down along the arm
  const way = new Vector3(0.34, -1, 0).normalize();
  const turn = new Quaternion().setFromUnitVectors(new Vector3(0, -1, 0), way);
  const head = placed(neck.toArray());
  head.multiply(placed([0, 0, 0]).makeRotationFromQuaternion(turn));
  on.add(turned([[0, 6], [15, 6], [17, 2], [17, -16], [20, -20], [62, -92], [63.4, -92], [63.4, -90.6], [21, -18.4], [18.4, -15], [18.4, 3], [16, 7.6], [0, 7.6]], 56), paint, head);
  on.add(turned([[21.2, -18.8], [22.2, -20.6], [22.6, -21.2]], 40), BRASS, head);
  const body = on.done(make.painted);
  const bulbAt = neck.clone().addScaledVector(way, 76);
  const bulb = new Mesh(ball(24), lit ? make.glow("#ffd59a", 5.5) : make.painted);
  if (!lit) {
    bulb.geometry.dispose();
    const plain = new Solids().add(ball(24), { tone: "#f6f1e6", rough: 0.3 }).done(make.painted);
    plain.position.copy(bulbAt);
    return { on: group(body, plain), reach: 92, high: 400, says: "our lamp", bulb: bulbAt, aim: bulbAt.clone().addScaledVector(way, 100) };
  }
  bulb.position.copy(bulbAt);
  return { on: group(body, bulb), reach: 92, high: 400, says: "our lamp", bulb: bulbAt, aim: bulbAt.clone().addScaledVector(way, 100) };
}
