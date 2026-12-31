import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, type RefObject } from "react";
import { AdditiveBlending, Color, Group, Mesh, NormalBlending, PlaneGeometry, ShaderMaterial, type Mesh as Surface } from "three";
import type { PartGeometry } from "../viewer/geometry";
import { useReducedMotion } from "../viewer/motion";
import { Arrival } from "./arrival";
import { useDoing, works } from "./doing";
import { DAY, NIGHT } from "./ink";

const SPAN = 460; // mm

/**
 * What one sees while the AI is at work: a light wanders under the bed, and where it is, the crossings of the grid swell up like
 * beads. Nothing else moves. When the design is there, the light goes out and the design rises (Arrival).
 */
export function Quiet({ geometry, surface, dark, colour, onLeft, adjusting = false }: { geometry: PartGeometry | null; surface: RefObject<Surface | null>; dark: boolean; colour: string; onLeft: () => void; adjusting?: boolean }) {
  const { doing } = useDoing();
  const { invalidate } = useThree();
  const still = useReducedMotion() || adjusting;
  const all = useMemo(() => new Group(), []);
  const beads = useMemo(() => bed(dark, colour), [dark, colour]);
  const arrival = useRef<Arrival | null>(null);
  const shown = useRef<PartGeometry | null | undefined>(undefined);

  useEffect(() => {
    all.add(beads.mesh);
    return () => {
      all.remove(beads.mesh);
      beads.dispose();
    };
  }, [all, beads]);
  useEffect(() => {
    const [before, begins] = [shown.current, shown.current === undefined]; // a design that was there before anything began has long arrived
    shown.current = geometry;
    if (arrival.current) {
      arrival.current.end(surface.current);
      all.remove(arrival.current.all);
      arrival.current = null;
    }
    if (geometry && !begins && before !== geometry && !still) {
      arrival.current = new Arrival(dark ? NIGHT : DAY, geometry, !before);
      all.add(arrival.current.all);
      arrival.current.frame(0, surface.current);
    }
    invalidate();
  }, [all, dark, geometry, invalidate, still, surface]);
  useEffect(() => {
    const design = surface;
    return () => arrival.current?.end(design.current);
  }, [surface]);
  useEffect(() => invalidate(), [doing, invalidate]);

  useFrame((state, delta) => {
    const step = Math.min(delta, 0.05);
    const to = works(doing) ? 1 : 0;
    const strong = beads.strong(still ? to : undefined, to, step, still);
    arrival.current?.frame(step, surface.current);
    const arrived = arrival.current?.over ?? true;
    if (doing === "nothing" && strong < 0.01 && arrived) onLeft();
    else if (!still || strong !== to || !arrived) state.invalidate();
  });
  return <primitive object={all} />;
}

function bed(dark: boolean, colour: string) {
  const uniforms = { uTime: { value: 0 }, uStrong: { value: 0 }, uColour: { value: new Color(colour) }, uGlow: { value: dark ? 0.2 : 0.1 }, uBead: { value: dark ? 0.9 : 0.72 } };
  const material = new ShaderMaterial({
    uniforms, transparent: true, depthWrite: false, blending: dark ? AdditiveBlending : NormalBlending,
    vertexShader: "varying vec2 vAt; void main() { vAt = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
    fragmentShader: `uniform float uTime, uStrong, uGlow, uBead; uniform vec3 uColour; varying vec2 vAt;
      float light(vec2 at) {
        vec2 on = vec2(sin(uTime * .52) * 44., sin(uTime * .79 + 1.1) * 24. + 10.);
        float near = exp(-dot(at - on, at - on) / 3400.);
        return near * (.72 + .28 * sin(length(at) * .085 - uTime * 2.1));
      }
      void main() {
        vec2 crossing = floor(vAt / 10. + .5) * 10.;
        float here = light(crossing);
        float wide = .35 + 2.5 * here;
        float far = length(vAt - crossing);
        float edge = max(fwidth(vAt.x), fwidth(vAt.y));
        float bead = smoothstep(wide + edge, wide - edge, far) * smoothstep(.04, .3, here);
        float glow = light(vAt) * uGlow;
        gl_FragColor = vec4(uColour, max(bead * uBead, glow) * uStrong);
        #include <colorspace_fragment>
      }`,
  });
  const mesh = new Mesh(new PlaneGeometry(SPAN, SPAN), material);
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = -0.12; // on the grid, and under whatever stands there
  mesh.renderOrder = 1;
  return {
    mesh,
    strong(at: number | undefined, to: number, step: number, still: boolean) {
      if (!still) uniforms.uTime.value += step;
      uniforms.uStrong.value = at ?? uniforms.uStrong.value + (to - uniforms.uStrong.value) * (1 - Math.exp(-4.5 * step));
      return uniforms.uStrong.value;
    },
    dispose() {
      mesh.geometry.dispose();
      material.dispose();
    },
  };
}
