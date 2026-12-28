import {
  ACESFilmicToneMapping, AmbientLight, BackSide, Box3, BufferAttribute, BufferGeometry, Color, DirectionalLight, FrontSide, Group, HalfFloatType, HemisphereLight, Matrix4, Mesh,
  MeshLambertMaterial, MeshPhysicalMaterial, PCFShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, PointLight, Quaternion, Scene, ShaderMaterial, SphereGeometry, SpotLight, Vector2, Vector3, WebGLRenderer, WebGLRenderTarget, type DepthTexture, type Light, type Material, type MeshStandardMaterial,
} from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";
import { toCreasedNormals } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { Fire, VOLUMES, type Blow } from "./fire";
import { softly } from "../room/soft";
import { forAll } from "../room/surfaces";
import type { Eye } from "../viewer/eye";
import { Gather, scattered } from "./gather";
import { placeOnDesk, placeOnFloor, placeOnSill, type Beside, type Place, type PlaceName } from "./place";
import { Spray } from "./spray";
import { follow, rounds, type Track } from "./tracks";
import { boxOf, poseFrom, type Travelling } from "./ways";
import { Snow, Wisps } from "./weather";

export interface Solid extends Travelling {
  corners: Float32Array;
  /** Where its joints, and those that carry it, take it from how it is drawn. */
  bent?: Matrix4;
  /** Where a second size takes it, at even places from its one end to the other: x, y, z and the turn with w first. */
  second?: number[][];
}

export interface Played {
  steps: number;
  stands: number;
  solids: Solid[];
}

export interface Dress {
  hex: string;
  finish?: string;
  /** Which way it was printed, for the bands that wood has in its layers. */
  layers?: number[];
}

/** One stiff solid of the design: the name of its part, and which one of that part it is. */
export type On = [part: string, k: number];
/** When an effect is there: while these two solids are open to each other, or as much as a track says. Without it, always. */
export type When = { open: [On, On] } | { during: Track };

/** Places and lengths are in the design's own millimetres, as the version has it. What is `on` a solid goes along with it. */
export type Effect =
  | { kind: "fire" | "sparks" | "water"; on?: On; at: number[]; towards?: number[]; size: number; strength?: number; when?: When }
  | { kind: "smoke" | "steam"; on?: On; at: number[][]; size: number; strength?: number; when?: When }
  | { kind: "lights"; on?: On; at: number[][]; hexes: string[]; size: number; strength?: number; twinkles?: boolean }
  | { kind: "glow"; part: string; hexes?: string[]; strength?: number; twinkles?: boolean }
  | { kind: "snow"; strength?: number };

/** What is to be seen: numbers and words, no program. An AI may have said it, and then the server has checked it. */
export interface Scenario {
  light: "night" | "day";
  colour: Dress;
  /** The parts that have a colour of their own, by name. */
  parts?: Record<string, Dress>;
  /** Seconds. */
  long: number;
  /** Its last picture is its first. */
  loops?: boolean;
  /** Rounds in a second. */
  speed: Track;
  /** Instead of a speed, one round as it goes and is done again and again: where in it (0 to 1) it is at which second. A spring stops before it snaps. */
  round?: [second: number, share: number][];
  /** Where in the round it begins, from 0 to 1. */
  from?: number;
  /** The second size, from 0 at its one end to 1 at the other. */
  second?: Track;
  effects?: Effect[];
  /** Where it stands, beside things that everybody knows the size of. Without it there is only a light and a floor. */
  place?: PlaceName;
  beside?: Beside[];
  /** `false`: the room has no lamp of its own, as the design is one. */
  lamp?: boolean;
  /** Where the camera is: around it in degrees, how high in degrees, how near (1 just fits), and how far beside the middle it looks. */
  camera: { round: Track; high: Track; near: Track; side?: Track; up?: Track; /** How far the lens is open: what is nearer or further than the middle gets softer. */ open?: number };
}

const UP = new Vector3(0, 1, 0);
/** The shadow that the moon throws is so faint beside that of the lamp that every fourth picture is enough. */
const MOON = 4;
const CREASE = Math.PI / 7;
/** How wide the camera sees, in degrees. */
const FIELD = 28;
const LOOKS = {
  night: {
    back: ["#1b2034", "#07080d"], floor: "#2b2a30", hemi: ["#7c8fcb", "#17161c", 0.36], lamp: ["#ffd9ac", 4.7], rim: ["#8fa8ff", 2.1], side: ["#ff9a48", 0.95], room: 0.13, bloom: 0.2, exposure: 1,
  },
  day: { back: ["#ddd5c2", "#c3bba6"], floor: "#b9b09a", hemi: ["#f1f4ff", "#cbbfa4", 1.05], lamp: ["#ffe9c8", 3.1], rim: ["#ffffff", 0.7], side: ["#ffd9a8", 0.25], room: 0.24, bloom: 0.06, exposure: 0.92 },
} as const;

