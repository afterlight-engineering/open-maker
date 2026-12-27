import { Color, DirectionalLight, HemisphereLight, PointLight, SpotLight, Vector3, type Light, type Texture } from "three";
import { asWideAs } from "./soft";
import type { Surfaces } from "./surfaces";

/**
 * The light in a room. By day the sun comes through a window; at night there is our lamp, and the blue of the same window. Each
 * light has a size, so shadows are sharp where things touch and soft further away: `shake` moves every light a little within
 * its size, and many such pictures are put together once nothing moves.
 */

export interface Lights {
  all: Light[];
  /** How bright each is once the room is open. */
  strong: Map<Light, number>;
  around: Texture;
  aroundStrong: number;
  /** For one of many pictures: every light somewhere within its size, and the sky from one side. */
  shake(numbers: (which: number) => number): void;
  /** For a single picture: each light in its middle, and the sky from everywhere. `faint`: the shadow of the moon is drawn anew, too. */
  rest(faint?: boolean): void;
}

/** Where the window is, for the whole house: at the upper left, in front. */
export const SUN = new Vector3(-1, 1.3, 1.05).normalize();
const FAR = 4000;
/** How large the sun looks through a bright window, as its width by how far away it is, and how wide our lamp is in millimetres. */
const [WIDE, BULB] = [0.03, 21];
/** How much of the light from everywhere is kept away by what stands in it. The rest comes back from walls and table. */
const SHADED = 0.78;

export function lightRoom(make: Surfaces, { dark, bulb, aim, small, reach, middle, sun = SUN }: { dark: boolean; bulb: Vector3 | null; aim: Vector3; small: Vector3 | null; reach: number; /** Of the design: the sun falls on it through the middle of a pane. */ middle: Vector3; /** Where the sun comes from, if the window is in the picture: then its own frame throws the shadow. */ sun?: Vector3 }): Lights {
  const strong = new Map<Light, number>();
  const all: Light[] = [];
  const add = <Kind extends Light>(light: Kind, bright: number): Kind => {
    all.push(light);
    strong.set(light, bright);
    return light;
  };
  const shadow = (light: SpotLight | DirectionalLight | PointLight, size: number, near: number, far: number, soft: number) => {
    light.castShadow = true;
    light.shadow.mapSize.set(size, size);
    Object.assign(light.shadow.camera, { near, far });
    light.shadow.radius = soft;
    light.shadow.autoUpdate = false;
    light.shadow.needsUpdate = true;
  };

  // the sun or the moon, through the window
  const window = add(new SpotLight(dark ? "#86a2ff" : "#ffe3b4", 0, 0, Math.atan((reach * 1.02) / FAR), 0, 0), dark ? 0.62 : 6.4);
  window.position.copy(sun).multiplyScalar(FAR).add(middle);
  window.target.position.copy(middle);
  window.target.updateMatrixWorld();
  if (sun === SUN) window.map = make.window;
  shadow(window, 2048, FAR - 1500, FAR + 2200, 2.4);
  window.shadow.normalBias = 0.6;
  window.shadow.bias = -0.0002;
  asWideAs(window, WIDE);
  const from = window.position.clone();

  const sky = dark ? ({ above: "#6a6e9a", below: "#c98d5c", strong: [0.55, 1.25] } as const) : ({ above: "#fff4e2", below: "#d3a679", strong: [1.45, 1.05] } as const);
  const everywhere = add(new HemisphereLight(new Color(sky.above).multiplyScalar(sky.strong[0]), new Color(sky.below).multiplyScalar(sky.strong[1]), 0), 1);
  // the same light, but from one side at a time and with a shadow: together they darken where things touch
  const dome = add(new DirectionalLight("#ffffff", 0), 0);
  shadow(dome, 512, 100, 2600, 3);
  const wide = reach * 0.62;
  Object.assign(dome.shadow.camera, { left: -wide, right: wide, top: wide, bottom: -wide });
  dome.shadow.camera.updateProjectionMatrix();
  dome.shadow.normalBias = 1.4;

  let lamp: SpotLight | null = null;
  if (dark && bulb) {
    lamp = add(new SpotLight("#ffb469", 0, 0, 1.12, 0.55, 2), 520000 * (bulb.length() / 380) ** 2);
    lamp.position.copy(bulb);
    lamp.target.position.copy(aim);
    lamp.target.updateMatrixWorld();
    shadow(lamp, 2048, 12, 1800, 3);
    lamp.shadow.normalBias = 0.8;
    lamp.shadow.bias = -0.0004;
    asWideAs(lamp, BULB / bulb.distanceTo(aim));
  }
  let glow: PointLight | null = null;
  if (small) {
    glow = add(new PointLight("#ffa24a", 0, 0, 2), dark ? 30000 : 7000);
    glow.position.copy(small);
    shadow(glow, 1024, 2, 900, 2);
    glow.shadow.normalBias = 0.3;
    glow.shadow.bias = -0.002;
  }

  const side = new Vector3().crossVectors(sun, new Vector3(0, 1, 0)).normalize();
  const up = new Vector3().crossVectors(side, sun);
  const round = (a: number, b: number): [number, number] => [Math.cos(a * 2 * Math.PI) * Math.sqrt(b), Math.sin(a * 2 * Math.PI) * Math.sqrt(b)];
  const spots = [window, dome, lamp, glow].filter((one) => one !== null);

  return {
    all, strong,
    around: dark ? make.around.night : make.around.day,
    aroundStrong: dark ? 0.55 : 0.5,
    shake(numbers) {
      const [a, b] = round(numbers(0), numbers(1));
      window.position.copy(from).addScaledVector(side, a * WIDE * FAR).addScaledVector(up, b * WIDE * FAR);
      // from everywhere, as evenly as it can be: a spot on a ball around the design
      const [turn, high] = [numbers(2) * 2 * Math.PI, 1 - 2 * numbers(3)];
      const flat = Math.sqrt(1 - high * high);
      dome.position.set(Math.cos(turn) * flat, high, Math.sin(turn) * flat).multiplyScalar(1300);
      dome.color.set(high > 0 ? sky.above : sky.below);
      dome.intensity = 4 * sky.strong[high > 0 ? 0 : 1] * SHADED;
      everywhere.intensity = 1 - SHADED;
      const [c, d] = round(numbers(4), numbers(5));
      if (lamp && bulb) lamp.position.set(bulb.x + c * BULB, bulb.y, bulb.z + d * BULB);
      if (glow && small) glow.position.set(small.x + c * 3, small.y + d * 2, small.z + (numbers(1) - 0.5) * 5);
      for (const one of spots) one.shadow.needsUpdate = true;
    },
    rest(faint = true) {
      window.position.copy(from);
      if (lamp && bulb) lamp.position.copy(bulb);
      if (glow && small) glow.position.copy(small);
      dome.intensity = 0;
      everywhere.intensity = 1;
      for (const one of spots) if (one !== dome && (faint || one !== window || !lamp)) one.shadow.needsUpdate = true;
    },
  };
}
