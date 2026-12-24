import {
  AdditiveBlending, BackSide, BoxGeometry, BufferAttribute, Color, CustomBlending, DoubleSide, Group, InstancedBufferAttribute, InstancedBufferGeometry,
  Matrix4, Mesh, OneFactor, OneMinusSrcAlphaFactor, PlaneGeometry, PointLight, ShaderMaterial, Vector2, Vector3, type PerspectiveCamera, type Texture,
} from "three";

/** A flame is drawn after everything else and by itself: it looks up how far away the rest is. */
export const VOLUMES = 1;

/** How strong it blows at this second, from 0 to 1. Everything about the fire follows from it, so any moment can be drawn by itself. */
export type Blow = (second: number) => number;

const NOISE = `
  float hash(vec3 p) { p = fract(p * 0.3183099 + vec3(.1, .2, .3)); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float noise(vec3 x) {
    vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z);
  }
  float fbm(vec3 p) { float s = 0., a = .5; for (int i = 0; i < 4; i++) { s += a * noise(p); p = p * 2.03 + 7.1; a *= .5; } return s; }
`;

/** So many moments of the past lie along the flame: what is far out left the mouth longest ago. */
const PAST = 16;
/** How long the flame needs from the mouth to its end, in seconds. */
const FLIGHT = 0.42;

/**
 * A flame that blows along x: a volume that each pixel looks through, not a cloud of dots. Hot and nearly white at the mouth, then
 * yellow, orange and red, torn at its end, and it rises as it slows down.
 */
export class Fire extends Group {
  readonly light = new PointLight("#ff7a22", 0, 0, 1.6);
  private readonly flame: ShaderMaterial;
  private readonly sparks: Sparks;
  private readonly smoke: Smoke;
  private readonly eye = new Vector3();
  private readonly back = new Matrix4();
  readonly long: number;