/** What a surface is like. The words are those of the filament list. */
const FINISHES: Record<string, Partial<Record<"roughness" | "metalness" | "clearcoat" | "specularIntensity", number>>> = {
  // printed plastic shines a little, but its layers scatter it: more, and a black eye turns grey in the sun
  "": { roughness: 0.68, clearcoat: 0, specularIntensity: 0.38 }, silk: { roughness: 0.44, metalness: 0.4, clearcoat: 0.08 }, matte: { roughness: 0.9, clearcoat: 0, specularIntensity: 0.45 }, wood: { roughness: 0.7, clearcoat: 0.12 }, glossy: { roughness: 0.28, metalness: 0.3, clearcoat: 0.6 },
};

/** The surface of a solid with its edges, for as long as somebody has the solid: the same one stands on the next stage, too. */
const edged = new WeakMap<Float32Array, BufferGeometry>();
function surfaceOf(corners: Float32Array): BufferGeometry {
  const kept = edged.get(corners);
  if (kept) return kept;
  const flat = new BufferGeometry();
  flat.setAttribute("position", new BufferAttribute(corners, 3));
  const made = toCreasedNormals(flat, CREASE);
  edged.set(corners, made);
  return made;
}

/** A way with its corners rounded off. A program lets a part set out at full speed; in a picture that is a jerk. Both ends stay where they are. */
function rounded(line: number[][]): number[][] {
  const WIDE = 2;
  const last = line.length - 1;
  // beyond an end it goes on as if it were mirrored there, so the end itself doesn't move
  const at = (one: number) => (one < 0 ? line[0]!.map((value, k) => 2 * value - line[-one]![k]!) : one > last ? line[last]!.map((value, k) => 2 * value - line[2 * last - one]![k]!) : line[one]!);
  if (last < 2 * WIDE) return line;
  return line.map((spot, one) => spot.map((_, k) => {
    let [sum, all] = [0, 0];
    for (let by = -WIDE; by <= WIDE; by += 1) {
      const much = WIDE + 1 - Math.abs(by);
      sum += much * at(one + by)[k]!;
      all += much;
    }
    return sum / all;
  }));
}

/** How high one layer is, and how wide one line. */
const [LAYER, LINE] = [0.2, 0.45];

/**
 * What comes off a printer: fine layers at its sides and lines side by side on top. They are there for whoever comes close, and gone where they
 * would be finer than the picture. Filament with wood in it is lighter and darker as well, layer by layer: on a slope that looks like the grain of a board.
 */
function printed(material: MeshPhysicalMaterial, layers: number[], wood: boolean) {
  material.customProgramCacheKey = () => `printed|${wood}`;
  material.onBeforeCompile = (shader) => {
    const up = new Vector3(...(layers as [number, number, number])).normalize();
    const along = new Vector3(1, 1, 0).addScaledVector(up, -up.dot(new Vector3(1, 1, 0))).normalize();
    Object.assign(shader.uniforms, { uLayers: { value: up }, uLines: { value: along } });
    shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vOwn, vUp, vLine; uniform vec3 uLayers, uLines;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvOwn = position; vUp = normalMatrix * uLayers; vLine = normalMatrix * uLines;");
    shader.fragmentShader = softly(shader.fragmentShader).replace("#include <common>", `#include <common>
        varying vec3 vOwn, vUp, vLine; uniform vec3 uLayers, uLines;
        float bit(float x) { return fract(sin(x * 91.17) * 4375.85); }
        float band(float x) { float i = floor(x), f = fract(x); return mix(bit(i), bit(i + 1.), smoothstep(.2, .8, f)); }`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        vec3 up3 = normalize(vUp);
        float level = abs(dot(normal, up3)), one = dot(vOwn, uLayers) / ${LAYER.toFixed(2)}, two = dot(vOwn, uLines) / ${LINE.toFixed(2)};
        normal = normalize(normal + up3 * sin(one * 6.2832) * .3 * (1. - level) * (1. - smoothstep(.25, .55, fwidth(one)))
          + normalize(vLine) * sin(two * 6.2832) * .1 * smoothstep(.96, .995, level) * (1. - smoothstep(.25, .55, fwidth(two))));`);
    if (wood) shader.fragmentShader = shader.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
        float layer = dot(vOwn, uLayers) + .12 * sin(vOwn.x * .11 + vOwn.z * .07);
        float grain = band(layer * 1.15) * .6 + band(layer * 3.1 + 40.) * .4;
        diffuseColor.rgb *= mix(vec3(.5, .42, .36), vec3(1.22, 1.16, 1.05), grain);`);
  };
}

/**
 * A small stage for one design. Any second of it can be drawn by itself and comes out the same each time: nothing is counted on from
 * the picture before. So it can be played, and it can be saved as a film picture by picture.
 */
