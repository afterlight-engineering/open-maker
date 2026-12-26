import { render, screen } from "@testing-library/react";
import { Locked } from "./Colour";

it("says which filament a locked part is always in, and why, and offers nothing to choose", () => {
  render(<Locked filament={{ id: "numakers/pla-plus/pure-white", maker: "Numakers", line: "PLA+", name: "Pure White", hexes: ["#f1ece1"], finish: "", material: "PLA+" }} why="Light comes through white only." />);
  expect(screen.getByText("Always Numakers · PLA+ · Pure White")).toBeVisible();
  expect(screen.getByText(/Light comes through white only\./)).toBeVisible();
  expect(screen.queryByRole("radio")).toBeNull();
});
