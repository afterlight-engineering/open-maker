import { createContext } from "react";

/** How a design is drawn on the screen. Only the picture changes, never the design. */
export type Display = "edges" | "solid" | "wire" | "xray";

/** The ways to draw it, as a CAD program or Blender offers them: the name, and what one sees with it. */
export const DISPLAYS: [Display, string, string][] = [
  ["edges", "Solid with edges", "As it will be printed, with its edges drawn"],
  ["solid", "Solid", "Only its surfaces, without lines"],
  ["wire", "Wireframe", "Every triangle, to see how finely it is made"],
  ["xray", "X-ray", "See through it, to the holes and walls inside"],
];

/** Every shape in the picture asks this, also each part of a design in several. */
export const Shown = createContext<Display>("edges");

/** What the surface gets on top of its plastic, and how its edges are drawn. No edges at all is `null`. */
export function drawn(display: Display): { surface: { transparent?: true; opacity?: number; depthWrite?: false; wireframe?: true }; edges: { depthTest: boolean; opacity?: number } | null } {
  if (display === "solid") return { surface: {}, edges: null };
  if (display === "wire") return { surface: { wireframe: true }, edges: { depthTest: true } };
  // the edges behind a wall show through it, a little fainter than in front
  if (display === "xray") return { surface: { transparent: true, opacity: 0.22, depthWrite: false }, edges: { depthTest: false, opacity: 0.5 } };
  return { surface: {}, edges: { depthTest: true } };
}
