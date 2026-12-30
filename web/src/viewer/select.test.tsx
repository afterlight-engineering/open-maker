import { act, fireEvent, render, screen } from "@testing-library/react";
import { Vector3 } from "three";
import plate from "../test/plate.json";
import { detail, featuresOf, type Feature } from "./features";
import type { Pointed } from "./pick";
import type { Finder } from "./Pointer";
import { SelectLayer } from "./SelectLayer";

const { all, holes, edges } = featuresOf(plate);
const edge = edges.find((one) => one.size === "36 mm")!;

describe("pointing at a spot", () => {
  const does = { onHover: vi.fn(), onFeature: vi.fn(), onSelect: vi.fn(), onCancel: vi.fn() };
  /** Left of 100 there is the edge, from there on nothing. */
  const finder: Finder = { at: (x) => (x < 100 ? { feature: edge, point: new Vector3() } : null), hit: () => null, screen: () => () => [50, 60, 1] };
  const layer = () => screen.getByRole("application");
  const frame = () => act(async () => { await new Promise((done) => window.requestAnimationFrame(done)); });
  const open = (features: Feature[] = [edge, holes[0]!]) => render(<SelectLayer finder={finder} features={() => features} {...does} />);
  beforeEach(() => {
    vi.clearAllMocks();
    Element.prototype.setPointerCapture = vi.fn();
  });

  it("says what the pointer is on before anything is pressed", async () => {
    open();
    fireEvent.pointerMove(layer(), { clientX: 40, clientY: 10 });
    await frame();
    expect(screen.getByRole("status")).toHaveTextContent("Edge, 36 mm");
    expect(does.onHover).toHaveBeenLastCalledWith(edge);
    fireEvent.pointerMove(layer(), { clientX: 140, clientY: 10 });
    await frame();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    expect(does.onHover).toHaveBeenLastCalledWith(null);
    expect(does.onFeature).not.toHaveBeenCalled();
  });

  it("names the new feature under a still pointer when the drawing is ready", async () => {
    const draw = (ready: Finder | null) => <SelectLayer finder={ready} features={() => all} {...does} />;
    const { rerender } = render(draw(finder));
    fireEvent.pointerMove(layer(), { clientX: 40, clientY: 10 });
    await frame();
    expect(screen.getByRole("status")).toHaveTextContent("Edge, 36 mm");
    rerender(draw(null));
    await frame();
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
    fireEvent.keyDown(layer(), { key: "Enter" });
    expect(does.onFeature).not.toHaveBeenCalled();
    rerender(draw({ ...finder, at: () => ({ feature: holes[0]!, point: new Vector3() }) }));
    await frame();
    expect(screen.getByRole("status")).toHaveTextContent("Hole, 6 mm across");
  });

  it.each(["pointerCancel", "lostPointerCapture"] as const)("resumes hover after %s without taking a box", async (end) => {
    open();
    fireEvent.pointerDown(layer(), { clientX: 10, clientY: 10 });
    fireEvent.pointerMove(layer(), { clientX: 80, clientY: 60 });
    fireEvent[end](layer());
    fireEvent.pointerMove(layer(), { clientX: 40, clientY: 30 });
    await frame();
    expect(screen.getByRole("status")).toHaveTextContent("Edge, 36 mm");
    fireEvent.pointerUp(layer(), { clientX: 40, clientY: 30 });
    expect(does.onSelect).not.toHaveBeenCalled();
    expect(does.onFeature).not.toHaveBeenCalled();
  });

  it("takes the edge with a press, a box with a drag, and a small patch where there is no edge and no face", () => {
    open();
    const press = (from: [number, number], to = from) => {
      fireEvent.pointerDown(layer(), { clientX: from[0], clientY: from[1] });
      fireEvent.pointerUp(layer(), { clientX: to[0], clientY: to[1] });
    };
    press([40, 10]);
    expect(does.onFeature).toHaveBeenCalledExactlyOnceWith(expect.objectContaining<Partial<Pointed>>({ feature: edge }));
    press([20, 10], [60, 50]);
    expect(does.onSelect).toHaveBeenLastCalledWith({ x: 20, y: 10, width: 40, height: 40 });
    press([200, 50]);
    expect(does.onSelect).toHaveBeenLastCalledWith({ x: 192, y: 42, width: 16, height: 16 });
  });

  it("can be done with the keyboard alone", () => {
    open();
    expect(layer()).toHaveFocus();
    fireEvent.keyDown(layer(), { key: "ArrowRight" });
    fireEvent.keyDown(layer(), { key: "ArrowRight" });
    expect(screen.getByRole("status")).toHaveTextContent("Hole, 6 mm across");
    fireEvent.keyDown(layer(), { key: "ArrowLeft" });
    fireEvent.keyDown(layer(), { key: "Enter" });
    expect(does.onFeature).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ feature: edge }));
    fireEvent.keyDown(layer(), { key: "Escape" });
    expect(does.onCancel).toHaveBeenCalledOnce();
  });
});

it("tells an AI where the thing is that was pressed, in the program's own numbers", () => {
  const long = edges.find((one) => one.size === "36 mm" && one.low.z > 0 && one.low.y > 0)!;
  expect([detail(long), detail({ ...long, line: [...long.line].reverse() })]).toContain("edge of 36 mm from (-16, 10, 5) to (20, 10, 5)");
  expect(detail(holes[0]!)).toMatch(/^hole, 6 mm across, radius 3 mm, centre \(0, 0, 0\), axis \(0, 0, -?1\)$/);
  expect(all.filter((one) => one.name === "Flat face").map(detail)).toContain("flat face, 40 × 20 mm, normal (0, 0, 1)");
});