export class Theatre {
  readonly camera = new PerspectiveCamera(FIELD, 1, 1, 6000);
  private readonly scene = new Scene();
  /** Another stage on the same canvas can go on with it. */
  readonly renderer: WebGLRenderer;
  private readonly composer: EffectComposer;
  private readonly gather: Gather;
  private readonly model = new Group();
  private readonly travelling: { solid: Solid; second?: number[][] | undefined; mesh: Mesh; pose: ReturnType<typeof poseFrom> }[] = [];
  private readonly fires: Fire[] = [];
  /** What has to be brought up to date for each picture. */
  private readonly effects: ((second: number, on: number, many: number, away: number) => void)[] = [];
  private readonly glowing: { material: MeshPhysicalMaterial; light: PointLight | null; strength: number; often: number; after: number }[] = [];
  private readonly turned: (second: number) => number;
  private readonly timed: (second: number) => number;
  private readonly tracks: Record<"second" | "round" | "high" | "near" | "side" | "up", (second: number) => number>;
  /** How large it is and where its middle is, for each place of the second size. */
  private readonly frames: { middle: Vector3; radius: number }[] = [];
  private readonly radius: number;
  private readonly lamp: SpotLight;
  private readonly lampAt = new Vector3();
  private readonly sky: DirectionalLight;
  private readonly hemisphere: HemisphereLight;
  /** What somebody turned it by with the mouse, on top of the camera's own way. */
  readonly by = { round: 0, high: 0, near: 1 };
  /** Somebody turned it, or looked at another second, since it was last drawn. */
  moved = true;
  /** On its way from where somebody has looked until now, from 0 to 1. */
  from: { eye: Eye; gone: number } | null = null;
  /** Something in it moves by itself. If not, one good picture is enough. */
  readonly moves: boolean;

  turn(round: number, high: number) {
    this.by.round += round;
    if (this.place) this.by.round = Math.min(75 - this.tracks.round(0), Math.max(-65 - this.tracks.round(0), this.by.round)); // behind the wall there is nothing
    this.by.high = Math.min(60, Math.max(-20, this.by.high + high));
    this.moved = true;
  }

  nearer(times: number) {
    this.by.near = Math.min(2.2, Math.max(0.3, this.by.near * times));
    this.moved = true;
  }

  /** What stands over the picture at its sides, in points. The design is in the middle of what is left. */
  private readonly over = { left: 0, right: 0, top: 0, bottom: 0 };
  private place: Place | null = null;
  private now = 0;
  private drawn = 0;
  private exposure = 1;
  private shutter = 0;

  constructor(on: HTMLCanvasElement | WebGLRenderer, played: Played, private readonly says: Scenario) {
    const look = LOOKS[says.light];
    this.renderer = on instanceof WebGLRenderer ? on : new WebGLRenderer({ canvas: on, antialias: false, preserveDrawingBuffer: true, powerPreference: "high-performance" });
    const { renderer, scene, model } = this;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = PCFShadowMap;
    renderer.toneMapping = ACESFilmicToneMapping;
    this.exposure = look.exposure;
    renderer.setClearColor(0x000000, 1);

    const effects = says.effects ?? [];
    const runs = ({ kind, ...more }: Effect) => !(kind === "glow" || kind === "lights") || ("twinkles" in more && more.twinkles === true);
    this.moves = says.speed !== 0 || says.round !== undefined || Array.isArray(says.second) || Object.values(says.camera).some(Array.isArray) || effects.some(runs);
    const { long, loops = false } = says;
    const track = (one: Track) => follow(one, long, loops);
    const { round, high, near, side = 0, up = 0 } = says.camera;
    this.turned = rounds(says.speed, long, loops);
    this.timed = says.round ? follow(says.round, says.round.at(-1)![0], true) : () => 0;
    this.tracks = { second: track(says.second ?? 0), round: track(round), high: track(high), near: track(near), side: track(side), up: track(up) };

    const shades = [0, 0.05, 0.1, 0.03, 0.07];
    const parts = [...new Set(played.solids.map(({ part }) => part))];
    const boxes: Box3[] = [];
    for (const solid of played.solids) {
      const surface = surfaceOf(solid.corners);
      boxes.push(boxOf(solid));
      const own = says.parts?.[solid.part];
      const { hex, finish = "", layers = [0, 0, 1] } = own ?? says.colour;
      // what faces the light throws the shadow. three takes the far side, and then light creeps in under an edge that is broken
      const plastic = new MeshPhysicalMaterial({ color: hex, metalness: 0, clearcoatRoughness: 0.38, shadowSide: FrontSide, ...FINISHES[""], ...FINISHES[finish] });
      if (!own) plastic.color.lerp(new Color("#ffffff"), shades[parts.indexOf(solid.part) % shades.length]!);
      printed(plastic, layers, finish === "wood");
      const mesh = new Mesh(surface, plastic);
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.matrixAutoUpdate = false;
      mesh.frustumCulled = false;
      if (solid.bent) mesh.matrix.copy(solid.bent);
      model.add(mesh);
      this.travelling.push({ solid, second: solid.second && rounded(solid.second), mesh, pose: poseFrom(solid, played) });
    }
    // the program has Z up, the picture Y
    const whole = boxes.reduce((all, one) => all.union(one), new Box3());
    model.rotation.x = -Math.PI / 2;
    model.position.set(-(whole.min.x + whole.max.x) / 2, -whole.min.z, (whole.min.y + whole.max.y) / 2);
    model.updateMatrixWorld(true);
    const spots = Math.max(1, ...played.solids.map(({ second }) => second?.length ?? 1));
    for (let spot = 0; spot < spots; spot += 1) {
      const all = new Box3();
      boxes.forEach((box, one) => {
        const { second, bent } = played.solids[one]!;
        const [x = 0, y = 0, z = 0] = second?.[spot] ?? [];
        const goes = new Vector3(x, y, z);
        all.union(box.clone().translate(bent ? goes.applyMatrix4(new Matrix4().extractRotation(bent)) : goes));
      });
      const size = all.getSize(new Vector3());
      this.frames.push({ middle: all.getCenter(new Vector3()).applyMatrix4(model.matrixWorld), radius: size.length() / 2 });
    }
    this.radius = this.frames[0]!.radius;
    scene.add(model);

    this.lamp = new SpotLight(look.lamp[0], 0, 0, 0.62, 0.85, 0);
    this.sky = new DirectionalLight(look.hemi[0], 0);
    this.hemisphere = new HemisphereLight(look.hemi[0], look.hemi[1], look.hemi[2]);
    if (says.place) {
      const { min, max } = whole.clone().applyMatrix4(model.matrixWorld);
      const half = { side: Math.max(-min.x, max.x), back: -min.z, front: max.z, high: max.y };
      const night = says.light === "night";
      this.place = says.place === "floor" ? placeOnFloor(renderer, scene, night, half, says.lamp) : says.place === "sill" ? placeOnSill(renderer, scene, night, half, says.beside ?? [], says.lamp) : placeOnDesk(renderer, scene, night, half, says.beside ?? [], says.lamp);
      scene.environment = this.place.around;
      if (says.light === "day") this.exposure = 0.8;
      scene.environmentIntensity = this.place.lights.aroundStrong * (says.light === "night" ? 1.7 : 1);
    } else this.surroundings(look);

    for (const effect of effects) this.bring(effect, look);

    this.composer = new EffectComposer(renderer, new WebGLRenderTarget(1, 1, { type: HalfFloatType }));
    this.gather = new Gather(this.camera, (_, one, many) => this.take(one, many), (_, depth) => this.volumes(depth));
    this.composer.addPass(this.gather);
    // only lamps and fire shine over their edge. A white cloth in the sun would lie like fog over everything near it
    if (says.light === "night" || effects.length) this.composer.addPass(new UnrealBloomPass(new Vector2(256, 256), look.bloom, 0.55, says.light === "night" ? 3.4 : 6));
    this.composer.addPass(new OutputPass());
  }

