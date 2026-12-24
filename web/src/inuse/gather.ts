import { AdditiveBlending, Color, DepthTexture, HalfFloatType, Mesh, NoBlending, OrthographicCamera, PlaneGeometry, Scene, ShaderMaterial, WebGLRenderTarget, type WebGLRenderer } from "three";
import { Pass } from "three/examples/jsm/postprocessing/Pass.js";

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
  /** One of the pictures, and how far away everything in it is. */
  private readonly one = new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples: 4, depthTexture: new DepthTexture(1, 1) });
  /** What is no surface but a volume, such as a flame. It has to know how far it can be seen. */
  private readonly over = new WebGLRenderTarget(1, 1, { type: HalfFloatType, depthBuffer: false });
  private readonly add = new ShaderMaterial({
    uniforms: { uPicture: { value: null }, uOver: { value: null }, uShare: { value: 1 } }, depthTest: false, depthWrite: false, transparent: true, blending: AdditiveBlending, premultipliedAlpha: true,
    vertexShader: "varying vec2 vAt; void main() { vAt = uv; gl_Position = vec4(position.xy, 0., 1.); }",
    fragmentShader: "uniform sampler2D uPicture, uOver; uniform float uShare; varying vec2 vAt; void main() { vec4 over = texture2D(uOver, vAt); gl_FragColor = vec4(min(texture2D(uPicture, vAt).rgb * (1. - over.a) + over.rgb, vec3(24.)) * uShare, 1.); }",
  });
  private readonly sheet = new Scene();
  private readonly flat = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private readonly was = new Color();

  /** `volumes` draws what is no surface, once `take` has drawn the rest. */
  constructor(private readonly take: (renderer: WebGLRenderer, one: number, many: number) => void, private readonly volumes: (renderer: WebGLRenderer, depth: DepthTexture) => void) {
    super();
    this.needsSwap = false;
    const whole = new Mesh(new PlaneGeometry(2, 2), this.add);
    whole.frustumCulled = false;
    this.sheet.add(whole);
  }

  override setSize(width: number, height: number) {
    this.one.setSize(width, height);
    this.over.setSize(width, height);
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
    this.add.dispose();
  }
}
