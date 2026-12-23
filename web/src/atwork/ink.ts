import { AdditiveBlending, BackSide, Color, CustomBlending, DoubleSide, FrontSide, Group, InstancedBufferAttribute, InstancedBufferGeometry, Float32BufferAttribute, Mesh, MaxEquation, NormalBlending, OneFactor, ShaderMaterial, Vector2, type BufferGeometry, type IUniform } from "three";
import type { Stroke } from "./sheet";

/**
 * How everything here is drawn: things with one flat tone and an outline that has the same width everywhere, as in the drawings
 * on the start page, and lines of light on the ground. At night a line is white-hot where the lamp has just been, and cools
 * down to pale blue. By day it is a pencil's.
 */

export interface Ink {
  dark: boolean;
  paper: string;
  shade: string;
  pen: string;
  line: string;
  hot: string;
  brass: string;
  stripe: string;
  visor: string;
  eye: string;
}

export const NIGHT: Ink = { dark: true, paper: "#213264", shade: "#15224a", pen: "#cfd6ea", line: "#8fa9ff", hot: "#ffd27a", brass: "#3a4f8c", stripe: "#afc6dc", visor: "#0b1226", eye: "#ffd866" };
export const DAY: Ink = { dark: false, paper: "#fffdf6", shade: "#f1e9d6", pen: "#6b5a48", line: "#46443c", hot: "#46443c", brass: "#efe3c8", stripe: "#afc6dc", visor: "#3a322a", eye: "#ffd866" };

/** Shared by everything: the size of the picture in its own points, and how many of them make one of the page's. */
export const screen = { uScreen: { value: new Vector2(1, 1) }, uFine: { value: 1 } };

const FLAT_VERTEX = `
  varying vec3 vNormal;
  void main() { vNormal = normalize(normalMatrix * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }`;
const FLAT_FRAGMENT = `
  uniform vec3 uPaper, uShade; varying vec3 vNormal;
  void main() {
    float lit = dot(normalize(vNormal), normalize(vec3(-.45, .75, .5)));
    gl_FragColor = vec4(mix(uShade, uPaper, smoothstep(-.12, .12, lit)), 1.);
    #include <colorspace_fragment>
  }`;
const HULL_VERTEX = `
  uniform vec2 uScreen; uniform float uFine, uWide;
  void main() {
    vec4 at = projectionMatrix * modelViewMatrix * vec4(position, 1.);
    vec2 out_ = (projectionMatrix * vec4(normalize(normalMatrix * normal), 0.)).xy;
    float far = length(out_);
    if (far > 1e-5) at.xy += out_ / far * uWide * uFine * 2. / uScreen * at.w;
    gl_Position = at;
  }`;
const HULL_FRAGMENT = `uniform vec3 uPen; void main() { gl_FragColor = vec4(uPen, 1.);
  #include <colorspace_fragment>
}`;

/** A thing with an outline. The outline is the same shape once more, a little larger and seen from its inside. */
export function drawn(shape: BufferGeometry, paper: string, shade: string, pen: string, wide = 1.5): Group {
  const both = new Group();
  both.add(
    new Mesh(shape, new ShaderMaterial({ uniforms: { uPaper: { value: new Color(paper) }, uShade: { value: new Color(shade) } }, vertexShader: FLAT_VERTEX, fragmentShader: FLAT_FRAGMENT })),
    new Mesh(shape, new ShaderMaterial({ side: BackSide, uniforms: { ...screen, uWide: { value: wide }, uPen: { value: new Color(pen) } }, vertexShader: HULL_VERTEX, fragmentShader: HULL_FRAGMENT })),
  );
  return both;
}

const LINE_VERTEX = `
  uniform vec2 uScreen; uniform float uFine, uTime, uRise, uHalf, uDark;
  attribute vec4 a, b, t; attribute vec4 s;
  varying vec2 vPlace; varying vec4 vRun, vT, vS; varying vec4 vOn; varying float vFar;
  void main() {
    vec4 from = projectionMatrix * modelViewMatrix * vec4(a.x, a.z * uRise + .15, a.y, 1.);
    vec4 to = projectionMatrix * modelViewMatrix * vec4(b.x, b.z * uRise + .15, b.y, 1.);
    vec2 size = uScreen / uFine * .5; // in points of the page
    vec2 p = from.xy / from.w * size, q = to.xy / to.w * size;
    float far = length(q - p);
    vec2 dir = far > 1e-3 ? (q - p) / far : vec2(1., 0.);
    float over = uDark > .5 ? uHalf : 0.; // round ends: they reach over the next piece
    vec2 place = vec2(mix(-over, far + over, position.x), position.y * uHalf);
    // Without the distance in it, everything is as long as it looks.
    gl_Position = vec4((p + dir * place.x + vec2(-dir.y, dir.x) * place.y) / size, mix(from.z / from.w, to.z / to.w, position.x), 1.);
    vPlace = place; vFar = far; vRun = vec4(a.w, b.w, a.z, b.z); vOn = vec4(a.xy, b.xy); vT = t; vS = s;
  }`;
