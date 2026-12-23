import { CapsuleGeometry, CircleGeometry, Color, ConeGeometry, CylinderGeometry, Group, LatheGeometry, Mesh, MeshBasicMaterial, PlaneGeometry, Quaternion, SphereGeometry, TorusGeometry, Vector2, Vector3, type BufferGeometry, type IUniform, type Material, type Object3D } from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { drawn, light, type Ink } from "./ink";

/** The two from the start page, now standing on the ground of the 3D view: the lamp that is a robot arm, and the print head with eyes. */

const UPPER = 68;
const FORE = 62;
const SHOULDER = 17;
const DOWN = new Vector3(0, -1, 0);

/** How far the two rods have to be turned so that the wrist is there. The elbow is always above. */
export function reach(out: number, up: number): { shoulder: number; elbow: number } {
  const far = Math.min(UPPER + FORE - 0.5, Math.max(Math.abs(UPPER - FORE) + 6, Math.hypot(out, up)));
  const way = Math.atan2(up, out);
  const at = Math.acos((UPPER ** 2 + far ** 2 - FORE ** 2) / (2 * UPPER * far));
  const bend = Math.acos((UPPER ** 2 + FORE ** 2 - far ** 2) / (2 * UPPER * FORE));
  return { shoulder: way + at, elbow: bend - Math.PI };
}

const flat = (colour: string) => new MeshBasicMaterial({ color: new Color(colour), toneMapped: false });
const lying = <T extends BufferGeometry>(shape: T): T => {
  shape.rotateX(Math.PI / 2);
  return shape;
};

export class Arm {
  readonly all = new Group();
  /** Where the light falls, and how wide. */
  readonly aim = new Vector3(0, 0, 0);
  wide = 0;
  /** 0 it is off, 1 it shines. */
  on = 0;
  private readonly wrist = new Vector3(-40, 40, 0);
  private readonly speed = new Vector3();
  private readonly turn = new Group();
  private readonly upper = new Group();
  private readonly fore = new Group();
  private readonly shade = new Group();
  private readonly beam: Mesh;
  private readonly spot: Mesh;
  private readonly around: Mesh;
  private readonly bulb: Mesh<BufferGeometry, MeshBasicMaterial>;
  private readonly glow: Mesh;
  private readonly shines: IUniform<number>[];
  private readonly off: Color;
  private readonly lit = new Color("#ffd873");

  private readonly dark: boolean;

