import {
  AdditiveBlending, BackSide, BoxGeometry, CanvasTexture, Color, DataTexture, DoubleSide, LinearFilter, LinearMipmapLinearFilter, Mesh, MeshBasicMaterial, MeshStandardMaterial, NoColorSpace, NoToneMapping, OrthographicCamera,
  PlaneGeometry, PMREMGenerator, RepeatWrapping, Scene, ShaderMaterial, SphereGeometry, SRGBColorSpace, Vector3, WebGLRenderTarget, type Material, type Texture, type WebGLRenderer,
} from "three";
import { softly } from "./soft";

/**
 * What everything in a room is made of: wood, plaster, cloth, steel, glass and leaves. No picture is loaded for it. The graphics
 * chip draws the few it needs from formulas of our own, once, when the first room opens.
 */

const NOISE = `
  float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
  float noise(vec2 p, vec2 every) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
    vec2 a = mod(i, every), b = mod(i + 1., every);
    return mix(mix(hash(a), hash(vec2(b.x, a.y)), f.x), mix(hash(vec2(a.x, b.y)), hash(b), f.x), f.y);
  }
  float cloud(vec2 p, vec2 every) {
    float sum = 0., strong = .5;
    for (int i = 0; i < 5; i++) { sum += strong * noise(p, every); p = p * 2. + 0.; every *= 2.; strong *= .5; }
    return sum / .97;
  }
`;

/** Four fine structures in one picture of 64 × 64 mm: the fibres of wood, the grain of plaster and clay, a weave, and soft patches. */
const FINE = `
  void main() {
    vec2 p = vUv;
    float fibre = .55 * noise(p * vec2(5., 210.), vec2(5., 210.)) + .3 * noise(p * vec2(13., 420.) + 3., vec2(13., 420.)) + .15 * noise(p * vec2(40., 160.), vec2(40., 160.));
    float grain = .5 * cloud(p * 26., vec2(26.)) + .5 * noise(p * 190., vec2(190.));
    vec2 threads = p * 86.;
    float over = step(.5, fract((floor(threads.x) + floor(threads.y)) * .5));
    vec2 along = abs(fract(threads) - .5) * 2.;
    float weave = mix(1. - along.x * along.x, 1. - along.y * along.y, over) * (.75 + .25 * noise(p * vec2(60.), vec2(60.)));
    float patches = cloud(p * 4., vec2(4.));
    gl_FragColor = vec4(fibre, grain, weave, patches);
  }
`;

/** A table top of planks, 1200 mm along the grain and 600 across. Its colour, and in the last channel how matt it is. */
const WOOD = `
  void main() {
    vec2 p = vUv * vec2(1200., 600.);
    vec2 free = vec2(4096.);
    float plank = floor(p.y / 120.);
    float seed = hash(vec2(plank, 7.3));
    float across = p.y - plank * 120. - 60. + (seed - .5) * 70.;
    float along = p.x + seed * 3000.;
    float bend = cloud(vec2(along * .0022, p.y * .009) + seed * 40., free) - .5;
    float far = across + bend * 78. + 6. * (cloud(vec2(along * .011, p.y * .03) + 9., free) - .5);
    // the year rings, close together at the sides and in long arches in the middle
    float ring = sqrt(far * far + 60. + along * .02) * .145 + bend * 2.2;
    float year = fract(ring);
    float late = smoothstep(.35, .95, year) * (1. - smoothstep(.95, 1., year));
    float fibre = noise(vec2(along * .035, p.y * 2.6), free) * .6 + noise(vec2(along * .09, p.y * 5.5), free) * .4;
    float pore = smoothstep(.74, .92, noise(vec2(along * .05, p.y * 3.4) + 31., free)) * (.35 + .65 * late);
    vec3 light = vec3(.60, .385, .205), dark = vec3(.35, .185, .082);
    vec3 tone = mix(light, dark, late * .42 + (bend + .5) * .22 + (seed - .5) * .16);
    tone *= .88 + .24 * fibre;
    tone = mix(tone, dark * .55, pore * .5);
    float gap = min(p.y - plank * 120., (plank + 1.) * 120. - p.y);
    tone *= mix(.42, 1., smoothstep(.15, 1.1, gap));
    gl_FragColor = vec4(tone, .46 + .2 * late - .1 * fibre + pore * .25);
  }
`;