const LINE_FRAGMENT = `
  uniform float uTime, uRise, uGone, uHalf, uSweep, uScan, uHeat, uDark; uniform vec3 uLine, uHot;
  varying vec2 vPlace; varying vec4 vRun, vT, vS, vOn; varying float vFar;
  float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
  void main() {
    float on = vFar > .01 ? clamp(vPlace.x / vFar, 0., 1.) : 0.;
    float vAlong = mix(vRun.x, vRun.y, on), vLift = mix(vRun.z, vRun.w, on);
    float d = length(vec2(vPlace.x - on * vFar, vPlace.y));
    // vT: when it begins, how long it takes, how long it is, when it is wiped. vS: strong, dashed, hidden until it rises.
    float part = clamp((uTime - vT.x) / vT.y, 0., 1.);
    float drawn = (.35 * part + .65 * part * part * (3. - 2. * part)) * vT.z;
    float body = smoothstep(.02, .5, uRise);
    if (vS.z > .5) { if (body <= 0.) discard; } else if (vAlong > drawn + .01) discard;
    float at = vAlong;
    if (vS.y > .5) { float d = mod(at, 9.6); if (d > 6. && (d < 7.4 || d > 8.2)) discard; }
    float passed = uTime - (vT.x + vT.y * vAlong / max(vT.z, .01));
    float hot = vS.z > .5 ? 0. : exp(-max(passed, 0.) / .55) * step(.001, part);
    hot = max(hot, uHeat);
    float gone = 1. - smoothstep(0., .45, uTime - vT.w);
    gone *= smoothstep(uSweep - 5., uSweep + 5., mix(vOn.x, vOn.z, on));
    gone *= mix(1., body, vS.z) * uGone;
    float scan = uRise > .5 ? exp(-pow((vLift - uScan) / 5., 2.)) * step(.1, vLift) : 0.;
    float strong = vS.x;
    // what lies on the ground steps back once the body stands
    if (vLift < .01 && vS.z < .5) strong *= mix(1., vS.y > .5 ? .35 : .5, body);
    if (uDark > .5) {
      float core = exp(-pow(d / .95, 2.));
      float glow = exp(-pow(d / (2.8 + 2.2 * hot * vS.x), 2.));
      vec3 colour = mix(uLine, uHot, clamp(hot + scan * .8, 0., 1.));
      float light = strong * gone * (core * (.72 + .9 * hot + .5 * scan) + glow * (.1 + .5 * hot + .14 * scan));
      gl_FragColor = vec4(colour * light + vec3(core * hot * .5 * gone * strong), 0.);
    } else {
      float rough = .62 + .38 * grain(floor(vec2(vAlong * 5., vPlace.y * 1.4)));
      float core = 1. - smoothstep(.55, 1.15, d);
      gl_FragColor = vec4(uLine, core * rough * strong * gone * (.74 + .2 * hot));
    }
    #include <colorspace_fragment>
  }`;

/** All lines of a sheet, in one go. They appear, cool down, rise and vanish on the graphics card. Nothing is counted here frame by frame. */
export class Lines {
  readonly mesh: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  readonly is: Record<"uTime" | "uRise" | "uGone" | "uSweep" | "uScan" | "uHeat", IUniform<number>>;

