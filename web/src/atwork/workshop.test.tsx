import { act, render, screen } from "@testing-library/react";
import { BoxGeometry, EdgesGeometry, Group, LineBasicMaterial, LineSegments, Mesh, MeshStandardMaterial, PerspectiveCamera, Vector3 } from "three";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PartGeometry } from "../viewer/geometry";
import { announce, type Doing, type State } from "./doing";
import { Words } from "./Words";
import { LAYER, Workshop } from "./workshop";

const camera = new PerspectiveCamera();
camera.position.set(150, 150, 240);

function design() {
  const box = new BoxGeometry(20, 30, 40);
  box.computeBoundingBox();
  const edges = new EdgesGeometry(box);
  const geometry = { surface: box, edges, box: box.boundingBox!, offset: new Vector3(0, 0, 20) } as unknown as PartGeometry;
  const surface = new Mesh(box, new MeshStandardMaterial());
  const lines = new LineSegments(edges, new LineBasicMaterial());
  new Group().add(surface, lines);
  return { geometry, surface, lines };
}
const run = (workshop: Workshop, seconds: number, surface: Mesh | null = null) => {
  let more = true;
  for (let t = 0; t < seconds && more; t += 1 / 30) more = workshop.frame(1 / 30, camera, surface);
  return more;
};

describe("the workshop", () => {
  it("goes on while something is being made, and rests when it is over", () => {
    for (const dark of [true, false]) {
      const workshop = new Workshop(dark, 3);
      for (const doing of ["thinking", "saying", "reading", "drawing", "failed", "thinking"] satisfies Doing[]) {
        workshop.tell(doing, true);
        expect(run(workshop, 25)).toBe(true);
      }
      workshop.tell("waiting", true);
      expect(run(workshop, 5)).toBe(false);
      workshop.dispose(null);
    }
  });

  it("lets a new design rise, and leaves it as it was", () => {
    const { geometry, surface, lines } = design();
    const material = surface.material;
    const workshop = new Workshop(true, 3);
    workshop.tell("drawing", true);
    run(workshop, 3);
    workshop.tell("saying", false);
    workshop.stands(geometry, surface, true);
    expect(material.opacity).toBe(0);
    expect(surface.parent!.scale.z).toBe(1); // whole, for its shadow
    run(workshop, 0.4, surface);
    expect(surface.parent!.scale.z).toBeLessThan(0.1);
    run(workshop, 4, surface);
    expect([material.opacity, material.transparent, surface.parent!.scale.z, lines.material.visible]).toEqual([1, false, 1, true]);
    workshop.leave();
    run(workshop, 4, surface);
    expect(workshop.left).toBe(true);
  });

  it("leaves it whole too when somebody goes away in the middle of it", () => {
    const { geometry, surface, lines } = design();
    const workshop = new Workshop(false, 3);
    workshop.stands(geometry, surface, true);
    run(workshop, 0.6, surface);
    workshop.dispose(surface);
    expect([surface.material.opacity, surface.parent!.scale.z, lines.material.visible]).toEqual([1, 1, true]);
  });

  it("is one still picture for whoever asked for less motion", () => {
    const workshop = new Workshop(true, 3);
    workshop.calm(true);
    workshop.tell("thinking", true);
    expect(workshop.frame(1 / 60, camera, null)).toBe(false);
    workshop.leave();
    workshop.frame(1 / 60, camera, null);
    expect(workshop.left).toBe(true);
  });

  it("stands on a layer of its own, so that its shadow never gets into the design's", () => {
    const workshop = new Workshop(true, 3);
    workshop.all.traverse((one) => expect(one.layers.mask).toBe(1 << LAYER));
  });
});

describe("the words under it", () => {
  const state = (more: Partial<State>): State => ({ doing: "thinking", says: "Thinking about it", step: 0, first: true, hand: false, since: 0, ...more });
  afterEach(() => {
    vi.useRealTimers();
    announce(state({ doing: "nothing", says: "" }), true);
  });

  it("say after twenty seconds how long it has been, and never how much is left", () => {
    vi.useFakeTimers();
    announce(state({}), true);
    render(<Words style={{}} />);
    act(() => vi.advanceTimersByTime(19_000));
    expect(screen.getByRole("status").textContent).toBe("Thinking about it");
    act(() => vi.advanceTimersByTime(6_000));
    expect(screen.getByRole("status").textContent).toBe("Thinking about it25 seconds");
    act(() => vi.advanceTimersByTime(100_000));
    expect(screen.getByRole("status").textContent).toBe("Thinking about it2 min 5 s");
    expect(screen.getByRole("status").textContent).not.toContain("%");
  });

  it("leave the picture alone when a design is there", () => {
    announce(state({ first: false }), true);
    render(<Words style={{}} />);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("don't flash up when something drawn by hand is there at once", () => {
    vi.useFakeTimers();
    announce(state({ doing: "drawing", says: "Drawing it", hand: true }), true);
    render(<Words style={{}} />);
    expect(screen.queryByRole("status")).toBeNull();
    act(() => vi.advanceTimersByTime(800));
    expect(screen.getByRole("status").textContent).toBe("Drawing it");
  });
});