  private bring(effect: Effect, look: (typeof LOOKS)["night" | "day"]) {
    const { scene, model, says, radius } = this;
    const night = says.light === "night";
    const { long } = says;
    const { strength = 1 } = effect;
    switch (effect.kind) {
      case "fire": {
        const [x = 0, y = 0, z = 0] = effect.towards ?? [0, 0, 1];
        const way = new Vector3(x, y, z).normalize();
        const fire = new Fire(effect.size, this.blows(effect.when), 1 - Math.abs(way.z), !night);
        // its own x blows along `towards`, its own y is up in the world
        const beside = new Vector3().crossVectors(way, new Vector3(0, 0, 1));
        if (beside.lengthSq() < 1e-4) beside.set(0, 1, 0);
        beside.normalize();
        const at = new Matrix4().makeBasis(way, new Vector3().crossVectors(beside, way), beside).setPosition(...(effect.at as [number, number, number]));
        const pose = this.goes(effect.on);
        this.fires.push(fire);
        fire.matrixAutoUpdate = false;
        model.add(fire);
        this.effects.push((second) => {
          pose(second, fire.matrix).multiply(at);
          fire.matrixWorldNeedsUpdate = true;
          fire.at(second, this.camera.position, (night ? 0.2 : 0.14) * strength);
        });
        break;
      }
      case "sparks":
      case "water": {
        const [x = 0, y = 0, z = 0] = effect.towards ?? [0, 0, 1];
        const [pose, step, way] = [this.goes(effect.on), new Matrix4(), new Vector3(x, y, z).normalize()];
        const spray = new Spray(effect.kind, effect.size, long, (second, at, towards) => {
          pose(second, step).premultiply(model.matrixWorld);
          at.fromArray(effect.at).applyMatrix4(step);
          towards.copy(way).transformDirection(step);
        }, this.blows(effect.when));
        scene.add(spray);
        this.effects.push((second) => spray.at(second));
        break;
      }
      case "smoke":
      case "steam": {
        const [pose, step] = [this.goes(effect.on), new Matrix4()];
        const places = effect.at.map((one) => (second: number, into: Vector3) => into.fromArray(one).applyMatrix4(pose(second, step).premultiply(model.matrixWorld)));
        const colour = effect.kind === "steam" ? (night ? "#8d97ad" : "#ffffff") : night ? "#4a5063" : "#8d8a82";
        const wisps = new Wisps(places, effect.size, long, this.blows(effect.when), colour, (night ? 0.2 : 0.16) * strength);
        scene.add(wisps);
        this.effects.push((second) => wisps.at(second));
        break;
      }
      case "snow": {
        const snow = new Snow(radius, long, strength, new Color(look.lamp[0]), new Color(look.hemi[0]));
        scene.add(snow);
        this.effects.push((_, on, many, away) => snow.at(on / long, this.lamp.position, this.lamp.target.position, many > 1 ? this.lens : 0, away));
        break;
      }
      case "glow":
        for (const { solid, mesh } of this.travelling) {
          if (solid.part !== effect.part) continue;
          const [group, pose] = [new Group(), this.goes([solid.part, solid.k])];
          const middle = boxOf({ corners: solid.corners }).getCenter(new Vector3()).toArray();
          this.lightUp(middle, mesh, mesh.material as MeshPhysicalMaterial, { hex: effect.hexes?.[0] ?? "#ffc36b", strength: 2.4 * strength, twinkles: effect.twinkles ?? false }, group);
          this.carried(group, pose);
        }
        break;
      case "lights": {
        const [group, bulb, pose] = [new Group(), new SphereGeometry(effect.size / 2, 20, 14), this.goes(effect.on)];
        effect.at.forEach((one, k) => {
          const hex = effect.hexes[k % effect.hexes.length]!;
          const material = new MeshPhysicalMaterial({ color: hex, roughness: 0.3 });
          const mesh = new Mesh(bulb, material);
          mesh.position.fromArray(one);
          group.add(mesh);
          this.lightUp(one, mesh, material, { hex, strength: 3 * strength, twinkles: effect.twinkles ?? false }, group);
        });
        this.carried(group, pose);
        break;
      }
    }
  }

