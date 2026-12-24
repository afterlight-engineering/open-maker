import { Color, DoubleSide, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, NormalBlending, PlaneGeometry, ShaderMaterial, Vector3 } from "three";

const seeded = (seed: number) => () => {
  seed = (seed * 16807) % 2147483647;
  return seed / 2147483647;
};
/** So often in the whole scene that it comes near this many seconds each time, and ends where it began. */
const whole = (long: number, seconds: number) => Math.max(1, Math.round(long / seconds));

/** Snow that falls slowly around the design. Every flake falls so many whole times in a scene that its last picture is the first. */
export class Snow extends Mesh<InstancedBufferGeometry, ShaderMaterial> {
  constructor(radius: number, long: number, much: number, warm: Color, cool: Color) {
    const many = Math.round(1500 * much);
    const geometry = new InstancedBufferGeometry();
    const flat = new PlaneGeometry(2, 2);
    geometry.setAttribute("position", flat.getAttribute("position"));
    geometry.setIndex(flat.getIndex());
    geometry.instanceCount = many;
    const some = seeded(29);
    const [place, kind] = [new Float32Array(many * 4), new Float32Array(many * 4)];
    for (let one = 0; one < many; one += 1) {
      // more of them near the middle, so that the ground around it is not empty and the far ones don't cost anything
      const far = 0.15 + 2.9 * some();
      const round = some() * 2 * Math.PI;
      place.set([far * Math.cos(round), some(), far * Math.sin(round), 0.6 + 0.9 * some() ** 2], one * 4);
      kind.set([whole(long, 5 + 4 * some()), whole(long, 2.4 + 2.5 * some()), some() * 6.28, some()], one * 4);
    }
    geometry.setAttribute("place", new InstancedBufferAttribute(place, 4));
    geometry.setAttribute("kind", new InstancedBufferAttribute(kind, 4));
    super(geometry, new ShaderMaterial({
      uniforms: { uShare: { value: 0 }, uRadius: { value: radius }, uWarm: { value: warm }, uCool: { value: cool }, uLamp: { value: new Vector3() }, uAim: { value: new Vector3() }, uLens: { value: 0 }, uFocus: { value: 1 } },
      transparent: true, depthWrite: false, side: DoubleSide, blending: NormalBlending,
      vertexShader: `attribute vec4 place, kind; uniform float uShare, uRadius, uLens, uFocus; uniform vec3 uLamp, uAim; varying vec2 vAt; varying float vLit, vSeen;
        void main() {
          vAt = position.xy;
          float high = 2.9 * uRadius;
          float down = fract(place.y - uShare * kind.x);
          float sway = sin(6.2832 * uShare * kind.y + kind.z), other = cos(6.2832 * uShare * kind.y * 1. + kind.z * 2.);
          vec3 p = vec3(place.x * uRadius + sway * uRadius * .05, down * high, place.z * uRadius + other * uRadius * .04);
          vec3 way = normalize(p - uLamp), to = normalize(uAim - uLamp);
          vLit = smoothstep(.86, .97, dot(way, to));
          vSeen = smoothstep(0., .015, down) * smoothstep(1., .9, down);
          vec4 a = modelViewMatrix * vec4(p, 1.);
          // right before the lens it would be a large soft spot over the picture
          vSeen *= smoothstep(1.6, 3., -a.z / uRadius);
          // what isn't in focus is larger and thinner: the few places that a picture is taken from would show as dots
          float own = uRadius * .0085 * place.w, soft = own + uLens * .62 * abs(-a.z - uFocus) / uFocus;
          vSeen *= own * own / (soft * soft);
          a.xy += position.xy * soft;
          gl_Position = projectionMatrix * a;
        }`,
      fragmentShader: `uniform vec3 uWarm, uCool; varying vec2 vAt; varying float vLit, vSeen;
        void main() { float a = smoothstep(1., .25, length(vAt)) * vSeen; if (a < .01) discard; gl_FragColor = vec4(uCool * .32 + uWarm * vLit * .95, a * .92); }`,
    }));
    this.frustumCulled = false;
    this.renderOrder = 8;
  }

  /** `lens`: how wide the camera's lens is open, and at what distance it sees sharply. */
  at(share: number, lamp: Vector3, aim: Vector3, lens: number, focus: number) {
    const { uShare, uLamp, uAim, uLens, uFocus } = this.material.uniforms;
    uLens!.value = lens;
    uFocus!.value = focus;
    uShare!.value = share;
    (uLamp!.value as Vector3).copy(lamp);
    (uAim!.value as Vector3).copy(aim);
  }
}