export interface Surfaces {
  /** Everything that is not see-through: its colour and its look stand in the solid itself (draw.ts). */
  painted: MeshStandardMaterial;
  wood: MeshStandardMaterial;
  glass: MeshStandardMaterial;
  water: MeshStandardMaterial;
  /** Light by day and by night, as it is seen from the middle of a room. */
  around: { day: Texture; night: Texture };
  /** The sun or the moon through a window with bars, with a few leaves in front of it. */
  window: Texture;
  screen(picture: Texture | null, bright: number): Material;
  glow(tone: string, strong: number): Material;
}

/** How far from the design a room can be seen: it grows out of the design as it opens. */
export const reveal = { far: { value: 1e5 }, middle: { value: new Vector3(0, 60, 0) } };

const known = new WeakMap<WebGLRenderer, Surfaces>();
/** What every room on one graphics card uses, so nobody who leaves one gives it back. */
export const forAll = new WeakSet<Material>();
export function surfacesFor(gl: WebGLRenderer): Surfaces {
  const kept = known.get(gl);
  if (kept) return kept;
  const fine = bake(gl, FINE, 512, 512, false);
  const planks = bake(gl, WOOD, 2048, 1024, true);
  const painted = painting(new MeshStandardMaterial({ vertexColors: true, side: DoubleSide }), fine, false);
  const wood = painting(new MeshStandardMaterial({ map: planks, vertexColors: true }), fine, true);
  const made: Surfaces = {
    painted, wood,
    glass: seeThrough(new MeshStandardMaterial({ color: "#dfe9e4", roughness: 0.05, transparent: true, opacity: 0.12, side: DoubleSide, depthWrite: false })),
    water: seeThrough(new MeshStandardMaterial({ color: "#b9d3c8", roughness: 0.05, transparent: true, opacity: 0.3, side: DoubleSide, depthWrite: false })),
    around: { day: surroundings(gl, DAY), night: surroundings(gl, NIGHT) },
    window: windowPicture(),
    screen: (picture, bright) => within(new MeshBasicMaterial({ map: picture, color: new Color("#ffffff").multiplyScalar(bright) })),
    glow: (tone, strong) => within(new MeshBasicMaterial({ color: new Color(tone).multiplyScalar(strong), side: DoubleSide })),
  };
  for (const one of [made.painted, made.wood, made.glass, made.water]) forAll.add(one);
  known.set(gl, made);
  return made;
}

/** Draws a formula into a picture, once. */
function bake(gl: WebGLRenderer, formula: string, wide: number, high: number, colour: boolean): Texture {
  const target = new WebGLRenderTarget(wide, high, { depthBuffer: false, generateMipmaps: true, minFilter: LinearMipmapLinearFilter, magFilter: LinearFilter, wrapS: RepeatWrapping, wrapT: RepeatWrapping, colorSpace: colour ? SRGBColorSpace : NoColorSpace });
  target.texture.anisotropy = Math.min(8, gl.capabilities.getMaxAnisotropy());
  const material = new ShaderMaterial({ vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }", fragmentShader: `varying vec2 vUv; ${NOISE} ${formula}`, depthTest: false, depthWrite: false, toneMapped: false });
  const sheet = new Mesh(new PlaneGeometry(2, 2), material);
  sheet.frustumCulled = false;
  const [before, clear] = [gl.getRenderTarget(), gl.autoClear];
  gl.setRenderTarget(target);
  gl.render(new Scene().add(sheet), new OrthographicCamera());
  gl.setRenderTarget(before);
  gl.autoClear = clear;
  sheet.geometry.dispose();
  material.dispose();
  return target.texture;
}

/** Lets a material be seen only as far as the room is open. */
export function within<Kind extends Material>(material: Kind, name = "flat", more?: (shader: { vertexShader: string; fragmentShader: string; uniforms: Record<string, { value: unknown }> }) => void): Kind {
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, { uFar: reveal.far, uMiddle: reveal.middle });
    shader.vertexShader = shader.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vAt;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvAt = (modelMatrix * vec4(position, 1.)).xyz;");
    shader.fragmentShader = softly(shader.fragmentShader).replace("#include <common>", "#include <common>\nvarying vec3 vAt; uniform float uFar; uniform vec3 uMiddle;").replace("void main() {", "void main() {\n if (distance(vAt, uMiddle) > uFar) discard;");
    more?.(shader);
  };
  material.customProgramCacheKey = () => `room|${name}`;
  return material;
}

