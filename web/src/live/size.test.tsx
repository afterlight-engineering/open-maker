import { act, fireEvent, render, screen } from "@testing-library/react";
import type { Mesh, Size, Version } from "../api/types";
import { atPercent, percentOf } from "../byhand/edits";
import { Adjust } from "../components/Adjust";
import { PartsCard, type PartOfDesign, type Parts } from "../parts";
import { grown, poseOf, posesOf } from "../parts/pose";
import { sizeOf } from "../viewer/geometry";
import { follow, type Drawn } from "./follow";
import { forget, toSave, useChanges, useMoving, type Changes } from "./live";
import { useMovingGeometry } from "./useMovingGeometry";

const block = (x: number, y: number, z: number): Mesh => ({
  vertices: [0, 0, 0, x, 0, 0, x, y, 0, 0, y, 0, 0, 0, z, x, 0, z, x, y, z, 0, y, z],
  indices: [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7],
});
const wide: Size = { value: 40, min: 20, max: 80, step: 1, label: "Width" };

describe("a shape that is larger as a whole", () => {
  const schema = { wide };
  const first: Drawn = { sizes: { wide: 40 }, mesh: block(40, 20, 10), size_mm: [40, 20, 10] };

  it("is the one that is there, stretched the same way along every axis", () => {
    expect(follow([first], schema, { wide: 40 }, {}, 150)).toEqual({ mesh: first.mesh, stretch: [1.5, 1.5, 1.5], size_mm: [60, 30, 15], percent: 100 });
  });

  it("is the real one as soon as that is there, and helps with every other size of the whole", () => {
    const real: Drawn = { ...first, mesh: block(60, 30, 15), percent: 150 };
    expect(follow([first, real], schema, { wide: 40 }, {}, 150)).toMatchObject({ mesh: real.mesh, stretch: [1, 1, 1], size_mm: [60, 30, 15], percent: 150 });
    expect(follow([real], schema, { wide: 40 }, {}, 75)).toMatchObject({ mesh: real.mesh, stretch: [0.5, 0.5, 0.5], size_mm: [30, 15, 7.5] });
  });

  it("does not guess which slide to move from an unrelated or ambiguous size", () => {
    const drawer = { name: "Drawer", triangles: 6, size_mm: [35, 15, 6], lies_on: "bottom", opens: { to: "front", by: 40 } };
    const one = { ...first, mesh: { ...first.mesh, parts: [drawer] } };
    expect(follow([one], schema, { wide: 60 })).not.toHaveProperty("parts");
    expect(follow([one], { wide: { ...wide, label: "Travel", kind: "angle" } }, { wide: 60 })).not.toHaveProperty("parts");
    const pair = { ...first, mesh: { ...first.mesh, parts: [drawer, { ...drawer, name: "Second" }] } };
    expect(follow([pair], { wide: { ...wide, label: "Travel" } }, { wide: 60 })).not.toHaveProperty("parts");
  });

  it("goes along with another slider as its program says, only larger", () => {
    const real: Drawn = { ...first, mesh: block(80, 40, 20), percent: 200 };
    expect(follow([real], schema, { wide: 50 }, { wide: [1, 0, 0] }, 200)).toMatchObject({ stretch: [1.25, 1, 1], size_mm: [100, 40, 20] });
    const [thin, thick]: Drawn[] = [{ ...first, sizes: { wide: 30 }, mesh: block(30, 20, 10), size_mm: [30, 20, 10] }, first];
    expect(follow([thin!, thick!], schema, { wide: 50 }, {}, 200)).toMatchObject({ from: first.mesh, to: thin!.mesh, stretch: [2, 2, 2], size_mm: [100, 40, 20] });
  });
});