  /** It goes along with what carries it. */
  private carried(group: Group, pose: ReturnType<Theatre["goes"]>) {
    group.matrixAutoUpdate = false;
    this.model.add(group);
    this.effects.push((second) => {
      pose(second, group.matrix);
      group.matrixWorldNeedsUpdate = true;
    });
  }

  /** Where a solid has gone at any second, seen from how it is drawn, also when it is bent or pulled apart. */
  private goes(on: On | undefined): (second: number, into: Matrix4) => Matrix4 {
    const found = on ? this.travelling.find(({ solid }) => solid.part === on[0] && solid.k === on[1]) : undefined;
    if (!found) return (_, into) => into.identity();
    return (second, into) => {
      found.pose(this.share(second), into);
      if (found.second) into.premultiply(this.along(found.solid, found.second, this.apart(second)));
      return found.solid.bent ? into.premultiply(found.solid.bent) : into;
    };
  }

  /** How much of an effect there is, from 0 to 1. */
  private blows(when: When | undefined): Blow {
    if (!when) return () => 1;
    if ("during" in when) {
      const much = follow(when.during, this.says.long, this.says.loops);
      return (second) => Math.min(1, Math.max(0, much(this.wrapped(second))));
    }
    return this.opening(this.goes(when.open[0]), this.goes(when.open[1]));
  }

  private lightUp(middle: number[], mesh: Mesh, material: MeshPhysicalMaterial, { hex, strength, twinkles }: { hex: string; strength: number; twinkles?: boolean }, into: Group) {
    material.emissive.set(hex);
    mesh.castShadow = false;
    // a few of them light what is around them, the others only shine: each lamp costs time in every picture
    const light = this.glowing.filter((one) => one.light).length < 8 ? new PointLight(hex, 0, 0, 1.7) : null;
    if (light) into.add(light.translateX(middle[0]!).translateY(middle[1]!).translateZ(middle[2]!));
    const one = this.glowing.length;
    this.glowing.push({ material, light, strength, often: twinkles ? Math.max(1, Math.round((this.says.long / 3) * (0.7 + scattered(one, 3)))) : 0, after: scattered(one, 2) * 2 * Math.PI });
  }

  /** From 0 to 1, how far one solid has opened from the other, at any second. */
  private opening(jaw: ReturnType<Theatre["goes"]>, head: ReturnType<Theatre["goes"]>): Blow {
    const FINE = 240;
    const [a, b, none] = [new Matrix4(), new Matrix4(), new Quaternion()];
    const { long } = this.says;
    // over one round if it goes steadily, or over the whole scene
    const round = this.says.round ? this.says.round.at(-1)![0] : typeof this.says.speed === "number" && this.says.speed > 0 ? Math.min(long, 1 / this.says.speed) : long;
    const turns = Array.from({ length: FINE }, (_, one) => {
      jaw((one / FINE) * round, a);
      head((one / FINE) * round, b);
      const turn = new Quaternion().setFromRotationMatrix(b.invert().multiply(a));
      return turn.dot(none) < 0 ? turn.set(-turn.x, -turn.y, -turn.z, -turn.w) : turn;
    });
    const widest = turns.reduce((most, one) => (Math.abs(one.w) < Math.abs(most.w) ? one : most));
    const about = new Vector3(widest.x, widest.y, widest.z).normalize();
    const angles = turns.map((one) => 2 * Math.atan2(new Vector3(one.x, one.y, one.z).dot(about), one.w));
    const [low, high] = [Math.min(...angles), Math.max(...angles)];
    // open is where it is for less of the round
    const mean = angles.reduce((sum, one) => sum + one, 0) / FINE;
    const open = angles.map((one) => (mean - low < high - mean ? one - low : high - one) / (high - low || 1));
    return (second) => {
      const at = ((((second / round) % 1) + 1) % 1) * FINE;
      const [one, next] = [open[Math.floor(at) % FINE]!, open[(Math.floor(at) + 1) % FINE]!];
      const over = Math.min(1, Math.max(0, (one + (next - one) * (at % 1) - 0.52) / 0.26));
      return over * over * (3 - 2 * over);
    };
  }

