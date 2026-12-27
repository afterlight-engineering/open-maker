import { HalfFloatType, Matrix4, Mesh, NoBlending, OrthographicCamera, PlaneGeometry, Scene, ShaderMaterial, Vector2, WebGLRenderTarget, type DepthTexture, type PerspectiveCamera, type Texture, type WebGLRenderer } from "three";

/** From so far away, in millimetres, one thing still keeps light from another. */
const REACH = 34;

const AT = "varying vec2 vAt; void main() { vAt = uv; gl_Position = vec4(position.xy, 0., 1.); }";
const NOISE = "float noise(vec2 at) { return fract(52.9829189 * fract(dot(at, vec2(.06711056, .00583715)))); }";

/** Looks from each spot along three lines how high the horizon is on both sides. What lies between is the sky that it sees. */
const LOOKS = `
  #define PI 3.14159265
  uniform sampler2D uDepth; uniform mat4 uBack; uniform vec2 uSize; uniform float uScale; varying vec2 vAt; ${NOISE}
  vec3 spot(vec2 at) { vec4 all = uBack * vec4(vec3(at, texture2D(uDepth, at).x) * 2. - 1., 1.); return all.xyz / all.w; }
  vec3 least(vec3 a, vec3 b) { return abs(a.z) < abs(b.z) ? a : b; }
  void main() {
    vec3 here = spot(vAt);
    vec2 one = 1. / uSize;
    vec3 across = least(spot(vAt + vec2(one.x, 0.)) - here, here - spot(vAt - vec2(one.x, 0.)));
    vec3 up = least(spot(vAt + vec2(0., one.y)) - here, here - spot(vAt - vec2(0., one.y)));
    vec3 normal = normalize(cross(across, up)), eye = normalize(-here);
    here += normal * .0012 * -here.z;
    float wide = min(${REACH}. * uScale / -here.z, 110.), sees = 0., turn = noise(gl_FragCoord.xy), begin = noise(gl_FragCoord.yx + 17.3);
    for (int line = 0; line < 3; line++) {
      float angle = PI * (float(line) + turn) / 3.;
      vec2 way = vec2(cos(angle), sin(angle));
      vec3 flat3 = vec3(way, 0.), side = normalize(cross(flat3, eye)), along = flat3 - dot(flat3, eye) * eye;
      vec3 facing = normal - side * dot(normal, side);
      float much = max(length(facing), 1e-4), c = clamp(dot(facing, eye) / much, -1., 1.), n = sign(dot(along, facing)) * acos(c);
      vec2 low = vec2(cos(n + PI / 2.), cos(n - PI / 2.)), high = low;
      for (int k = 0; k < 4; k++) {
        float far = (float(k) + begin) / 4.;
        vec2 on = way * (far * far * wide + 1.2) * one;
        vec3 a = spot(vAt + on) - here, b = spot(vAt - on) - here;
        vec2 apart = vec2(length(a), length(b));
        vec2 counts = clamp(1. - apart * apart / ${REACH * REACH}., 0., 1.);
        high = max(high, mix(low, vec2(dot(a, eye), dot(b, eye)) / apart, counts));
      }
      vec2 h = vec2(min(acos(clamp(high.x, -1., 1.)), n + PI / 2.), max(-acos(clamp(high.y, -1., 1.)), n - PI / 2.));
      vec2 arc = c + 2. * h * sin(n) - cos(2. * h - n);
      sees += much * .25 * (arc.x + arc.y);
    }
    gl_FragColor = vec4(clamp(sees / 3., 0., 1.), -here.z, 0., 1.);
  }
`;

/** Three lines are few: what the neighbours saw is taken along, but only from the same surface. */
const EVENS = `
  uniform sampler2D uSeen; uniform vec2 uSize; varying vec2 vAt;
  void main() {
    vec2 here = texture2D(uSeen, vAt).xy;
    float sum = 0., all = 0.;
    for (int x = -2; x <= 2; x++) for (int y = -2; y <= 2; y++) {
      vec2 one = texture2D(uSeen, vAt + vec2(x, y) / uSize).xy;
      float much = exp(-abs(one.y - here.y) / (here.y * .004));
      sum += one.x * much; all += much;
    }
    gl_FragColor = vec4(sum / all, here.y, 0., 1.);
  }
`;

/** Where things touch and in every groove it is darker, as little of the sky is to be seen from there. For a picture that is drawn once; one of many has it from its lights. */
export class Corners {
  private readonly targets = [0, 1].map(() => new WebGLRenderTarget(1, 1, { type: HalfFloatType, depthBuffer: false })) as [WebGLRenderTarget, WebGLRenderTarget];
  private readonly size = new Vector2();
  private readonly looks = new ShaderMaterial({ uniforms: { uDepth: { value: null }, uBack: { value: new Matrix4() }, uSize: { value: this.size }, uScale: { value: 1 } }, vertexShader: AT, fragmentShader: LOOKS, blending: NoBlending, depthTest: false, depthWrite: false });
  private readonly evens = new ShaderMaterial({ uniforms: { uSeen: { value: this.targets[0].texture }, uSize: { value: this.size } }, vertexShader: AT, fragmentShader: EVENS, blending: NoBlending, depthTest: false, depthWrite: false });
  private readonly sheet = new Mesh(new PlaneGeometry(2, 2), this.looks);
  private readonly scene = new Scene().add(this.sheet);
  private readonly flat = new OrthographicCamera(-1, 1, 1, -1, 0, 1);

  constructor() {
    this.sheet.frustumCulled = false;
  }

  /** Half as fine as the picture is enough: it is soft anyway. */
  setSize(width: number, height: number) {
    this.size.set(Math.ceil(width / 2), Math.ceil(height / 2));
    for (const one of this.targets) one.setSize(this.size.x, this.size.y);
  }

  /** How much light comes to each spot, from 0 to 1, and how far away it is. */
  draw(renderer: WebGLRenderer, depth: DepthTexture, camera: PerspectiveCamera): Texture {
    const { looks, evens, sheet, targets } = this;
    looks.uniforms.uDepth!.value = depth;
    (looks.uniforms.uBack!.value as Matrix4).copy(camera.projectionMatrixInverse);
    looks.uniforms.uScale!.value = (camera.projectionMatrix.elements[5]! * this.size.y) / 2;
    [looks, evens].forEach((material, one) => {
      sheet.material = material;
      renderer.setRenderTarget(targets[one]!);
      renderer.render(this.scene, this.flat);
    });
    return targets[1].texture;
  }

  dispose() {
    for (const one of [...this.targets, this.looks, this.evens, this.sheet.geometry]) one.dispose();
  }
}