  /** `rise`: how much it bends upwards. A flame that blows straight up hardly does. `day`: before a bright wall a flame has to be denser to be seen as one. */
  constructor(long: number, private readonly blow: Blow, rise = 1, day = false) {
    super();
    this.long = long;
    const size = new Vector3(long * 1.15, long * 0.9, long * 0.66);
    const middle = new Vector3(size.x / 2 - long * 0.04, long * 0.16, 0);
    this.flame = new ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uPast: { value: new Array(PAST).fill(0) }, uLong: { value: long }, uRise: { value: rise }, uDense: { value: day ? 46 : 15 }, uBright: { value: day ? 1.5 : 1 }, uEye: { value: this.eye }, uDepth: { value: null }, uSize: { value: new Vector2(1, 1) }, uSees: { value: new Vector2(1, 1000) }, uForward: { value: new Vector3() }, uLow: { value: middle.clone().addScaledVector(size, -0.5) }, uHigh: { value: middle.clone().addScaledVector(size, 0.5) } },
      transparent: true, depthWrite: false, depthTest: false, side: BackSide, blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor,
      vertexShader: "varying vec3 vAt; void main() { vAt = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
      fragmentShader: `${NOISE}
        uniform float uTime, uLong, uRise, uDense, uBright; uniform float uPast[${PAST}]; uniform vec3 uEye, uLow, uHigh, uForward; uniform sampler2D uDepth; uniform vec2 uSize, uSees; varying vec3 vAt;
        float past(float s) { float x = clamp(s, 0., 1.) * float(${PAST - 1}); int i = int(x); float f = fract(x); float a = uPast[i]; float b = uPast[min(i + 1, ${PAST - 1})]; return mix(a, b, f); }
        // how much burns here, and how hot it is
        vec2 burns(vec3 p) {
          float s = p.x / uLong;
          if (s < -.03 || s > 1.08) return vec2(0.);
          float blows = past(s);
          if (blows < .01) return vec2(0.);
          float t = uTime;
          vec3 q = p / uLong;
          vec3 drift = vec3(t * 2.35, 0., 0.);
          float slow = fbm(q * vec3(3.2, 4.5, 4.5) - drift * 1.15);
          float fine = fbm(q * vec3(8., 13., 13.) - drift * 3.1 + slow * 2.2);
          vec2 mid = vec2(.33 * uRise * s * s + .1 * s * (slow - .45), .16 * s * (fbm(vec3(s * 3. - t * 2.5, 4., t)) - .47));
          float wide = (.032 + .2 * pow(max(s, 0.), .82)) * mix(.55, 1., blows);
          float d = length((q.yz - mid) * vec2(1., 1.08)) / wide;
          float torn = (fine - .47) * (1.3 + 2.4 * s) + (slow - .47) * 1.5 * s;
          float body = 1. - d + torn;
          float ends = smoothstep(1.04, .42, s + (slow - .5) * .75) * smoothstep(-.03, .02, s);
          float much = smoothstep(0., .62, body) * ends * smoothstep(.02, .3, blows);
          float hot = clamp(body * .72 + .2 - s * .5 + .16 * blows, 0., 1.25);
          return vec2(much, hot);
        }
        vec3 glows(float h) {
          vec3 c = mix(vec3(.55, .045, .004), vec3(1., .2, .018), smoothstep(.05, .38, h));
          c = mix(c, vec3(1., .44, .06), smoothstep(.34, .74, h));
          c = mix(c, vec3(1., .8, .36), smoothstep(.74, 1.12, h));
          return c * (.6 + .85 * h * h);
        }
        float grain(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
        void main() {
          vec3 way = normalize(vAt - uEye);
          vec3 a = (uLow - uEye) / way, b = (uHigh - uEye) / way, near = min(a, b), far = max(a, b);
          float from = max(max(max(near.x, near.y), near.z), 0.), to = min(min(far.x, far.y), far.z);
          // not further than the first thing that stands in the way
          float z = texture2D(uDepth, gl_FragCoord.xy / uSize).x * 2. - 1.;
          float ahead = 2. * uSees.x * uSees.y / (uSees.y + uSees.x - z * (uSees.y - uSees.x));
          to = min(to, ahead / max(.05, dot(way, uForward)));
          if (to <= from) discard;
          const int STEPS = 44;
          float step_ = (to - from) / float(STEPS);
          float at = from + step_ * grain(gl_FragCoord.xy + fract(uTime) * 61.);
          vec3 light = vec3(0.); float through = 1.;
          for (int i = 0; i < STEPS; i++) {
            vec2 b_ = burns(uEye + way * at);
            if (b_.x > .002) {
              float dense = b_.x * step_ / uLong * uDense;
              float kept = exp(-dense);
              light += through * (1. - kept) * glows(b_.y);
              through *= kept;
              if (through < .015) break;
            }
            at += step_;
          }
          gl_FragColor = vec4(light * uBright, 1. - through);
        }`,
    });
    const body = new Mesh(new BoxGeometry(size.x, size.y, size.z).translate(middle.x, middle.y, middle.z), this.flame);
    body.frustumCulled = false;
    body.renderOrder = 6;
    body.layers.set(VOLUMES);
    this.light.position.set(long * 0.42, long * 0.1, long * 0.1);
    this.light.castShadow = true;
    this.light.shadow.mapSize.set(1024, 1024);
    this.light.shadow.camera.near = long * 0.05;
    this.light.shadow.camera.far = long * 12;
    this.light.shadow.radius = 5;
    this.light.shadow.bias = -0.002;
    this.light.shadow.normalBias = 0.6;
    this.sparks = new Sparks(long, blow);
    this.smoke = new Smoke(long, blow);
    this.add(this.smoke, body, this.sparks, this.light);
  }

  /** What it has to know of the picture that it is drawn into. */
  before(depth: Texture, width: number, height: number, camera: PerspectiveCamera) {
    const { uDepth, uSize, uSees, uForward } = this.flame.uniforms;
    uDepth!.value = depth;
    (uSize!.value as Vector2).set(width, height);
    (uSees!.value as Vector2).set(camera.near, camera.far);
    camera.getWorldDirection(uForward!.value as Vector3).transformDirection(this.back);
  }

  /** Draws it as it is at this second, for an eye that stands there. */
  at(second: number, eye: Vector3, strength = 1) {
    const { uniforms } = this.flame;
    uniforms.uTime!.value = second;
    const past = uniforms.uPast!.value as number[];
    for (let one = 0; one < PAST; one += 1) past[one] = this.blow(second - (one / (PAST - 1)) * FLIGHT);
    this.updateWorldMatrix(true, false);
    this.eye.copy(eye).applyMatrix4(this.back.copy(this.matrixWorld).invert());
    const flicker = 0.86 + 0.1 * Math.sin(second * 31) * Math.sin(second * 17.3) + 0.08 * Math.sin(second * 53.7);
    const now = past.slice(2, 9).reduce((sum, one) => sum + one, 0) / 7;
    this.light.intensity = now * flicker * strength * this.long ** 1.6 * 11;
    this.children[1]!.visible = past.some((one) => one > 0.01);
    this.sparks.at(second);
    this.smoke.at(second);
  }
}