/** So many puffs come from each place. */
const EACH = 14;

/** A thin wisp that rises from a few places and is gone before one looks for it. */
export class Wisps extends Mesh<InstancedBufferGeometry, ShaderMaterial> {
  private readonly much: InstancedBufferAttribute;
  private readonly from: InstancedBufferAttribute;
  private readonly born: { after: number; lives: number }[] = [];

  /** `at`: where they come from at a second. `size`: how large the thing is. `blow`: how much there is at a second, from 0 to 1. */
  constructor(private readonly places: ((second: number, into: Vector3) => Vector3)[], size: number, private readonly long: number, private readonly blow: (second: number) => number, colour: string, private readonly strength = 1) {
    const many = places.length * EACH;
    const geometry = new InstancedBufferGeometry();
    const flat = new PlaneGeometry(2, 2);
    geometry.setAttribute("position", flat.getAttribute("position"));
    geometry.setIndex(flat.getIndex());
    geometry.instanceCount = many;
    const some = seeded(17);
    const [from, kind] = [new Float32Array(many * 3), new Float32Array(many * 4)];
    super(geometry, new ShaderMaterial({
      uniforms: { uSecond: { value: 0 }, uSize: { value: size }, uColour: { value: new Color(colour) } }, transparent: true, depthWrite: false,
      vertexShader: `attribute vec3 from; attribute vec4 kind; attribute float much; uniform float uSecond, uSize; varying vec2 vAt; varying float vAge, vMuch, vSeed;
        void main() {
          float age = fract((uSecond - kind.x) / kind.y);
          vAt = position.xy; vAge = age; vMuch = much; vSeed = kind.z;
          float slow = 1. - exp(-1.6 * age);
          vec3 p = from + uSize * vec3(.05 * sin(kind.z + age * 3.) * age, .42 * slow + .1 * age, .05 * cos(kind.z * 2. + age * 2.) * age);
          vec4 a = modelViewMatrix * vec4(p, 1.);
          float turn = kind.z + age * kind.w * 1.4;
          a.xy += mat2(cos(turn), sin(turn), -sin(turn), cos(turn)) * position.xy * uSize * (.018 + .11 * age);
          gl_Position = projectionMatrix * a;
        }`,
      fragmentShader: `uniform vec3 uColour; varying vec2 vAt; varying float vAge, vMuch, vSeed;
        float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
        float noise(vec2 x) { vec2 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
        void main() {
          vec2 q = vAt * 1.9 + vSeed * 3.;
          float puff = noise(q + vAge * 1.3) * .6 + noise(q * 2.3 - vAge) * .4;
          float a = smoothstep(1., .1, length(vAt) + (puff - .5) * 1.2) * smoothstep(0., .1, vAge) * pow(1. - vAge, 1.7) * vMuch;
          if (a < .002) discard;
          gl_FragColor = vec4(uColour, a);
        }`,
    }));
    for (let one = 0; one < many; one += 1) {
      const lives = long / whole(long, 2 + 0.9 * some());
      const after = ((one % EACH) + some() * 0.8) * (lives / EACH);
      this.born.push({ after, lives });
      kind.set([after, lives, some() * 6.28, some() - 0.5], one * 4);
    }
    this.much = new InstancedBufferAttribute(new Float32Array(many), 1);
    this.from = new InstancedBufferAttribute(from, 3);
    geometry.setAttribute("from", this.from);
    geometry.setAttribute("kind", new InstancedBufferAttribute(kind, 4));
    geometry.setAttribute("much", this.much);
    this.frustumCulled = false;
    this.renderOrder = 5;
  }

  at(second: number) {
    this.material.uniforms.uSecond!.value = second;
    const place = new Vector3();
    this.born.forEach(({ after, lives }, one) => {
      const age = (((second - after) % lives) + lives) % lives;
      const left = (((second - age) % this.long) + this.long) % this.long;
      this.much.setX(one, this.strength * this.blow(left));
      this.places[Math.floor(one / EACH)]!(left, place);
      this.from.setXYZ(one, place.x, place.y, place.z);
    });
    this.much.needsUpdate = this.from.needsUpdate = true;
  }
}
