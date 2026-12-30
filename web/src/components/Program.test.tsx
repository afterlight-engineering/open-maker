import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Version } from "../api/types";
import { Program } from "./Program";

const code = "from build123d import *\nimport math\n# Edge.make_spline\nouter=Solid.make_loft(a)\ninner=Solid.make_loft(b)\nreturn outer.cut(inner).fillet(r, lip)";
const header = "# Open Maker: rounded loft mesh\n";

function openProgram(source: string) {
  const version: Version = { design: "test", number: 4, why: "", made_at: "", ours: true, code: source, sizes: {}, schema: {}, notes: [], mesh: { vertices: [], indices: [] }, size_mm: [1, 1, 1] };
  const onDraw = vi.fn().mockResolvedValue(false);
  const onClose = vi.fn();
  render(<Program version={version} busy={false} trouble={null} onDraw={onDraw} onClose={onClose} />);
  return { onDraw, onClose };
}

it("changes only the draft until Draw and leaves the original available on failure", async () => {
  const { onDraw, onClose } = openProgram(code);
  const box = screen.getByRole("checkbox", { name: /faster mesh/i });
  expect(box).not.toBeChecked();
  fireEvent.click(box);
  expect(onDraw).not.toHaveBeenCalled();
  expect(screen.getByRole("textbox")).toHaveValue(header + code);
  fireEvent.click(screen.getByRole("button", { name: "Draw it" }));
  await waitFor(() => expect(onDraw).toHaveBeenCalledWith(header + code));
  expect(onClose).not.toHaveBeenCalled();
  fireEvent.click(box);
  expect(screen.getByRole("textbox")).toHaveValue(code);
  expect(screen.getByRole("button", { name: "Draw it" })).toBeDisabled();
});

it("can return to the full kernel even if the draft no longer matches", () => {
  openProgram(header + "return Box(1, 2, 3)");
  const box = screen.getByRole("checkbox");
  expect(box).toBeChecked();
  fireEvent.click(box);
  expect(screen.getByRole("textbox")).toHaveValue("return Box(1, 2, 3)");
  expect(screen.queryByRole("checkbox")).toBeNull();
});