  constructor(ink: Ink, readonly foot: Vector3) {
    this.dark = ink.dark;
    const put = (into: Object3D, shape: BufferGeometry, paper = ink.paper, wide = 1.4) => {
      const one = drawn(shape, paper, paper === ink.paper ? ink.shade : paper, ink.pen, wide);
      into.add(one);
      return one;
    };
    // the foot
    const stand = new Group();
    put(stand, new RoundedBoxGeometry(40, 9, 26, 3, 2.4)).position.y = 4.5;
    put(stand, new RoundedBoxGeometry(23, 5, 17, 3, 1.2), ink.brass, 1.2).position.y = 11;
    const stripe = new Mesh(new PlaneGeometry(30, 2.4), flat(ink.stripe));
    stripe.position.set(0, 4.2, 13.1);
    stand.add(stripe);
    this.all.add(stand);
    this.all.position.copy(foot);
    // two rods and their joints
    const joint = (into: Object3D, r: number) => {
      put(into, lying(new CylinderGeometry(r, r, 9, 28)), ink.paper, 1.3);
      for (const side of [-1, 1]) {
        const eye = new Mesh(new CircleGeometry(r * 0.4, 20), flat(ink.pen));
        eye.position.z = side * 4.62;
        if (side < 0) eye.rotation.y = Math.PI;
        const hole = new Mesh(new CircleGeometry(r * 0.24, 20), flat(ink.paper));
        hole.position.z = side * 4.66;
        hole.rotation.y = eye.rotation.y;
        into.add(eye, hole);
      }
    };
    const rod = (long: number, r: number) => {
      const shape = new CapsuleGeometry(r, long, 5, 16);
      shape.rotateZ(-Math.PI / 2);
      shape.translate(long / 2, 0, 0);
      return shape;
    };
    this.turn.position.y = SHOULDER;
    put(this.upper, rod(UPPER, 3.1));
    joint(this.upper, 6);
    this.fore.position.x = UPPER;
    put(this.fore, rod(FORE, 2.6));
    joint(this.fore, 5);
    this.upper.add(this.fore);
    this.turn.add(this.upper);
    this.all.add(this.turn);
    // the shade hangs at the wrist and looks along -y
    const cup = new LatheGeometry([[11.2, -18.4], [11.9, -18.2], [11.6, -17.4], [5.6, 0], [5.5, 1.8], [4.7, 3.9], [3, 5.2], [0, 5.7]].map(([x, y]) => new Vector2(x, y)), 40);
    put(this.shade, cup);
    for (const [y, r] of [[-6.2, 7.62], [-11.6, 9.55]] as const) {
      const ring = new Mesh(lying(new TorusGeometry(r, 0.28, 6, 48)), flat(ink.pen));
      ring.position.y = y;
      this.shade.add(ring);
    }
    this.off = new Color(ink.dark ? "#2a3557" : "#e9e1cd");
    this.bulb = new Mesh(new SphereGeometry(7.4, 28, 18), flat("#ffffff"));
    this.bulb.position.y = -16;
    this.shade.add(this.bulb);
    const halo = light(ink, "glow");
    this.glow = new Mesh(new PlaneGeometry(1, 1), halo.material);
    this.glow.position.y = -19;
    this.shade.add(this.glow);
    this.all.add(this.shade);
    // its light: a cone in the air, the point it draws with, and a soft pool around that
    const [cone, near, far] = [light(ink, "cone"), light(ink, "ground"), light(ink, "ground", ink.dark ? "#4f6fd0" : "#f3c95a")];
    const air = new ConeGeometry(1, 1, 48, 1, true);
    air.translate(0, -0.5, 0);
    this.beam = new Mesh(air, cone.material);
    this.spot = new Mesh(new PlaneGeometry(2, 2), near.material);
    this.around = new Mesh(new PlaneGeometry(2, 2), far.material);
    this.beam.renderOrder = 4;
    this.glow.renderOrder = 5;
    this.shines = [cone.strong, near.strong, far.strong, halo.strong];
  }

  /** What lies on the ground and in the air doesn't belong to the arm's own place. */
  get lights(): Object3D[] {
    this.spot.rotation.x = this.around.rotation.x = -Math.PI / 2;
    this.around.position.y = 0.05;
    this.spot.position.y = 0.1;
    this.around.renderOrder = this.spot.renderOrder = 1;
    return [this.beam, this.around, this.spot];
  }

