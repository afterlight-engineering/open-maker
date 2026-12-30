import { render } from "@testing-library/react";
import { PrinterPicture } from "./PrinterPicture";
import type { PrintDevice } from "./devices";

const printer: PrintDevice = { id: "example", preview: { size: [256, 256, 256] } };

it("draws each frame, including a resin cover, even without a model name", () => {
  const { container, rerender } = render(<PrinterPicture device={{ id: "unknown" }} />);
  const picture = () => container.querySelector("svg")!;
  expect(picture()).toHaveAttribute("aria-hidden", "true");
  const shapes = new Set<string>();
  for (const frame of ["gantry", "cantilever", "enclosed"] as const) {
    rerender(<PrinterPicture device={{ ...printer, preview: { size: [256, 256, 256], appearance: { frame } } }} />);
    shapes.add(picture().innerHTML);
  }
  const enclosed = picture().innerHTML;
  rerender(<PrinterPicture device={{ ...printer, preview: { size: [256, 256, 256], enclosed: true } }} />);
  expect(picture().innerHTML).toEqual(enclosed);
  rerender(<PrinterPicture device={{ ...printer, kind: "resin" }} />);
  shapes.add(picture().innerHTML);
  expect(shapes.size).toBe(4);
});

it("uses the printer dimensions and keeps each card's colours separate", () => {
  const custom = { ...printer, preview: { size: [350, 270, 200], appearance: { body: "#ced5d8", accent: "#35856d" } } };
  const { container } = render(<><PrinterPicture device={printer} /><PrinterPicture device={custom} /></>);
  const [first, second] = container.querySelectorAll("svg");
  expect(first!.outerHTML).not.toContain("#35856d");
  expect(second!.outerHTML).toContain("#ced5d8");
  expect(second!.outerHTML).toContain("#35856d");
  expect(second!.getAttribute("viewBox")).not.toEqual(first!.getAttribute("viewBox"));
  const ids = [...container.querySelectorAll("[id]")].map((one) => one.id);
  expect(ids.length).toBeGreaterThan(1);
  expect(new Set(ids).size).toBe(ids.length);
});
