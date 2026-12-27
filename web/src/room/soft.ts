import { ShaderChunk, type SpotLight } from "three";

/**
 * Shadows as a lamp or a window throws them: sharp where a thing touches the table, and softer the further away it is. three.js
 * draws every shadow equally sharp. Here the graphics chip first asks how far above the spot it is that keeps the light away, and
 * then looks around as widely as that makes the shadow soft.
 */

/** Asked in one line each: is there something at least so many millimetres nearer to the light? */
const FAR = [2, 6, 15, 35, 80, 170];

const SOFT = `
  float getShadow(sampler2DShadow shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord) {
    if (shadowIntensity <= 1.) return evenShadow(shadowMap, shadowMapSize, shadowIntensity, shadowBias, shadowRadius, shadowCoord);
    float away = shadowCoord.w;
    vec3 at = shadowCoord.xyz / away;
    at.z += shadowBias;
    if (min(at.x, at.y) < 0. || max(at.x, at.y) > 1. || at.z > 1.) return 1.;
    float nearer = (shadowIntensity - 1.) / (away * away), wide = shadowRadius / away, fine = 1.2 / shadowMapSize.x;
    float phi = interleavedGradientNoise(gl_FragCoord.xy) * PI2;
    float before = 0., most = 0., sum = 0.;
    ${FAR.map((far) => `{
      float reach = max(fine, ${far}. * wide), z = at.z - ${far}. * nearer, lit = 0.;
      for (int i = 0; i < 3; i++) lit += texture(shadowMap, vec3(at.xy + vogelDiskSample(i, 3, phi) * reach, z));
      float dark = 1. - lit / 3.;
      most = max(most, dark);
      sum += dark * (${far}. - before);
      before = ${far}.;
    }`).join("\n")}
    float reach = max(fine, most > 0. ? sum / most * wide : 2. * wide), lit = 0.;
    for (int i = 0; i < 14; i++) lit += texture(shadowMap, vec3(at.xy + vogelDiskSample(i, 14, phi) * reach, at.z - reach * .35 / wide * nearer * .25));
    return lit / 14.;
  }
`;

/** three's own shadow, under another name, and ours before the first function that needs it. */
const WITH_SOFT = ShaderChunk.shadowmap_pars_fragment.replace("float getShadow( sampler2DShadow", "float evenShadow( sampler2DShadow")
  .replace("#elif defined( SHADOWMAP_TYPE_VSM )", `${SOFT}\n#elif defined( SHADOWMAP_TYPE_VSM )`);

/** For the program of anything that such a shadow falls on. */
export const softly = (fragment: string) => fragment.replace("#include <shadowmap_pars_fragment>", WITH_SOFT);

/**
 * How large the light looks from what it lights: its width by how far away it is. three hands its shadow program five numbers of a light and
 * no others, so what ours has to know beside them goes along in two of those.
 */
export function asWideAs(light: SpotLight, size: number) {
  const { near, far } = light.shadow.camera;
  light.shadow.radius = size / (2 * Math.tan(light.angle));
  light.shadow.intensity = 1 + (near * far) / (far - near);
}
