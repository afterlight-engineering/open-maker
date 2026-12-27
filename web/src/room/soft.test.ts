import { ShaderChunk, SpotLight } from "three";
import { expect, test } from "vitest";
import { asWideAs, softly } from "./soft";

test("our soft shadow still finds its place in the program that three brings along", () => {
  const program = softly("#include <common>\n#include <shadowmap_pars_fragment>\nvoid main() {}");
  expect(program).not.toContain("#include <shadowmap_pars_fragment>");
  // three's own is still there under another name, for the lights that keep it, and ours stands before whoever asks for a shadow
  expect(program.match(/float evenShadow\(/g)).toHaveLength(1);
  expect(program.match(/float getShadow\( ?sampler2DShadow/g)).toHaveLength(1);
  expect(program.length).toBeGreaterThan(ShaderChunk.shadowmap_pars_fragment.length + 500);
  for (const needs of ["vogelDiskSample", "interleavedGradientNoise", "PI2"]) expect(ShaderChunk.shadowmap_pars_fragment + ShaderChunk.common).toContain(needs);
});

test("a program without shadows stays as it is", () => {
  expect(softly("void main() {}")).toBe("void main() {}");
});

test("a wider light has a wider shadow, and only such a light asks for ours", () => {
  const light = new SpotLight("#fff", 1, 0, 0.2);
  Object.assign(light.shadow.camera, { near: 100, far: 900 });
  expect(light.shadow.intensity).toBe(1);
  asWideAs(light, 0.03);
  const narrow = light.shadow.radius;
  expect(light.shadow.intensity).toBeGreaterThan(1);
  asWideAs(light, 0.06);
  expect(light.shadow.radius).toBeCloseTo(2 * narrow);
});
