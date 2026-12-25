import { Color, ShaderMaterial, Vector3 } from "three";
import type { Relief } from "../parts/pose";

/**
 * Per mm, red, green and blue: how much light white PLA lets through, as `open_maker/lithophanes.py` (GLOWS) has it, measured on a
 * photo of our lamp lit. Red goes through best, so where the panel is thick it is a warm brown, not grey.
 */
export const GLOWS: readonly [number, number, number] = [1.0, 1.15, 1.45];
/** The warm white of a lamp, as the lit pictures of My lithophanes have it. */
export const LAMP_LIGHT = "#ffdbc7";
/** What the lamp throws on the table round it: the same warm light, far weaker. */
export const LAMP_POOL = "#a07a48";

/** How much of the light comes through where the panel is this thick, from 1 where it is thinnest. Light fades in the plastic. */
export function through(thickness: number, thin = 0.8): [number, number, number] {
  const [red, green, blue] = GLOWS.map((glows) => Math.exp(-glows * Math.max(0, thickness - thin)));
  return [red!, green!, blue!];
}

/**
 * A lithophane with the light on behind it: each place as bright as light comes through it there. Its thickness is how far
 * the place stands in front of its smooth back (the light at the origin, the picture towards -Y), so nothing more than its
 * corners is needed. What one sees on a screen is encoded for it, as in the lit pictures of My lithophanes.
 */
export function glowing(relief: Relief, strength = 1): ShaderMaterial {
  const curved = relief.style === "curved";
  return new ShaderMaterial({
    toneMapped: false, // as bright as the lit picture of My lithophanes, not toned down as the plastic around it is
    uniforms: {
      uInner: { value: curved ? relief.inner_radius ?? 0 : relief.distance ?? 0 },
      uThin: { value: relief.thin ?? 0.8 },
      uGlows: { value: new Vector3(...GLOWS) },
      uLight: { value: new Color(LAMP_LIGHT).multiplyScalar(strength) },
    },
    defines: curved ? { CURVED: "" } : {},
    vertexShader: `
      varying vec3 vAt;
      #include <common>
      #include <clipping_planes_pars_vertex>
      void main() {
        vAt = position;
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        gl_Position = projectionMatrix * mvPosition;
        #include <clipping_planes_vertex>
      }`,
    fragmentShader: `
      uniform float uInner;
      uniform float uThin;
      uniform vec3 uGlows;
      uniform vec3 uLight;
      varying vec3 vAt;
      #include <common>
      #include <clipping_planes_pars_fragment>
      void main() {
        #include <clipping_planes_fragment>
        #ifdef CURVED
          float thickness = length(vAt.xy) - uInner;
        #else
          float thickness = -vAt.y - uInner;
        #endif
        vec3 comes = exp(-uGlows * max(0.0, thickness - uThin));
        gl_FragColor = vec4(uLight * comes, 1.0);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}