const seeded = (seed: number) => () => {
  seed = (seed * 16807) % 2147483647;
  return seed / 2147483647;
};

/** Glowing crumbs that fly out with it, slow down, rise and go out. Each is a short streak along its way. */
class Sparks extends Mesh<InstancedBufferGeometry, ShaderMaterial> {
  private readonly born: Float32Array;
  private readonly much: InstancedBufferAttribute;

  constructor(long: number, private readonly blow: Blow, many = 260) {
    const geometry = new InstancedBufferGeometry();
    geometry.setAttribute("position", new BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3));
    geometry.setIndex([0, 1, 2, 0, 2, 3]);
    geometry.instanceCount = many;
    const some = seeded(11);
    const [throwAt, kind] = [new Float32Array(many * 3), new Float32Array(many * 4)];
    for (let one = 0; one < many; one += 1) {
      const wide = 0.26 * Math.sqrt(some());
      const round = some() * 2 * Math.PI;
      const fast = (0.9 + 1.9 * some() ** 1.6) * long;
      throwAt.set([fast, fast * wide * Math.cos(round), fast * wide * Math.sin(round)], one * 3);
      kind.set([some(), 0.55 + 1.15 * some(), some() * 6.28, 0.5 + some()], one * 4); // when in its round, how long it lives, its own wave, its size
    }
    const much = new InstancedBufferAttribute(new Float32Array(many), 1);
    geometry.setAttribute("throwAt", new InstancedBufferAttribute(throwAt, 3));
    geometry.setAttribute("kind", new InstancedBufferAttribute(kind, 4));
    geometry.setAttribute("much", much);
    super(geometry, new ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uLong: { value: long } }, transparent: true, depthWrite: false, blending: AdditiveBlending, side: DoubleSide,
      vertexShader: `attribute vec3 throwAt; attribute vec4 kind; attribute float much; uniform float uTime, uLong; varying float vLeft, vMuch; varying vec2 vAt;
        const float ROUND = 1.8;
        vec3 where(float age) {
          float slows = (1. - exp(-2.1 * age)) / 2.1;
          vec3 p = throwAt * slows;
          p.y += uLong * (.16 * age * age + .05 * age);
          p.yz += uLong * .035 * age * vec2(sin(age * 9. + kind.z), cos(age * 7. + kind.z * 1.7));
          return p;
        }
        void main() {
          float age = mod(uTime - kind.x * ROUND, ROUND);
          float left = 1. - age / min(kind.y, ROUND);
          vLeft = left; vMuch = much; vAt = position.xy;
          vec4 a = modelViewMatrix * vec4(where(age), 1.), b = modelViewMatrix * vec4(where(max(0., age - .03)), 1.);
          vec2 way = a.xy - b.xy; float far = length(way); way = far > 1e-4 ? way / far : vec2(1., 0.);
          float wide = uLong * .0052 * kind.w * step(0., left);
          a.xyz = mix(b.xyz, a.xyz, position.x * .5 + .5);
          a.xy += way * position.x * wide + vec2(-way.y, way.x) * position.y * wide;
          gl_Position = projectionMatrix * a;
        }`,
      fragmentShader: `varying float vLeft, vMuch; varying vec2 vAt;
        void main() {
          if (vLeft <= 0. || vMuch <= .02) discard;
          float soft = smoothstep(1., .1, abs(vAt.y)) * smoothstep(1., .55, abs(vAt.x));
          vec3 c = mix(vec3(1., .16, .01), vec3(1., .72, .28), smoothstep(.2, .95, vLeft));
          gl_FragColor = vec4(c * 4.5 * soft * vMuch * smoothstep(0., .35, vLeft), 1.);
        }`,
    }));
    this.born = new Float32Array(many).map((_, one) => kind[one * 4]!);
    this.much = much;
    this.frustumCulled = false;
    this.renderOrder = 7;
  }

  at(second: number) {
    this.material.uniforms.uTime!.value = second;
    this.born.forEach((share, one) => {
      const age = (((second - share * 1.8) % 1.8) + 1.8) % 1.8;
      this.much.setX(one, this.blow(second - age) > 0.35 ? 1 : 0);
    });
    this.much.needsUpdate = true;
  }
}

