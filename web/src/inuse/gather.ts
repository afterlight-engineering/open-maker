import { AdditiveBlending, Color, DepthTexture, HalfFloatType, Mesh, NoBlending, OrthographicCamera, PlaneGeometry, Scene, ShaderMaterial, Vector2, WebGLRenderTarget, type PerspectiveCamera, type WebGLRenderer } from "three";
import { Pass } from "three/examples/jsm/postprocessing/Pass.js";
import { Corners } from "./corners";

/** Evenly scattered numbers from 0 to 1, always the same ones: the same picture comes out each time. */
export function scattered(one: number, base: number): number {
  let [sum, part, left] = [0, 1 / base, one + 1];
  for (; left > 0; left = Math.floor(left / base), part /= base) sum += part * (left % base);
  return sum;
}

/**
 * One picture out of many. Each is taken a moment later, from a point beside the last one and with the lamp moved a little. Together they
 * have what a camera sees: what turns fast is blurred, shadows are soft, edges are smooth. A film takes sixteen or more for a picture;
 * on the page it is one, so that it runs.
 */
export class Gather extends Pass {
  many = 1;
  /** Whether a single picture gets its dark corners. They cost as much as a fifth of the picture. */
  withCorners = true;
  private readonly corners = new Corners();
  /** One of the pictures, and how far away everything in it is. */
  readonly one = new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples: 4, depthTexture: new DepthTexture(1, 1) });
  /** What is no surface but a volume, such as a flame. It has to know how far it can be seen. */
  private readonly over = new WebGLRenderTarget(1, 1, { type: HalfFloatType, depthBuffer: false });
  private readonly add = new ShaderMaterial({
    uniforms: { uPicture: { value: null }, uOver: { value: null }, uCorners: { value: null }, uStrong: { value: 0 }, uFar: { value: 1 }, uNear: { value: 1 }, uDepth: { value: null }, uHalf: { value: new Vector2(1, 1) }, uShare: { value: 1 } }, depthTest: false, depthWrite: false, transparent: true, blending: AdditiveBlending, premultipliedAlpha: true,
    vertexShader: "varying vec2 vAt; void main() { vAt = uv; gl_Position = vec4(position.xy, 0., 1.); }",
    fragmentShader: `uniform sampler2D uPicture, uOver, uCorners, uDepth; uniform float uShare, uStrong, uFar, uNear; uniform vec2 uHalf; varying vec2 vAt;
      // they are half as fine as the picture: of the four that lie around it, those count that are on the same surface
      float corner() {
        float away = uNear * uFar / (uFar - texture2D(uDepth, vAt).x * (uFar - uNear));
        vec2 at = vAt * uHalf - .5, part = fract(at);
        float sum = 0., all = 1e-4;
        for (int k = 0; k < 4; k++) {
          vec2 next = vec2(k & 1, k >> 1);
          vec2 seen = texture2D(uCorners, (floor(at) + next + .5) / uHalf).xy, much = mix(1. - part, part, next);
          float counts = (much.x * much.y + .01) * exp(-abs(seen.y - away) / (away * .004));
          sum += seen.x * counts; all += counts;
        }
        return all > 2e-4 ? sum / all : 1.;
      }
      void main() {
        vec4 over = texture2D(uOver, vAt);
        vec3 seen = texture2D(uPicture, vAt).rgb;
        if (uStrong > 0.) {
          // what the sun shines on has most of its light from there, and what comes back out of a corner is warm
          float dark = mix(1., corner(), uStrong * (1. - .45 * smoothstep(.35, 1.4, max(seen.r, seen.g))));
          seen *= pow(vec3(dark), vec3(.86, 1., 1.1));
        }
        gl_FragColor = vec4(min(seen * (1. - over.a) + over.rgb, vec3(24.)) * uShare, 1.);
      }`,
  });
  private readonly sheet = new Scene();
  private readonly flat = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private readonly was = new Color();

  /** `volumes` draws what is no surface, once `take` has drawn the rest. */
  constructor(private readonly camera: PerspectiveCamera, private readonly take: (renderer: WebGLRenderer, one: number, many: number) => void, private readonly volumes: (renderer: WebGLRenderer, depth: DepthTexture) => void) {
    super();
    this.needsSwap = false;
    const whole = new Mesh(new PlaneGeometry(2, 2), this.add);
    whole.frustumCulled = false;
    this.sheet.add(whole);
  }

  override setSize(width: number, height: number) {
    this.one.setSize(width, height);
    this.over.setSize(width, height);
    this.corners.setSize(width, height);
    (this.add.uniforms.uHalf!.value as Vector2).set(Math.ceil(width / 2), Math.ceil(height / 2));
  }

  override render(renderer: WebGLRenderer, _write: WebGLRenderTarget, read: WebGLRenderTarget) {
    this.add.uniforms.uPicture!.value = this.one.texture;
    this.add.uniforms.uOver!.value = this.over.texture;
    this.add.uniforms.uShare!.value = 1 / this.many;
    renderer.getClearColor(this.was);
    const clears = renderer.autoClear;
    for (let one = 0; one < this.many; one += 1) {
      renderer.setRenderTarget(this.one);
      renderer.autoClear = true;
      this.take(renderer, one, this.many);
      const corners = this.many === 1 && this.withCorners;
      this.add.uniforms.uStrong!.value = corners ? 0.95 : 0;
      if (corners) {
        const { camera } = this;
        const { near, far } = camera;
        Object.assign(this.add.uniforms, { uCorners: { value: this.corners.draw(renderer, this.one.depthTexture!, camera) }, uDepth: { value: this.one.depthTexture }, uNear: { value: near }, uFar: { value: far } });
      }
      renderer.setRenderTarget(this.over);
      renderer.setClearColor(0x000000, 0);
      renderer.clear();
      renderer.setClearColor(this.was);
      renderer.autoClear = false;
      this.volumes(renderer, this.one.depthTexture!);
      renderer.setRenderTarget(read);
      renderer.autoClear = false;
      if (one === 0) {
        renderer.setClearColor(0x000000, 1);
        renderer.clear();
        renderer.setClearColor(this.was);
      }
      this.add.blending = this.many === 1 ? NoBlending : AdditiveBlending;
      renderer.render(this.sheet, this.flat);
    }
    renderer.autoClear = clears;
  }

  override dispose() {
    this.one.dispose();
    this.over.dispose();
    this.corners.dispose();
    this.add.dispose();
  }
}
