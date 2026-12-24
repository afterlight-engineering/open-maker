import { Box3, Group, SpotLight, Vector3, type Object3D, type Scene, type Texture, type WebGLRenderer } from "three";
import { DESK, desk } from "../room/desk";
import { floor, POT, pot, STOOL, stool } from "../room/floor";
import { lightRoom, type Lights } from "../room/light";
import { sill, THROUGH } from "../room/sill";
import { surfacesFor, type Surfaces } from "../room/surfaces";
import { books, bottlePlant, glasses, keys, lamp, mat, mug, notebook, pencil, phone, pottedPlant, succulent, tumbler, type Lamp, type Made } from "../room/things";

/** What may stand beside the design, at its true size. It says how large the design is without a word. */
export const BESIDE = ["mug", "books", "glasses", "phone", "tumbler", "notebook", "pencil", "keys", "plant", "succulent"] as const;
export type Beside = (typeof BESIDE)[number];
export type PlaceName = "desk" | "sill" | "floor";
type Turned = [number, number, number];

/** How each of them is put down: nobody lays things straight. */
const MADE: Record<Beside, (make: Surfaces, night: boolean) => { made: Made; turned?: Turned }> = {
  mug: (make) => ({ made: mug(make), turned: [0, -0.5, 0] }),
  books: (make) => ({ made: books(make), turned: [0, 0.35, 0] }),
  glasses: (make) => ({ made: glasses(make), turned: [0, 0.5, 0] }),
  phone: (make, night) => ({ made: phone(make, night), turned: [-Math.PI / 2, 0, -0.22] }),
  tumbler: (make) => ({ made: tumbler(make) }),
  notebook: (make) => ({ made: notebook(make), turned: [0, -0.2, 0] }),
  pencil: (make) => ({ made: pencil(make), turned: [Math.PI / 2, 0, 1.1] }),
  keys: (make) => ({ made: keys(make) }),
  plant: (make) => ({ made: bottlePlant(make) }),
  succulent: (make) => ({ made: potted(make, succulent(make, 74), 0.4) }),
};

export interface Place {
  lights: Lights;
  around: Texture;
}

/** How far the design reaches from where it stands. */
interface Half {
  side: number;
  back: number;
  front: number;
  high: number;
}

const GAP = 26;
/** How thick the mat is. */
const MAT = 1.4;
/** More would hide what it is about. */
const MOST = 4;
const UP = new Vector3(0, 1, 0);

/**
 * The design on a desk by the window, on a mat. Books and what is high stand behind it to the left, what one reaches for lies to the right.
 */
export function placeOnDesk(gl: WebGLRenderer, scene: Scene, night: boolean, half: Half, beside: Beside[], withLamp = true): Place {
  const make = surfacesFor(gl);
  const back = Math.max(half.back, 40);
  const [wide, deep] = [Math.max(300, 2 * half.side + 110), Math.max(210, half.back + half.front + 90)];
  const middle = (half.front - half.back) / 2;
  const sizes = { ...DESK, edge: Math.max(DESK.edge, middle + deep / 2 + 90), wall: Math.min(-255, -(back + 190)) };
  // the mat lies under the design, so everything else is as much lower as the mat is thick
  const room = new Group();
  room.position.y = -MAT;
  const top = desk(make, sizes);
  room.add(top);
  put(scene, mat(make, wide, deep), new Vector3(0, 0, middle));

  const ours = lamp(make, night);
  const stands = new Vector3(-(half.side + 80 + ours.reach), 0, half.front + 5);
  const turned = -0.22; // its arm comes forward, so that its light falls on the front of the design
  ours.on.rotation.y = turned;
  if (withLamp) put(room, ours.on, stands);

  const things = beside.slice(0, MOST).map((one) => ({ name: one, ...MADE[one](make, night) }));
  const atTheBack = (one: (typeof things)[number]) => ["books", "plant", "succulent"].includes(one.name);
  let left = Math.max(half.side * 0.6 + GAP, wide / 2 - 12);
  things.filter(atTheBack).forEach((one) => {
    const [holder, across, along] = laid(one);
    put(room, holder, new Vector3(-left - across / 2, 0, sizes.wall + 22 + along / 2));
    left += across + GAP;
  });
  // two rows to the right of the mat: what stands is behind, what lies is in front of it
  const rows = { behind: wide / 2 + GAP * 0.6, front: wide / 2 + GAP * 0.6 };
  things.filter((one) => !atTheBack(one)).forEach((one) => {
    const [holder, across, along] = laid(one);
    const row = one.made.high > 60 && one.name !== "phone" && one.name !== "pencil" ? "behind" : "front";
    const z = row === "behind" ? middle - deep * 0.3 : Math.min(sizes.edge - 25 - along / 2, middle + deep * 0.22);
    put(room, holder, new Vector3(rows[row] + across / 2, 0, z));
    rows[row] += across + GAP;
  });
  scene.add(room);

  return light(make, scene, night, { lamp: withLamp ? ours : null, stands, turned, middle: new Vector3(0, half.high / 2, middle), reach: 760 });
}