  /** `rest`: folded up beside its foot, as an unused lamp stands. */
  move(delta: number, rest: number, time: number, camera: Vector3) {
    const { aim, foot, wrist, speed } = this;
    const [dx, dz] = [foot.x - aim.x, foot.z - aim.z];
    const far = Math.max(1, Math.hypot(dx, dz));
    const back = 13 + 8 * this.wide;
    const breath = Math.sin(time * 1.1) * 0.8;
    const goal = scratch.set(aim.x + (dx / far) * back, aim.y + 40 + 13 * this.wide + breath, aim.z + (dz / far) * back);
    goal.lerp(folded.set(foot.x + 30, 38 + breath * 0.5, foot.z + 12), rest);
    // It is pulled there and slowed down, so it swings a little like a real arm.
    const steps = Math.max(1, Math.ceil(delta / 0.012));
    for (let i = 0; i < steps; i += 1) {
      const dt = delta / steps;
      speed.addScaledVector(pull.copy(goal).sub(wrist), 95 * dt).multiplyScalar(Math.exp(-15.5 * dt));
      wrist.addScaledVector(speed, dt);
    }
    const [x, z] = [wrist.x - foot.x, wrist.z - foot.z];
    this.turn.rotation.y = Math.atan2(-z, x);
    const { shoulder, elbow } = reach(Math.hypot(x, z), wrist.y - SHOULDER);
    this.upper.rotation.z = shoulder;
    this.fore.rotation.z = elbow;
    this.all.updateWorldMatrix(true, true);
    // The shade sits at the end of the fore rod, wherever that has come to.
    hand.set(FORE, 0, 0);
    this.all.worldToLocal(this.fore.localToWorld(hand));
    this.shade.position.copy(hand);
    hand.multiplyScalar(this.all.scale.x).add(foot);
    way.copy(aim).lerp(ahead.set(foot.x + 44, 0, foot.z + 20), rest).sub(hand).normalize();
    this.shade.quaternion.setFromUnitVectors(DOWN, way);
    const lit = this.on * (1 - rest);
    this.bulb.material.color.copy(this.off).lerp(this.lit, lit);
    const mouth = light1.copy(way).multiplyScalar(15).add(hand);
    const long = mouth.distanceTo(aim);
    const r = 3.4 + 27 * this.wide;
    this.beam.visible = this.spot.visible = this.around.visible = this.glow.visible = lit > 0.01;
    this.beam.position.copy(mouth);
    this.beam.quaternion.copy(this.shade.quaternion);
    this.beam.scale.set(r, long, r);
    this.spot.position.set(aim.x, 0.1, aim.z);
    this.spot.scale.setScalar(7 + 33 * this.wide);
    this.around.position.set(aim.x, 0.05, aim.z);
    this.around.scale.setScalar(92 + 24 * this.wide);
    this.glow.scale.setScalar(34);
    this.glow.quaternion.copy(this.shade.quaternion).invert().multiply(facing.setFromUnitVectors(FRONT, light2.copy(camera).sub(hand).normalize()));
    const [cone, near, around, halo] = this.shines as [IUniform<number>, IUniform<number>, IUniform<number>, IUniform<number>];
    cone.value = lit * (0.42 - 0.3 * this.wide);
    near.value = lit * (0.9 - 0.76 * this.wide);
    around.value = lit * (this.dark ? 0.2 : 0.1);
    halo.value = lit * 0.85;
  }
}

const FRONT = new Vector3(0, 0, 1);
const [scratch, folded, pull, hand, way, ahead, light1, light2] = [new Vector3(), new Vector3(), new Vector3(), new Vector3(), new Vector3(), new Vector3(), new Vector3(), new Vector3()];
const facing = new Quaternion();

export class Head {
  readonly all = new Group();
  readonly at = new Vector3(60, 40, 10);
  /** Where it wants to be, and what it looks at. */
  readonly goal = new Vector3(60, 40, 10);
  readonly looks = new Vector3();
  /** 1 its nozzle glows. */
  heat = 0;
  /** 1 its eyes are shut. */
  asleep = 0;
  /** How big it is: beside a small design it is small. */
  scale = 1;
  private readonly speed = new Vector3();
  private readonly eyes = new Group();
  private readonly lids: Mesh[] = [];
  private readonly tip: Mesh<BufferGeometry, MeshBasicMaterial>;
  private readonly glow: IUniform<number>;
  private readonly halo: Mesh;
  private readonly look = new Vector2();
  private blink = 2;
  private tilt = 0;
  private readonly cold: Color;
  private readonly hot = new Color("#ffc23a");

  constructor(ink: Ink) {
    const body = new Group();
    const put = (shape: BufferGeometry, y: number, paper = ink.paper, wide = 1.3) => {
      const one = drawn(shape, paper, paper === ink.paper ? ink.shade : paper, ink.pen, wide);
      one.position.y = y;
      body.add(one);
    };
    put(new RoundedBoxGeometry(13, 6, 11, 3, 1.2), 11.6);
    put(new RoundedBoxGeometry(21, 17, 15, 4, 2.2), 1.5);
    const nose = new LatheGeometry([[0, -5.6], [1, -5.6], [1.5, -4], [3.6, -3.2], [4.7, 0], [0, 0]].map(([x, y]) => new Vector2(x, y)), 28);
    put(nose, -7.4, ink.brass, 1.1);
    const visor = drawn(new RoundedBoxGeometry(16.6, 7.6, 1.4, 4, 1.6), ink.visor, ink.visor, ink.pen, 1);
    visor.position.set(0, 3, 7.7);
    body.add(visor);
    for (const x of [-3.7, 3.7]) {
      const eye = new Mesh(new CircleGeometry(1.75, 24), flat(ink.eye));
      eye.position.set(x, 0, 0);
      const around = light(ink, "glow");
      around.strong.value = ink.dark ? 0.75 : 0.5;
      const shine = new Mesh(new PlaneGeometry(9, 9), around.material);
      shine.position.set(x, 0, 0.05);
      shine.renderOrder = 6;
      this.lids.push(eye, shine);
      this.eyes.add(eye, shine);
    }
    this.eyes.position.set(0, 3, 8.6);
    body.add(this.eyes);
    this.cold = new Color(ink.dark ? "#a08a55" : "#c9a45a");
    this.tip = new Mesh(new SphereGeometry(1.15, 14, 10), flat("#ffffff"));
    this.tip.position.y = -13;
    const warm = light(ink, "glow");
    this.glow = warm.strong;
    this.halo = new Mesh(new PlaneGeometry(16, 16), warm.material);
    this.halo.position.y = -13;
    this.halo.renderOrder = 6;
    body.add(this.tip, this.halo);
    this.all.add(body);
  }