/** Colour, roughness and metal from the solid, and the fine structure on it as colour and as relief. */
function painting(material: MeshStandardMaterial, fine: Texture, planks: boolean): MeshStandardMaterial {
  return within(material, planks ? "planks" : "painted", (shader) => {
    shader.uniforms.uFine = { value: fine };
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nattribute vec4 look; attribute vec2 fine; varying vec4 vLook; varying vec2 vFine;")
      .replace("#include <uv_vertex>", `${planks ? "vMapUv = fine * vec2(64. / 1200., 64. / 600.);" : ""}\nvLook = look; vFine = fine;`);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>
        varying vec4 vLook; varying vec2 vFine; uniform sampler2D uFine;
        float fineAt(vec2 uv) { vec4 all = texture2D(uFine, uv); return vLook.z < .5 ? .5 : vLook.z < 1.5 ? all.r : vLook.z < 2.5 ? all.g : vLook.z < 3.5 ? all.b : all.a; }`)
      .replace("#include <map_fragment>", planks ? "vec4 plank = texture2D(map, vMapUv); diffuseColor.rgb *= plank.rgb;" : "")
      .replace("#include <color_fragment>", "#include <color_fragment>\nfloat here = fineAt(vFine);\ndiffuseColor.rgb *= 1. + (here - .5) * vLook.w;")
      .replace("#include <roughnessmap_fragment>", `float roughnessFactor = clamp(${planks ? "plank.a + vLook.x" : "vLook.x"} + (here - .5) * vLook.w * .5, .04, 1.);`)
      .replace("#include <metalnessmap_fragment>", "float metalnessFactor = vLook.y;")
      .replace("#include <normal_fragment_maps>", `
        if (vLook.w > 0.) {
          vec3 dx = dFdx(-vViewPosition), dy = dFdy(-vViewPosition);
          vec3 r1 = cross(dy, normal), r2 = cross(normal, dx);
          float det = dot(dx, r1);
          float hx = fineAt(vFine + dFdx(vFine)) - here, hy = fineAt(vFine + dFdy(vFine)) - here;
          normal = normalize(abs(det) * normal - .32 * vLook.w * sign(det) * (hx * r1 + hy * r2));
        }`);
  });
}

/** Glass and water: clear from the front, and bright at their edges. */
function seeThrough(material: MeshStandardMaterial): MeshStandardMaterial {
  return within(material, "clear", (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace("#include <opaque_fragment>", "float edge = 1. - abs(dot(normalize(vViewPosition), normal));\ndiffuseColor.a = mix(diffuseColor.a, .82, pow(edge, 3.2));\n#include <opaque_fragment>");
  });
}

/** The light around: large bright and dark faces, as steel and glass would see them. */
type Faces = { walls: string; floor: string; roof: string; lights: { at: [number, number, number]; wide: number; high: number; tone: string; strong: number }[] };
const DAY: Faces = {
  walls: "#b7a78f", floor: "#8a6748", roof: "#e9e2d2",
  lights: [
    { at: [-4, 2.2, 3.4], wide: 3.2, high: 3.6, tone: "#f7fbff", strong: 9 },
    { at: [4.6, 1.6, 1], wide: 1.6, high: 3, tone: "#fff0d8", strong: 1.5 },
  ],
};
const NIGHT: Faces = {
  walls: "#0d1530", floor: "#1c1410", roof: "#0a1024",
  lights: [
    { at: [-2.2, 3.2, 0.8], wide: 1.5, high: 1.5, tone: "#ffb566", strong: 7 },
    { at: [4.4, 1.4, 2.2], wide: 1.8, high: 2.6, tone: "#4f72d8", strong: 1.5 },
  ],
};
function surroundings(gl: WebGLRenderer, { walls, floor, roof, lights }: Faces): Texture {
  const scene = new Scene();
  const flat = (tone: string, strong = 1) => new MeshBasicMaterial({ color: new Color(tone).multiplyScalar(strong), side: BackSide });
  const room = new Mesh(new BoxGeometry(12, 7, 12), [flat(walls), flat(walls), flat(roof), flat(floor), flat(walls), flat(walls)]);
  room.position.y = 1.6;
  scene.add(room);
  for (const { at, wide, high, tone, strong } of lights) {
    const light = new Mesh(new PlaneGeometry(wide, high), new MeshBasicMaterial({ color: new Color(tone).multiplyScalar(strong), side: DoubleSide }));
    light.position.set(...at);
    light.lookAt(0, 0, 0);
    scene.add(light);
  }
  const maker = new PMREMGenerator(gl);
  const [mapped, target] = [gl.toneMapping, gl.getRenderTarget()];
  gl.toneMapping = NoToneMapping;
  const made = maker.fromScene(scene, 0.035).texture;
  gl.toneMapping = mapped;
  gl.setRenderTarget(target);
  maker.dispose();
  scene.traverse((one) => {
    if (!(one instanceof Mesh)) return;
    (one.geometry as BoxGeometry).dispose();
    for (const each of [one.material].flat() as Material[]) each.dispose();
  });
  return made;
}

/** A window with four panes, and the shade of a tree beside it. One pane is in the middle of the picture: there the design stands in the sun. As wide as the light itself: 1 is all of it. */
function windowPicture(): Texture {
  const size = 512;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const on = canvas.getContext("2d");
  if (!on) return new DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1);
  on.fillStyle = "#000";
  on.fillRect(0, 0, size, size);
  // soft edges, as the sun is not a point: many panes over one another, each a little smaller
  const pane = (x: number, y: number, wide: number, high: number) => {
    const steps = 5;
    for (let i = 0; i < steps; i++) {
      const inset = i * 0.8 - 2;
      on.fillStyle = `rgba(255,255,255,${1 / (steps - i)})`;
      on.fillRect(x + inset, y + inset, wide - 2 * inset, high - 2 * inset);
    }
  };
  const [pw, ph, post, iron] = [148, 164, 9, 7];
  const [left, top] = [size / 2 - pw / 2 - (pw + post), size / 2 - ph / 2 - (ph + iron)];
  const wide = 2 * pw + post;
  for (const side of [0, 1]) for (const row of [0, 1]) pane(left + side * (pw + post), top + row * (ph + iron), pw, ph);
  // leaves far outside: soft and not quite dark
  let state = 11;
  const chance = () => (state = (state * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 46; i++) {
    const far = chance();
    const [x, y] = [left + wide - 6 - far * 104 + (chance() - 0.5) * 34, top + 4 + far * 74 * chance() + chance() * 34];
    const large = 9 + chance() * 11;
    const shade = on.createRadialGradient(0, 0, large * 0.25, 0, 0, large);
    shade.addColorStop(0, "rgba(0,0,0,0.42)");
    shade.addColorStop(1, "rgba(0,0,0,0)");
    on.save();
    on.translate(x, y);
    on.rotate(chance() * 6.3);
    on.scale(1, 0.55);
    on.fillStyle = shade;
    on.fillRect(-large, -large, 2 * large, 2 * large);
    on.restore();
  }
  const made = new CanvasTexture(canvas);
  made.colorSpace = SRGBColorSpace;
  made.generateMipmaps = false;
  made.minFilter = LinearFilter;
  return made;
}

/** A soft round light, for the air around a lamp. */
export function halo(tone: string, radius: number, strong: number): Mesh {
  const material = new ShaderMaterial({
    transparent: true, depthWrite: false, blending: AdditiveBlending,
    uniforms: { uTone: { value: new Color(tone).multiplyScalar(strong) }, uFar: reveal.far },
    vertexShader: "varying vec2 vAt; void main() { vAt = position.xy; vec4 middle = modelViewMatrix * vec4(0., 0., 0., 1.); middle.xy += position.xy * length(modelMatrix[0].xyz); gl_Position = projectionMatrix * middle; }",
    fragmentShader: `uniform vec3 uTone; uniform float uFar; varying vec2 vAt; void main() { if (uFar < 1e4) discard; float far = length(vAt) / ${radius.toFixed(1)}; float lit = pow(max(0., 1. - far), 2.6); gl_FragColor = vec4(uTone * lit, 1.); }`,
  });
  const mesh = new Mesh(new PlaneGeometry(2 * radius, 2 * radius), material);
  mesh.renderOrder = 5;
  return mesh;
}

export const ball = (radius: number) => new SphereGeometry(radius, 28, 18);