/** What is left of it: thin, slow, and gone after two seconds. */
class Smoke extends Mesh<InstancedBufferGeometry, ShaderMaterial> {
  private readonly much: InstancedBufferAttribute;
  private readonly born: number[];

  constructor(long: number, private readonly blow: Blow, many = 26) {
    const flat = new PlaneGeometry(2, 2);
    const geometry = new InstancedBufferGeometry();
    geometry.setAttribute("position", flat.getAttribute("position"));
    geometry.setIndex(flat.getIndex());
    geometry.instanceCount = many;
    const some = seeded(5);
    const kind = new Float32Array(many * 4);
    for (let one = 0; one < many; one += 1) kind.set([(one + some() * 0.6) / many, some() * 6.28, some() - 0.5, 0.7 + 0.6 * some()], one * 4);
    const much = new InstancedBufferAttribute(new Float32Array(many), 1);
    geometry.setAttribute("kind", new InstancedBufferAttribute(kind, 4));
    geometry.setAttribute("much", much);
    super(geometry, new ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uLong: { value: long }, uColour: { value: new Color("#8a93a8") }, uLit: { value: 0 } }, transparent: true, depthWrite: false,
      vertexShader: `attribute vec4 kind; attribute float much; uniform float uTime, uLong; varying vec2 vAt; varying float vAge, vMuch, vSeed;
        const float ROUND = 2.6;
        void main() {
          float age = mod(uTime - kind.x * ROUND, ROUND) / ROUND;
          vAt = position.xy; vAge = age; vMuch = much; vSeed = kind.y;
          vec3 p = uLong * vec3(.78 + .5 * (1. - exp(-3. * age)), .3 + .75 * age + .1 * kind.z, .16 * kind.z);
          vec4 a = modelViewMatrix * vec4(p, 1.);
          float turn = kind.y + age * (kind.z * 2.);
          a.xy += mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * position.xy * uLong * (.13 + .34 * age) * kind.w;
          gl_Position = projectionMatrix * a;
        }`,
      fragmentShader: `${NOISE} uniform vec3 uColour; uniform float uLit, uTime; varying vec2 vAt; varying float vAge, vMuch, vSeed;
        void main() {
          if (vMuch < .01) discard;
          float d = length(vAt);
          float puff = fbm(vec3(vAt * 1.7 + vSeed, vSeed + uTime * .25));
          float a = smoothstep(1., .15, d + (puff - .5) * 1.1) * smoothstep(0., .12, vAge) * pow(1. - vAge, 1.6) * .17 * vMuch;
          vec3 c = uColour * .22 + vec3(1., .38, .1) * uLit * exp(-vAge * 5.) * .8;
          gl_FragColor = vec4(c, a);
          #include <colorspace_fragment>
        }`,
    }));
    this.much = much;
    this.born = Array.from({ length: many }, (_, one) => kind[one * 4]!);
    this.frustumCulled = false;
    this.renderOrder = 5;
  }

  at(second: number) {
    this.material.uniforms.uTime!.value = second;
    this.material.uniforms.uLit!.value = this.blow(second);
    this.born.forEach((share, one) => {
      const age = (((second - share * 2.6) % 2.6) + 2.6) % 2.6;
      this.much.setX(one, this.blow(second - age - FLIGHT));
    });
    this.much.needsUpdate = true;
  }
}