  move(delta: number, time: number, camera: Vector3) {
    const { all, at, goal, speed } = this;
    const dt = Math.min(delta, 0.05);
    speed.addScaledVector(pull.copy(goal).sub(at), 26 * dt).multiplyScalar(Math.exp(-8.5 * dt));
    at.addScaledVector(speed, dt);
    all.position.set(at.x, at.y + (Math.sin(time * 1.7) * 1.1 + Math.sin(time * 0.73) * 0.7) * this.scale * (1 - 0.8 * this.asleep), at.z);
    all.scale.setScalar(this.scale);
    // Its face is turned to us, and a good part of the way to what it looks at.
    const toUs = way.copy(camera).sub(at).setY(0).normalize();
    const there = ahead.copy(this.looks).sub(at);
    const flatThere = light1.copy(there).setY(0);
    const near = Math.min(1, flatThere.length() / (12 * this.scale));
    toUs.addScaledVector(flatThere.normalize(), 0.3 * near).normalize();
    const yaw = Math.atan2(toUs.x, toUs.z);
    const turn = Math.atan2(Math.sin(yaw - all.rotation.y), Math.cos(yaw - all.rotation.y));
    all.rotation.y += turn * (1 - Math.exp(-5 * dt));
    // It leans into its way, like something that flies.
    this.tilt += (Math.max(-0.3, Math.min(0.3, -speed.x * 0.006)) - this.tilt) * (1 - Math.exp(-6 * dt));
    all.rotation.z = this.tilt;
    all.rotation.x = 0.1 + this.asleep * 0.12;
    // The eyes go first, as eyes do.
    all.updateMatrixWorld();
    const seen = all.worldToLocal(light2.copy(this.looks)).normalize();
    this.look.lerp(eye.set(Math.max(-1, Math.min(1, seen.x * 1.5)) * 2.05, Math.max(-1, Math.min(1, seen.y * 1.4)) * 1.35), 1 - Math.exp(-14 * dt));
    this.eyes.position.set(this.look.x, 3 + this.look.y, 8.6);
    this.blink -= dt;
    if (this.blink < -0.16) this.blink = Math.random() < 0.22 ? 0.12 : 2.2 + Math.random() * 4.2;
    const shut = Math.max(this.asleep, this.blink < 0 ? 1 - Math.abs((this.blink + 0.08) / 0.08) : 0);
    this.lids.forEach((lid) => lid.scale.setY(Math.max(0.1, 1 - shut)));
    this.tip.material.color.copy(this.cold).lerp(this.hot, this.heat);
    this.glow.value = this.heat * 0.9;
    this.halo.quaternion.copy(all.quaternion).invert().multiply(facing.setFromUnitVectors(FRONT, light1.copy(camera).sub(at).normalize()));
  }
}
const eye = new Vector2();

/** Gives everything back to the graphics card. */
export function dispose(all: Object3D) {
  all.traverse((one) => {
    if (!(one instanceof Mesh)) return;
    (one.geometry as BufferGeometry).dispose();
    (Array.isArray(one.material) ? one.material : [one.material]).forEach((material: Material) => material.dispose());
  });
}