  private wrapped(second: number): number {
    const { long, loops } = this.says;
    return loops ? ((second % long) + long) % long : Math.min(long, Math.max(0, second));
  }

  private apart(second: number): number {
    return Math.min(1, Math.max(0, this.tracks.second(this.wrapped(second))));
  }

  /** Where in its round it is, from 0 to 1. Before the beginning and after the end it goes on as fast as there. */
  private share(second: number): number {
    const { long, loops, from = 0, round } = this.says;
    if (round) {
      const lasts = round.at(-1)![0];
      return this.timed(((second % lasts) + lasts) % lasts) % 1;
    }
    const once = loops ? ((second % long) + long) % long : second;
    const at = from + this.turned(once) + (once < 0 ? once * this.turned(0.05) * 20 : 0);
    return ((at % 1) + 1) % 1;
  }

  private surroundings(look: (typeof LOOKS)["night" | "day"]) {
    const { scene, radius, renderer } = this;
    const { middle } = this.frames[0]!;
    const room = new PMREMGenerator(renderer);
    scene.environment = room.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = look.room;
    const [top, foot] = look.back.map((one) => new Color(one)) as [Color, Color];
    const sky = new Mesh(new SphereGeometry(radius * 30, 48, 24), new ShaderMaterial({
      side: BackSide, depthWrite: false, uniforms: { uTop: { value: foot }, uGlow: { value: top } },
      vertexShader: "varying vec3 vAt; void main() { vAt = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
      fragmentShader: `uniform vec3 uTop, uGlow; varying vec3 vAt; float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
        void main() { float up = vAt.y; vec3 c = mix(uGlow, uTop, smoothstep(-.05, .55, abs(up - .06))); gl_FragColor = vec4(c + (grain(gl_FragCoord.xy) - .5) * .006, 1.); }`,
    }));
    const floor = new Mesh(new PlaneGeometry(radius * 60, radius * 60), new MeshLambertMaterial({ color: look.floor }));
    // it goes over into the back without an edge
    (floor.material as MeshLambertMaterial).onBeforeCompile = (shader) => {
      shader.uniforms.uFar = { value: radius };
      shader.uniforms.uBack = { value: top };
      shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vOn;").replace("#include <project_vertex>", "#include <project_vertex>\nvOn = (modelMatrix * vec4(transformed, 1.)).xyz;");
      shader.fragmentShader = shader.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vOn; uniform float uFar; uniform vec3 uBack;")
        .replace("#include <opaque_fragment>", "outgoingLight = mix(outgoingLight, uBack, smoothstep(1.6, 8., length(vOn.xz) / uFar));\n#include <opaque_fragment>");
    };
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.05;
    floor.receiveShadow = true;

    // the lamp stands to the left in front and high, and lights a round place on the floor
    const { lamp } = this;
    this.lampAt.set(-1.5, 2.6, 1.9).multiplyScalar(radius * 1.5).add(middle);
    lamp.intensity = look.lamp[1];
    lamp.castShadow = true;
    lamp.shadow.mapSize.set(2048, 2048);
    lamp.shadow.radius = 4;
    lamp.shadow.normalBias = 0.5;
    lamp.shadow.camera.near = radius;
    lamp.shadow.camera.far = radius * 12;
    // from behind and high: lower, whatever lies flat would mirror it into the camera
    const rim = new DirectionalLight(look.rim[0], look.rim[1]);
    rim.position.set(1.5, 1.9, -1.7).multiplyScalar(radius * 2).add(middle);
    rim.target.position.copy(middle);
    const side = new DirectionalLight(look.side[0], look.side[1]);
    side.position.set(2.2, 0.35, 0.7).multiplyScalar(radius * 2).add(middle);
    side.target.position.copy(middle);
    const { sky: above } = this;
    above.castShadow = true;
    above.shadow.mapSize.set(1024, 1024);
    above.shadow.radius = 3;
    above.shadow.normalBias = 0.8;
    above.visible = false;
    scene.add(sky, floor, lamp, lamp.target, rim, rim.target, side, side.target, above, above.target, this.hemisphere, new AmbientLight("#ffffff", 0.02));
  }