describe("the slider for all of it", () => {
  const at = (number: number, percent = 100): Version => ({ design: "tray-1", number, why: "", made_at: "", size_mm: [40, 20, 10].map((side) => (side * percent) / 100), notes: [], sizes: { wide: 40 }, schema: { wide }, code: "", ours: true, edits: atPercent(percent), mesh: block(0.4 * percent, 0.2 * percent, 0.1 * percent) });
  let asked: { path: string; edits?: unknown; fine?: boolean; sizes: Record<string, number>; answer: (mesh: Mesh, size_mm: number[]) => void }[];
  let changes: Changes;
  let seen: ReturnType<typeof useMoving>;
  let shown: ReturnType<typeof useMovingGeometry>;
  const Page = ({ version }: { version: Version }) => {
    seen = useMoving(version);
    changes = useChanges(version);
    shown = useMovingGeometry({ kind: "tray-1", revision: "tray-1/1", mesh: version.mesh, of: version });
    return <Adjust version={version} rests={null} saving={false} unsaved={null} colour="" checks={null} checking={0} onChecking={vi.fn()} onCheck={vi.fn()} onFix={vi.fn()} onProgram={vi.fn()} onFold={vi.fn()} />;
  };
  const slider = (name = "Size") => screen.getByRole("slider", { name: `${name}, slider` });
  const slide = (to: number, name?: string) => {
    fireEvent.pointerDown(slider(name));
    fireEvent.change(slider(name), { target: { value: to } });
  };
  const letGo = () => act(async () => { fireEvent.pointerUp(slider()); });
  const drawings = () => asked.filter((one) => one.path === "/api/moving");

  beforeEach(() => {
    asked = [];
    vi.stubGlobal("fetch", vi.fn((path: string, { body }: { body: string }) => new Promise((done) => {
      asked.push({ path, ...(JSON.parse(body) as { sizes: Record<string, number> }), answer: (mesh, size_mm) => done({ json: async () => ({ ok: true, data: { mesh, size_mm } }) }) });
      if (path !== "/api/moving") done({ json: async () => ({ ok: true, data: { slopes: {} } }) });
    })));
  });
  afterEach(() => {
    forget();
    vi.unstubAllGlobals();
  });

  it("comes first on every design, also on one that was made before there was such a slider", () => {
    render(<Page version={{ ...at(1), edits: undefined }} />);
    expect(screen.getAllByRole("slider").map((one) => one.getAttribute("aria-label"))).toEqual(["Size, slider", "Width, slider"]);
    expect(slider()).toHaveValue("100");
    expect(screen.queryByText(/Holes for screws/)).toBeNull();
  });

  it.each(["release", "cancel"])("restores the dense view on %s, even with a final pending", async (end) => {
    const version = at(1);
    const faces = version.mesh.indices;
    version.mesh.indices = Array.from({ length: 300_000 }, (_, i) => faces[i % faces.length]!);
    render(<Page version={version} />);
    expect(shown.denseDragging).toBe(false);
    slide(130);
    expect(shown.denseDragging).toBe(true);
    expect(shown.geometry!.mesh).toBe(version.mesh);
    if (end === "cancel") await act(async () => { fireEvent.pointerCancel(slider()); });
    else await letGo();
    expect(drawings()).toHaveLength(1);
    expect(shown.adjusting).toBe(true);
    expect(shown.denseDragging).toBe(false);
  });

  it("asks for no drawing while the hand is on it, and for one when it lets go", async () => {
    render(<Page version={at(1)} />);
    for (const to of [110, 130, 150]) slide(to);
    expect(shown.denseDragging).toBe(false);
    expect(drawings()).toEqual([]);
    expect(seen).toMatchObject({ size_mm: [60, 30, 15], stand: { stretch: [1.5, 1.5, 1.5] } });
    expect(sizeOf(shown.geometry!.box).toArray()).toEqual([60, 30, 15]);
    expect(shown.larger).toBe(1); // the mesh is still the one of the version
    expect(screen.getByText("60 × 30 × 15 mm")).toBeVisible();
    expect(screen.getByText("Holes for screws or bulbs grew too.")).toBeVisible();
    await letGo();
    expect(drawings()).toMatchObject([{ fine: true, sizes: { wide: 40 }, edits: atPercent(150) }]);
    expect(asked.find((one) => one.path === "/api/unsaved")).toMatchObject({ sizes: {}, edits: atPercent(150) });
    await act(async () => drawings()[0]!.answer(block(60, 30, 15), [60, 30, 15]));
    expect(seen).toMatchObject({ size_mm: [60, 30, 15], stand: { stretch: [1, 1, 1] } });
    expect(shown.larger).toBe(1.5); // now it is drawn larger, and so its parts move further
    expect(toSave(at(1))).toEqual({ sizes: {}, bent: {}, edits: atPercent(150) });
  });

  it("says also of each part how large it is now", async () => {
    const parts = [{ name: "Lid", size_mm: [40, 20, 4] }] as PartOfDesign[];
    render(<><Page version={at(1)} /><PartsCard parts={{ list: parts, hidden: new Set(), open: new Set(), joints: [], about: null } as unknown as Parts} of={at(1)} left={0} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} /></>);
    expect(screen.getByRole("button", { name: /^Lid/ })).toHaveTextContent("40 × 20 × 4 mm");
    slide(150);
    expect(screen.getByRole("button", { name: /^Lid/ })).toHaveTextContent("60 × 30 × 6 mm");
  });

  it("says nothing about how the parts fit while they have another size than the one that was measured", () => {
    const about = { parts: [], together: [{ id: "fit-1-2", label: "Box and Lid", status: "good", says: "0.3 mm of air on every side." }] };
    render(<><Page version={at(1)} /><PartsCard parts={{ list: [], hidden: new Set(), open: new Set(), joints: [], fresh: true, about } as unknown as Parts} of={at(1)} left={0} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} /></>);
    expect(screen.getByText(/0.3 mm of air/)).toBeVisible();
    slide(50);
    expect(screen.queryByText(/0.3 mm of air/)).toBeNull();
    slide(100);
    expect(screen.getByText(/0.3 mm of air/)).toBeVisible();
  });

  it("moves an open drawer on the first drag, through redraws, undo and reset without saving", async () => {
    const version = at(1, 88);
    const mesh = (by: number): Mesh => ({
      ...version.mesh,
      parts: [
        { name: "Case", triangles: 6, size_mm: [35.2, 17.6, 8.8], lies_on: "bottom", opens: null },
        { name: "Drawer", triangles: 6, size_mm: [30, 15, 6], lies_on: "bottom", opens: { to: "front", by } },
      ],
    });
    const label = "Opening distance";
    const saved = mesh(545.6);
    render(<Page version={{ ...version, mesh: saved, sizes: { travel: 620 }, schema: { travel: { value: 620, min: 100, max: 620, step: 10, label } } }} />);
    const still = { move: [0, 0, 0], begins: 0, ends: 1, opens: null };
    const moves = [still, { ...still, opens: { move: [0, -545.6, 0] } }];
    const position = (open = 1) => {
      const { parts, stretch } = shown.geometry!;
      return posesOf(parts, grown(moves, shown.larger), 0, [0, open], [0, 0])[1]!.elements[13] * stretch[1];
    };
    slide(100, label);
    expect(position()).toBeCloseTo(-88);
    expect(position(0)).toBe(0);
    await act(async () => drawings()[0]!.answer(mesh(88), version.size_mm));
    slide(300, label);
    expect(position()).toBeCloseTo(-264);
    await act(async () => { fireEvent.pointerUp(slider(label)); });
    await act(async () => drawings().at(-1)!.answer(mesh(264), version.size_mm));
    expect(position()).toBeCloseTo(-264);
    slide(200);
    expect(position()).toBeCloseTo(-600);
    await letGo();
    await act(async () => changes.undo!());
    expect(position()).toBeCloseTo(-264);
    await act(async () => changes.reset());
    expect(position()).toBeCloseTo(-545.6);
    expect(saved.parts![1]!.opens).toEqual({ to: "front", by: 545.6 });
    expect(asked.some((one) => one.path === "/api/resize")).toBe(false);
  });

  it("keeps the same slide travel when a drawing replaces the stretched preview", async () => {
    render(<Page version={at(1)} />);
    const drawer = { move: [0, 0, 0], begins: 0, ends: 1, opens: { move: [0, -600, 0] } };
    const travel = () => poseOf(grown([drawer], shown.larger)[0], 0, 1).elements[13] * shown.geometry!.stretch[1]!;
    slide(200);
    expect(travel()).toBe(-1200);
    await letGo();
    await act(async () => drawings()[0]!.answer(block(80, 40, 20), [80, 40, 20]));
    expect(travel()).toBe(-1200);
    slide(50);
    await letGo();
    expect(travel()).toBe(-300);
    await act(async () => changes.undo!());
    expect(travel()).toBe(-1200);
    await act(async () => changes.reset());
    expect(travel()).toBe(-600);
  });

  it("goes back with Undo and with Reset", async () => {
    render(<Page version={at(1)} />);
    slide(150);
    await letGo();
    slide(60);
    await letGo();
    expect(screen.getByText("Holes for screws or bulbs shrank too.")).toBeVisible();
    await act(async () => changes.undo!());
    expect(slider()).toHaveValue("150");
    await act(async () => changes.reset());
    expect([slider().getAttribute("value"), changes.unsaved, seen]).toEqual(["100", false, null]);
    await act(async () => changes.undo!());
    expect(changes.unsaved).toBe(true);
  });

  it("can be typed further than it slides, and no further than makes sense", async () => {
    render(<Page version={at(1)} />);
    const type = (text: string) => act(async () => {
      fireEvent.change(screen.getByRole("textbox", { name: "Size" }), { target: { value: text } });
      fireEvent.keyDown(screen.getByRole("textbox", { name: "Size" }), { key: "Enter" });
    });
    await type("62.5");
    expect([percentOf(toSave(at(1))!.edits), seen!.size_mm]).toEqual([62.5, [25, 12.5, 6.25]]);
    await type("66,67");
    expect(percentOf(toSave(at(1))!.edits)).toBe(66.67);
    await type("350");
    expect([percentOf(toSave(at(1))!.edits), seen!.size_mm]).toEqual([350, [140, 70, 35]]);
    await type("99999");
    expect(percentOf(toSave(at(1))!.edits)).toBe(2000);
    await type("1");
    expect(percentOf(toSave(at(1))!.edits)).toBe(5);
  });

  it("stays while another slider moves, and a version that has it goes back to 100", async () => {
    render(<Page version={at(1, 150)} />);
    expect([slider().getAttribute("value"), changes.unsaved]).toEqual(["150", false]);
    slide(60, "Width");
    expect(drawings()).toMatchObject([{ fine: false, sizes: { wide: 60 } }]);
    expect(drawings()[0]).not.toHaveProperty("edits"); // the server knows it from the version
    expect(seen!.size_mm).toEqual([90, 30, 15]);
    await act(async () => { fireEvent.pointerUp(slider("Width")); });
    slide(100);
    await letGo();
    expect(toSave(at(1, 150))).toEqual({ sizes: { wide: 60 }, bent: {}, edits: [] });
    expect(seen!.size_mm).toEqual([60, 20, 10]);
  });
});