  constructor(ink: Ink) {
    this.is = { uTime: { value: 0 }, uRise: { value: 0 }, uGone: { value: 1 }, uSweep: { value: -1000 }, uScan: { value: -100 }, uHeat: { value: 0 } };
    const material = new ShaderMaterial({
      transparent: true, depthWrite: false, side: DoubleSide, premultipliedAlpha: ink.dark,
      // The brightest counts and nothing is added up, so there are no knots where two pieces meet.
      ...(ink.dark ? { blending: CustomBlending, blendEquation: MaxEquation, blendSrc: OneFactor, blendDst: OneFactor } : { blending: NormalBlending }),
      uniforms: { ...screen, ...this.is, uHalf: { value: ink.dark ? 9 : 1.6 }, uDark: { value: ink.dark ? 1 : 0 }, uLine: { value: new Color(ink.line) }, uHot: { value: new Color(ink.hot) } },
      vertexShader: LINE_VERTEX, fragmentShader: LINE_FRAGMENT,
    });
    this.mesh = new Mesh(new InstancedBufferGeometry(), material);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 2;
  }

  put(strokes: readonly Stroke[]) {
    const many = strokes.reduce((sum, stroke) => sum + stroke.points.length - 1, 0);
    const [a, b, t, s] = [new Float32Array(many * 4), new Float32Array(many * 4), new Float32Array(many * 4), new Float32Array(many * 4)];
    let i = 0;
    for (const { points, along, begins, takes, wiped, centre, strong, lift, hidden } of strokes) {
      const long = along.at(-1)!;
      for (let p = 1; p < points.length; p += 1, i += 4) {
        const [from, to] = [long ? along[p - 1]! / long : 0, long ? along[p]! / long : 1];
        a.set([...points[p - 1]!, lift[0] + (lift[1] - lift[0]) * from, along[p - 1]!], i);
        b.set([...points[p]!, lift[0] + (lift[1] - lift[0]) * to, along[p]!], i);
        t.set([begins, takes, long, Math.min(wiped, 1e6)], i);
        s.set([strong, centre ? 1 : 0, hidden ? 1 : 0, 0], i);
      }
    }
    const shape = new InstancedBufferGeometry();
    shape.setAttribute("position", new Float32BufferAttribute([0, -1, 0, 1, -1, 0, 1, 1, 0, 0, 1, 0], 3));
    shape.setIndex([0, 1, 2, 0, 2, 3]);
    for (const [name, values] of [["a", a], ["b", b], ["t", t], ["s", s]] as const) shape.setAttribute(name, new InstancedBufferAttribute(values, 4));
    shape.instanceCount = many;
    this.mesh.geometry.dispose();
    this.mesh.geometry = shape;
  }

  dispose() {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}

const LIGHT_VERTEX = `varying vec3 vNormal, vEye; varying vec2 vAt; void main() { vAt = uv; vNormal = normalize(normalMatrix * normal); vec4 at = modelViewMatrix * vec4(position, 1.); vEye = normalize(-at.xyz); gl_Position = projectionMatrix * at; }`;
const GRAIN = `float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }`;

/** Light that falls on the ground, soft at its edge, or that stands in the air as a cone. A little noise in it keeps rings away. */
export function light(ink: Ink, kind: "ground" | "cone" | "glow", colour = ink.dark ? "#ffc866" : "#f3c95a"): { material: ShaderMaterial; strong: IUniform<number> } {
  const strong = { value: 0 };
  const shape = {
    ground: `float far = length(vAt * 2. - 1.); float lit = pow(max(0., 1. - far), 1.5);`,
    glow: `float far = length(vAt * 2. - 1.); float lit = pow(max(0., 1. - far), 2.4);`,
    cone: `float lit = pow(abs(dot(vNormal, vEye)), 1.35) * pow(vAt.y, 1.1) * .9;`,
  }[kind];
  const material = new ShaderMaterial({
    transparent: true, depthWrite: false, premultipliedAlpha: ink.dark, side: kind === "cone" ? DoubleSide : FrontSide, blending: ink.dark ? AdditiveBlending : NormalBlending,
    uniforms: { uColour: { value: new Color(colour) }, uStrong: strong, uDark: { value: ink.dark ? 1 : 0 } },
    vertexShader: LIGHT_VERTEX,
    fragmentShader: `uniform vec3 uColour; uniform float uStrong, uDark; varying vec3 vNormal, vEye; varying vec2 vAt; ${GRAIN}
      void main() { ${shape} lit *= uStrong; lit = max(0., lit + (grain(gl_FragCoord.xy) - .5) * .004 * smoothstep(0., .02, lit));
        gl_FragColor = uDark > .5 ? vec4(uColour * lit, 0.) : vec4(uColour, lit);
        #include <colorspace_fragment>
      }`,
  });
  return { material, strong };
}