/** On the floor by the wall, beside a stool of the height of a chair, on which our lamp stands. For what is too large for a desk. */
export function placeOnFloor(gl: WebGLRenderer, scene: Scene, night: boolean, half: Half, withLamp = true): Place {
  const make = surfacesFor(gl);
  const [middle, wall] = [(half.front - half.back) / 2, -(half.back + 330)];
  const [wide, deep] = [Math.max(560, 2 * half.side + 240), Math.max(400, half.back + half.front + 200)];
  const room = new Group();
  room.position.y = -MAT;
  room.add(floor(make, wall));
  put(scene, mat(make, wide, deep), new Vector3(0, 0, middle));

  const seat = new Vector3(-(wide / 2 + 70 + STOOL.wide / 2), 0, wall + STOOL.wide / 2 + 60);
  const chair = stool(make);
  chair.rotation.y = 0.18;
  put(room, chair, seat);
  const ours = lamp(make, night);
  const stands = seat.clone().setY(STOOL.high);
  const turned = -0.5;
  ours.on.rotation.y = turned;
  if (withLamp) put(room, ours.on, stands);
  const clay = pot(make);
  const plant = pottedPlant(make, 200);
  put(clay, plant.on, new Vector3(0, POT.high - 25, 0));
  put(room, clay, new Vector3(wide / 2 + 60 + POT.wide / 2, 0, wall + 170));
  scene.add(room);
  return light(make, scene, night, { lamp: withLamp ? ours : null, stands, turned, middle: new Vector3(0, half.high / 2, middle), reach: Math.max(1500, half.high * 2.6) });
}

/** On a deep window sill, with the garden outside. */
export function placeOnSill(gl: WebGLRenderer, scene: Scene, night: boolean, half: Half, beside: Beside[], withLamp = true): Place {
  const make = surfacesFor(gl);
  const window = -(half.back + 120);
  const edge = Math.max(150, half.front + 70);
  const room = new Group().add(sill(make, night, { window, edge }));
  const ours = lamp(make, night);
  const stands = new Vector3(-(half.side + 70 + ours.reach), 0, half.front - 10);
  const turned = -0.12;
  if (night && withLamp) {
    ours.on.rotation.y = turned;
    put(room, ours.on, stands);
  }
  // what stands there is at both sides, a little nearer to the window
  const things = beside.slice(0, MOST).map((one) => MADE[one](make, night));
  const far = [half.side + 46, half.side + 60];
  things.forEach((one, at) => {
    const [holder, across, along] = laid(one);
    const side = night ? 0 : at % 2; // in the evening the lamp stands at the left
    put(room, holder, new Vector3((side ? -1 : 1) * (far[side]! + across / 2), 0, Math.min(edge - 12 - along / 2, one.made.high > 60 ? window + 60 + along / 2 : (window + edge) / 2 + 20)));
    far[side]! += across + GAP;
  });
  scene.add(room);
  return light(make, scene, night, { lamp: withLamp ? ours : null, stands, turned, middle: new Vector3(0, half.high / 2, 0), reach: 1500, sun: THROUGH });
}

function light(make: Surfaces, scene: Scene, night: boolean, { lamp: ours, stands, turned, middle, reach, sun }: { lamp: Lamp | null; stands: Vector3; turned: number; middle: Vector3; reach: number; sun?: Vector3 }): Place {
  const move = (point: Vector3) => point.clone().applyAxisAngle(UP, turned).add(stands);
  const lights = lightRoom(make, { dark: night, bulb: night && ours ? move(ours.bulb) : null, aim: ours ? move(ours.aim) : middle, small: null, reach, middle, ...(sun ? { sun } : {}) });
  for (const one of lights.all) {
    one.intensity = (lights.strong.get(one) ?? 0) * (night && one instanceof SpotLight && one.position.y < 1500 ? 1.9 : 1);
    scene.add(one);
    if ("target" in one) scene.add(one.target as Object3D);
  }
  return { lights, around: lights.around };
}

/** In a pot of its own, for what grows. */
function potted(make: Surfaces, grows: Made, size: number): Made {
  const clay = pot(make);
  clay.scale.setScalar(size);
  grows.on.position.y = (POT.high - 25) * size;
  return { ...grows, on: new Group().add(clay, grows.on), reach: Math.max(grows.reach, (POT.wide / 2) * size), high: POT.high * size + grows.high };
}

/** Turned as it lies there, with its middle at 0 and on the table, and how wide and deep it is then. */
function laid({ made, turned }: { made: Made; turned?: Turned }): [Group, number, number] {
  if (turned) made.on.rotation.set(...turned);
  const { min, max } = new Box3().setFromObject(made.on);
  made.on.position.set(-(min.x + max.x) / 2, -min.y, -(min.z + max.z) / 2);
  return [new Group().add(made.on), max.x - min.x, max.z - min.z];
}

function put(into: Object3D, on: Object3D, at: Vector3) {
  on.position.copy(at);
  into.add(on);
}
