import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { BuiltRevision } from "../api/types";
import type { ViewProps } from "./View";
import { Stage } from "./Stage";

// No 3D in a test: the picture says what it was given.
const given: { last: ViewProps | null } = { last: null };
vi.mock("./View", () => ({ View: (props: ViewProps) => { given.last = props; return <p>In 3D</p>; } }));

const built: BuiltRevision = { kind: "plate", revision: "plate/1", mesh: { vertices: [0, 0, 0, 10, 0, 0, 0, 10, 0], indices: [0, 1, 2] } };
const stage = () => render(<Stage built={built} version={1} colour={{ hexes: ["#cc6633"], finish: "" }} room={{ left: 0, right: 0, top: 0, bottom: 0 }} dimmed={false} area={null} facings={{}} rests={false} seen={built} forSteps={{ title: "Plate", filament: () => undefined, onAsk: () => undefined }} />);
const pick = async (menu: string, row: string) => {
  await userEvent.click(screen.getByRole("button", { name: menu }));
  await userEvent.click(screen.getByRole("button", { name: row }));
};

beforeEach(() => void (given.last = null));

it("draws the design solid, as a wireframe or seen through, as somebody chooses", async () => {
  stage();
  expect(given.last?.display).toBe("edges");
  await pick("Draw it", "Wireframe");
  expect(given.last?.display).toBe("wire");
  await pick("Draw it", "X-ray");
  expect(given.last?.display).toBe("xray");
  await userEvent.click(screen.getByRole("button", { name: "Draw it" }));
  expect(screen.getByRole("button", { name: "X-ray" })).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(screen.getByRole("button", { name: "Solid" }));
  expect(given.last?.display).toBe("solid");
});

it("fills the view with the whole design, and then offers to go back", async () => {
  stage();
  const fill = vi.fn();
  given.last!.aims!.current = { at: vi.fn(), fill };
  expect(screen.queryByRole("button", { name: "Reset view" })).toBeNull();
  await pick("View", "Fill the view");
  expect(fill).toHaveBeenCalledExactlyOnceWith(null);
  expect(screen.getByRole("button", { name: "Reset view" })).toBeInTheDocument();
});

it("measures with the sizes shown, until Done or Escape, and the design can be turned meanwhile", async () => {
  stage();
  await userEvent.click(screen.getByRole("button", { name: "Measure" }));
  expect(given.last).toMatchObject({ sizes: true, measuring: true, choosing: false });
  expect(screen.getByRole("group", { name: "Measure" })).toHaveTextContent("Press two points on the design");
  await userEvent.click(screen.getByRole("button", { name: "Done" }));
  expect(given.last).toMatchObject({ sizes: false, measuring: false });
  expect(screen.getByRole("toolbar", { name: "Look at the design" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Measure" }));
  await userEvent.keyboard("{Escape}");
  expect(given.last?.measuring).toBe(false);
});
