import { AdditiveBlending, DoubleSide, InstancedBufferAttribute, InstancedBufferGeometry, Mesh, NormalBlending, PlaneGeometry, ShaderMaterial, Vector3 } from "three";

/** Where something comes out at a second, and which way. */
export type Mouth = (second: number, at: Vector3, towards: Vector3) => void;

const KINDS = {
  sparks: { many: 220, wide: 0.0065, spread: 0.42, lives: 0.75, falls: 1.5, evenly: 0.45 },
  water: { many: 520, wide: 0.011, spread: 0.055, lives: 0.8, falls: 2.3, evenly: 0.1 },
} as const;

const seeded = (seed: number) => () => {
  seed = (seed * 16807) % 2147483647;
  return seed / 2147483647;
};

/** Drops or sparks that fly out, slow down and fall to the ground. Each is a short streak along its way. */
export class Spray extends Mesh<InstancedBufferGeometry, ShaderMaterial> {
  private readonly drops: { after: number; lives: number; fast: number; beside: number; over: number }[] = [];
  private readonly from: InstancedBufferAttribute;
  private readonly to: InstancedBufferAttribute;
  private readonly left: InstancedBufferAttribute;
  private readonly about: (typeof KINDS)[keyof typeof KINDS];

  /** `reach`: how far it gets. `long`: how long the scene is, for its last picture is its first. */
  constructor(kind: keyof typeof KINDS, private readonly reach: number, private readonly long: number, private readonly mouth: Mouth, private readonly blow: (second: number) => number) {
    const about = KINDS[kind];
    const geometry = new InstancedBufferGeometry();
    const flat = new PlaneGeometry(2, 2);
    geometry.setAttribute("position", flat.getAttribute("position"));
    geometry.setIndex(flat.getIndex());
    geometry.instanceCount = about.many;
    super(geometry, new ShaderMaterial({
      uniforms: { uWide: { value: reach * about.wide } }, transparent: true, depthWrite: false, side: DoubleSide, blending: kind === "sparks" ? AdditiveBlending : NormalBlending,
      vertexShader: `attribute vec3 from, to; attribute float left; uniform float uWide; varying vec2 vAt; varying float vLeft;
        void main() {
          vAt = position.xy; vLeft = left;
          vec4 a = modelViewMatrix * vec4(from, 1.), b = modelViewMatrix * vec4(to, 1.);
          vec2 way = b.xy - a.xy; float far = length(way); way = far > 1e-4 ? way / far : vec2(1., 0.);
          vec4 p = mix(a, b, position.x * .5 + .5);
          float wide = left > 0. ? uWide : 0.;
          p.xy += way * position.x * wide + vec2(-way.y, way.x) * position.y * wide;
          gl_Position = projectionMatrix * p;
        }`,
      fragmentShader: kind === "sparks"
        ? `varying vec2 vAt; varying float vLeft; void main() { if (vLeft <= 0.) discard; float soft = smoothstep(1., .1, abs(vAt.y)) * smoothstep(1., .5, abs(vAt.x));
            gl_FragColor = vec4(mix(vec3(1., .16, .01), vec3(1., .74, .32), smoothstep(.2, .95, vLeft)) * 4. * soft * smoothstep(0., .35, vLeft), 1.); }`
        : `varying vec2 vAt; varying float vLeft; void main() { if (vLeft <= 0.) discard; float edge = 1. - vAt.y * vAt.y; float soft = smoothstep(0., .5, edge) * smoothstep(1., .7, abs(vAt.x));
            vec3 c = mix(vec3(.24, .42, .62), vec3(.92, .97, 1.), pow(max(0., 1. - abs(vAt.y - .3) * 1.6), 3.)); gl_FragColor = vec4(c, soft * .72 * smoothstep(0., .12, vLeft)); }`,
    }));
    this.about = about;
    const some = seeded(kind === "sparks" ? 23 : 41);
    for (let one = 0; one < about.many; one += 1) {
      const lives = long / Math.max(1, Math.round(long / (about.lives * (0.7 + 0.6 * some()))));
      const [wide, round] = [about.spread * Math.sqrt(some()), some() * 2 * Math.PI];
      this.drops.push({ after: some() * lives, lives, fast: 1 - about.evenly * some(), beside: wide * Math.cos(round), over: wide * Math.sin(round) });
    }
    [this.from, this.to] = [new InstancedBufferAttribute(new Float32Array(about.many * 3), 3), new InstancedBufferAttribute(new Float32Array(about.many * 3), 3)];
    this.left = new InstancedBufferAttribute(new Float32Array(about.many), 1);
    geometry.setAttribute("from", this.from);
    geometry.setAttribute("to", this.to);
    geometry.setAttribute("left", this.left);
    this.frustumCulled = false;
    this.renderOrder = 7;
  }

  at(second: number) {
    const [at, towards, beside, over, place] = [new Vector3(), new Vector3(), new Vector3(), new Vector3(), new Vector3()];
    const { lives: usual, falls } = this.about;
    const speed = (1.25 * this.reach) / usual;
    const down = (falls * this.reach) / usual ** 2;
    this.drops.forEach((drop, one) => {
      const age = (((second - drop.after) % drop.lives) + drop.lives) % drop.lives;
      const born = (((second - age) % this.long) + this.long) % this.long;
      const much = this.blow(born);
      this.mouth(born, at, towards);
      beside.set(-towards.z, 0, towards.x);
      if (beside.lengthSq() < 1e-6) beside.set(1, 0, 0);
      beside.normalize();
      over.crossVectors(towards, beside);
      towards.addScaledVector(beside, drop.beside).addScaledVector(over, drop.over);
      const where = (seconds: number) => {
        place.copy(at).addScaledVector(towards, speed * drop.fast * seconds);
        place.y -= (down * seconds * seconds) / 2;
        return place;
      };
      const shows = much > 0.15 && drop.after / drop.lives < 0.15 + much;
      const now = where(age);
      const lies = now.y < 0.4; // on the ground it is gone
      this.to.setXYZ(one, now.x, now.y, now.z);
      const before = where(Math.max(0, age - 0.022));
      this.from.setXYZ(one, before.x, before.y, before.z);
      this.left.setX(one, shows && !lies ? 1 - age / drop.lives : 0);
    });
    this.from.needsUpdate = this.to.needsUpdate = this.left.needsUpdate = true;
  }
}