  size(width: number, height: number, pixels = 1, over: Partial<Theatre["over"]> = {}, corners = true) {
    this.gather.withCorners = corners;
    Object.assign(this.over, { left: 0, right: 0, top: 0, bottom: 0 }, over);
    this.renderer.setPixelRatio(pixels);
    this.renderer.setSize(width, height, false);
    this.composer.setPixelRatio(pixels);
    this.composer.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  /** Gives back what it took from the graphics card, but for what the `next` stage goes on with. */
  dispose(next?: Theatre) {
    const stays = new Set(next?.travelling.map(({ mesh }) => mesh.geometry));
    this.scene.traverse((one) => {
      if (one instanceof Mesh) {
        if (!stays.has(one.geometry as BufferGeometry)) (one.geometry as BufferGeometry).dispose();
        for (const material of [one.material].flat() as Material[]) {
          if (next && forAll.has(material)) continue;
          (material as MeshStandardMaterial).map?.dispose();
          material.dispose();
        }
      } else if ("isLight" in one) (one as Light).dispose(); // and its shadow
    });
    this.gather.dispose();
    for (const pass of this.composer.passes) pass.dispose();
    this.composer.dispose();
    if (!this.place) this.scene.environment?.dispose();
    if (next) return;
    this.renderer.dispose();
    this.renderer.forceContextLoss(); // as in show.ts: each saved film has a stage of its own
  }

  /** The graphics card gets everything ready for it, while something else is still drawn. Without this it would do so with the first picture, and everybody waits. */
  async ready() {
    const { renderer, scene, camera, gather } = this;
    const before = renderer.getRenderTarget();
    renderer.setRenderTarget(gather.one); // what is drawn there needs other programs than what is drawn on the screen
    const done = renderer.compileAsync(scene, camera);
    renderer.setRenderTarget(before);
    await done;
  }

  /** Draws the picture of this second. `many`: out of how many it is put together. `shutter`: for how many seconds each stands open. */
  draw(second: number, many = 1, shutter = 0) {
    this.now = second;
    this.moved = false;
    this.shutter = shutter;
    this.gather.many = many;
    this.renderer.toneMappingExposure = this.exposure;
    this.sky.visible = many > 1;
    const { hemi } = LOOKS[this.says.light];
    this.hemisphere.intensity = hemi[2] * (many > 1 ? 0.3 : 1);
    this.sky.intensity = hemi[2] * 2.1;
    this.composer.render();
  }

  /** How wide the lens is, in millimetres of the scene. */
  private get lens() {
    return (this.says.camera.open ?? 0) * this.radius * 0.05;
  }

  private readonly step = new Matrix4();
  private readonly spun = new Quaternion();
  private readonly other = new Quaternion();
  private readonly aim = new Vector3();
  private readonly eye = new Vector3();

  /** One of the pictures that a picture is put together from. */
  private take(one: number, many: number) {
    const { says, camera, model, renderer } = this;
    const second = this.now + (many > 1 ? ((one + 0.5) / many - 0.5) * this.shutter : 0);
    const on = this.wrapped(second);
    const round = this.share(second);
    const apart = this.apart(second);
    for (const { solid, second: line, mesh, pose } of this.travelling) {
      pose(round, mesh.matrix);
      if (line) mesh.matrix.premultiply(this.along(solid, line, apart));
      if (solid.bent) mesh.matrix.premultiply(solid.bent);
      mesh.matrixWorldNeedsUpdate = true;
    }

    // the camera, a little beside the middle of its lens each time
    const { middle, radius } = this.frame(on);
    const [turn, up] = [((this.tracks.round(on) + this.by.round) * Math.PI) / 180, (Math.min(80, Math.max(-2, this.tracks.high(on) + this.by.high)) * Math.PI) / 180];
    const { x: width, y: height } = renderer.getSize(new Vector2());
    const { left, right, top, bottom } = this.over;
    const [free, tall] = [Math.max(80, width - left - right), Math.max(80, height - top - bottom)];
    const fits = Math.max(height / tall, (1.05 * height) / free);
    const away = (radius * this.tracks.near(on) * this.by.near * fits) / Math.tan((FIELD * Math.PI) / 360);
    this.eye.set(Math.sin(turn) * Math.cos(up), Math.sin(up), Math.cos(turn) * Math.cos(up)).multiplyScalar(away);
    const beside = new Vector3().crossVectors(UP, this.eye).normalize();
    this.aim.copy(middle).addScaledVector(beside, this.tracks.side(on) * radius).addScaledVector(UP, this.tracks.up(on) * radius);
    this.eye.add(this.aim);
    let [aside, lower] = [(right - left) / 2, (bottom - top) / 2];
    let field = FIELD;
    if (this.from) { // it is still on its way from the other view
      const { eye, gone } = this.from;
      this.eye.lerpVectors(eye.position, this.eye, gone);
      this.aim.lerpVectors(eye.target, this.aim, gone);
      [aside, lower] = [eye.aside.x + (aside - eye.aside.x) * gone, eye.aside.y + (lower - eye.aside.y) * gone];
      field = eye.field + (field - eye.field) * gone;
    }
    camera.fov = field;
    camera.near = Math.max(1, away * 0.03); // the floor before one's feet is in the picture, too
    camera.far = away + radius * 60;
    camera.position.copy(this.eye);
    camera.up.copy(UP);
    camera.lookAt(this.aim);
    const [across, down] = [aside, lower];
    if (many > 1) {
      const point = 1 / renderer.getPixelRatio();
      const [x, y] = [(scattered(one, 2) - 0.5) * point, (scattered(one, 3) - 0.5) * point];
      const [wide, about] = [Math.sqrt(scattered(one, 5)) * this.lens, scattered(one, 7) * 2 * Math.PI];
      const high = new Vector3().crossVectors(camera.position.clone().sub(this.aim), beside).normalize();
      camera.position.addScaledVector(beside, wide * Math.cos(about)).addScaledVector(high, wide * Math.sin(about));
      camera.lookAt(this.aim);
      camera.setViewOffset(width, height, across + x, down + y, width, height);
    } else camera.setViewOffset(width, height, across, down, width, height);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();

    if (this.place) {
      if (many > 1) this.place.lights.shake((which) => scattered(one, [11, 13, 2, 3, 17, 19][which] ?? 7));
      else this.place.lights.rest(this.drawn++ % MOON === 0);
    }
    // the lamp is as wide as a real one, and light comes from all over the sky
    const { lamp, sky } = this;
    lamp.target.position.set(middle.x, middle.y * 0.8, middle.z);
    lamp.position.copy(this.lampAt).add(middle).sub(this.frames[0]!.middle);
    lamp.angle = Math.atan((radius * (says.light === "night" ? 1.35 : 5)) / lamp.position.distanceTo(lamp.target.position));
    if (many > 1) {
      const [wide, about] = [Math.sqrt(scattered(one, 11)) * this.radius * 0.34, scattered(one, 13) * 2 * Math.PI];
      lamp.position.x += wide * Math.cos(about);
      lamp.position.z += wide * Math.sin(about);
      const [high, way] = [Math.sqrt(1 - scattered(one, 3) * 0.96), scattered(one, 2) * 2 * Math.PI];
      const flat = Math.sqrt(1 - high * high);
      sky.position.set(flat * Math.cos(way), high, flat * Math.sin(way)).multiplyScalar(radius * 4).add(middle);
      sky.target.position.copy(middle);
      const reach = radius * 1.15;
      Object.assign(sky.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, near: radius, far: radius * 8 });
      sky.shadow.camera.updateProjectionMatrix();
    }

    model.updateMatrixWorld();
    for (const effect of this.effects) effect(second, on, many, away);
    for (const { material, light, strength, often, after } of this.glowing) {
      const now = strength * (often ? 0.72 + 0.28 * Math.sin((2 * Math.PI * often * on) / says.long + after) : 1);
      material.emissiveIntensity = now;
      if (light) light.intensity = now * this.radius ** 1.7 * 0.045;
    }
    renderer.render(this.scene, camera);
  }

