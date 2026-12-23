import { AdditiveBlending, Color, Group, LineSegments, NormalBlending, ShaderMaterial, type LineBasicMaterial, type Material, type Mesh, type Object3D } from "three";
import type { PartGeometry } from "../viewer/geometry";
import type { Ink } from "./ink";

/**
 * The moment when the design is there. Its own edges lie on the ground as one more sketch, in fresh light. Then they rise, and
 * the design with them. A later version doesn't rise again: its edges only light up once, and one sees that it is new.
 */

/** What its shadow is called in the scene. */
export const SHADE = "shade";

const LIES = 0.42; // seconds flat on the ground
const RISES = 1.15;
const COOLS = 1.1;

const ease = (t: number) => {
  const x = Math.min(1, Math.max(0, t));
  // A little too far, and back.
  return 1 + 2.1 * (x - 1) ** 3 + 1.1 * (x - 1) ** 2;
};

export class Arrival {
  readonly all = new Group();
  private readonly edges: LineSegments;
  private readonly material: ShaderMaterial;
  private time = 0;
  private waits = 2; // it is hidden at once, and in the first picture its shadow is made from the whole design
  private shade: Dim | null = null;
  over = false;

  constructor(ink: Ink, geometry: PartGeometry, private readonly rises: boolean) {
    this.material = new ShaderMaterial({
      transparent: true, depthWrite: false, premultipliedAlpha: ink.dark, blending: ink.dark ? AdditiveBlending : NormalBlending,
      uniforms: { uUp: { value: rises ? 0.002 : 1 }, uFoot: { value: geometry.box.min.z }, uStrong: { value: 0 }, uHeat: { value: 1 }, uDark: { value: ink.dark ? 1 : 0 }, uHot: { value: new Color(ink.dark ? "#ffcf74" : "#3a3c39") }, uLine: { value: new Color(ink.line) } },
      vertexShader: `uniform float uUp, uFoot; void main() { gl_Position = projectionMatrix * modelViewMatrix * vec4(position.xy, uFoot + (position.z - uFoot) * uUp + .06, 1.); }`,
      fragmentShader: `uniform float uStrong, uHeat, uDark; uniform vec3 uHot, uLine;
        void main() { vec3 colour = mix(uLine, uHot, uHeat); gl_FragColor = uDark > .5 ? vec4(colour * uStrong, 0.) : vec4(colour, uStrong);
        #include <colorspace_fragment>
      }`,
    });
    this.edges = new LineSegments(geometry.edges, this.material);
    this.edges.position.copy(geometry.offset);
    this.edges.renderOrder = 7;
    this.edges.frustumCulled = false;
    this.all.rotation.x = -Math.PI / 2;
    this.all.add(this.edges);
  }

  /** Its lines still lie on the ground, in the light. */
  get lies() {
    return this.rises && this.time < LIES;
  }

  /** `surface` is the design itself, and beside it in its group lie its drawn edges. */
  frame(delta: number, surface: Mesh | null) {
    if (this.over) return;
    const first = this.waits > 0;
    if (first) this.waits -= 1;
    else this.time += delta;
    const { time, material } = this;
    const is = material.uniforms as Record<"uUp" | "uStrong" | "uHeat", { value: number }>;
    if (!this.rises) {
      is.uStrong.value = Math.max(0, 1 - time / COOLS) ** 1.5;
      is.uHeat.value = Math.max(0, 1 - time / 0.7);
      this.over = time >= COOLS;
      return;
    }
    const up = first ? 0 : Math.max(0.002, ease((time - LIES) / RISES));
    is.uUp.value = Math.max(0.002, up);
    is.uStrong.value = Math.min(1, time / 0.16) * (1 - Math.min(1, Math.max(0, (time - LIES - RISES * 0.7) / COOLS)));
    is.uHeat.value = 1 - Math.min(1, Math.max(0, (time - LIES - 0.25) / 1.3));
    this.over = time >= LIES + RISES * 0.7 + COOLS;
    const there = this.over ? 1 : Math.min(1, Math.max(0, (time - LIES - 0.2) / 0.55));
    if (surface) show(surface, there, first || this.over ? 1 : up);
    this.shade ??= shadeOf(surface);
    if (this.shade) this.shade.material.opacity = this.shade.opacity * there;
  }

  /** Whatever happens, the design is left as it was found. */
  end(surface: Mesh | null) {
    if (surface && this.rises && !this.over) show(surface, 1, 1);
    if (this.shade && !this.over) this.shade.material.opacity = this.shade.opacity;
    this.material.dispose();
  }
}

interface Dim {
  material: Material;
  opacity: number;
}

function shadeOf(surface: Mesh | null): Dim | null {
  let top: Object3D | null = surface;
  while (top?.parent) top = top.parent;
  const mesh = top?.getObjectByName(SHADE)?.children[0] as Mesh | undefined;
  const material = mesh?.material as Material | undefined;
  return material ? { material, opacity: material.opacity } : null;
}

function show(surface: Mesh, there: number, up: number) {
  // A design in several parts draws none of itself: its parts do, and all of them lie in it.
  const parts = (surface.userData as { parts?: () => Mesh[] }).parts?.() ?? [];
  for (const part of parts) seen(part, there);
  if (!parts.length) seen(surface, there);
  if (surface.parent) surface.parent.scale.z = up;
}

function seen(surface: Mesh, there: number) {
  const material = surface.material as Material;
  if (material.transparent !== there < 1) {
    material.transparent = there < 1;
    material.needsUpdate = true;
  }
  material.opacity = there;
  for (const one of surface.parent?.children ?? []) if (one instanceof LineSegments) ((one as LineSegments).material as LineBasicMaterial).visible = there >= 1;
}