  private volumes(depth: DepthTexture) {
    if (!this.fires.length) return;
    const { renderer, scene, camera } = this;
    const { width, height } = depth.image as { width: number; height: number };
    for (const fire of this.fires) fire.before(depth, width, height, camera);
    const shadows = renderer.shadowMap.autoUpdate;
    renderer.shadowMap.autoUpdate = false;
    camera.layers.set(VOLUMES);
    renderer.render(scene, camera);
    camera.layers.set(0);
    renderer.shadowMap.autoUpdate = shadows;
  }

  /** Where the second size has taken a solid. */
  private along({ middle }: Solid, spots: number[][], share: number): Matrix4 {
    const at = share * (spots.length - 1);
    const low = Math.min(spots.length - 2, Math.floor(at));
    const [a, b, s] = [spots[low]!, spots[low + 1]!, at - low];
    const [x, y, z] = [0, 1, 2].map((one) => a[one]! + (b[one]! - a[one]!) * s) as [number, number, number];
    this.spun.set(a[4]!, a[5]!, a[6]!, a[3]!).slerp(this.other.set(b[4]!, b[5]!, b[6]!, b[3]!), s);
    const [mx, my, mz] = middle as [number, number, number];
    const held = this.aim.set(-mx, -my, -mz).applyQuaternion(this.spun);
    return this.step.makeRotationFromQuaternion(this.spun).setPosition(held.x + mx + x, held.y + my + y, held.z + mz + z);
  }

  /** What the camera has to hold: it sees ahead for a second, so that it goes along calmly when the parts set out one after the other. */
  private frame(on: number): { middle: Vector3; radius: number } {
    const { frames, says } = this;
    if (frames.length === 1) return frames[0]!;
    const middle = new Vector3();
    let [radius, sum] = [0, 0];
    for (let one = -8; one <= 8; one += 1) {
      const then = on + one * 0.12;
      const at = Math.min(1, Math.max(0, this.tracks.second(says.loops ? ((then % says.long) + says.long) % says.long : then))) * (frames.length - 1);
      const low = Math.min(frames.length - 2, Math.floor(at));
      const [a, b, s] = [frames[low]!, frames[low + 1]!, at - low];
      const much = 1 - Math.abs(one) / 9;
      middle.addScaledVector(a.middle, much * (1 - s)).addScaledVector(b.middle, much * s);
      radius += much * (a.radius + (b.radius - a.radius) * s);
      sum += much;
    }
    return { middle: middle.divideScalar(sum), radius: radius / sum };
  }
}
