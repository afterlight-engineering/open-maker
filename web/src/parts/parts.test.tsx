import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { Box3, Vector3 } from "three";
import type { BuiltRevision, Filament, Mesh } from "../api/types";
import { featuresOf } from "../viewer/features";
import { blender, partGeometry } from "../viewer/geometry";
import { meant } from "../viewer/pick";
import type { About } from "./about";
import { asItStands, eachOf, nearest } from "./each";
import { filamentsOf, PartsCard } from "./PartsCard";
import { beginnings, lifted, partsBetween, poseOf, posesOf, shade, spreadOf, type Moves, type PartOfDesign } from "./pose";
import { roomBeside } from "./room";
import { SaveParts } from "./SaveParts";
import { follow, together } from "./spread";
import { useParts } from "./useParts";
import { forget, toSave, useChanges, type Changes } from "../live/live";

const part = (name: string, triangles: number): PartOfDesign => ({ name, triangles, size_mm: [40, 40, 7], lies_on: "bottom", opens: null });
const box = part("Box", 2);
const lid = part("Lid", 1);
const still: Moves = { move: [0, 0, 0], begins: 0, ends: 1, opens: null };
const about: About = {
  parts: [still, { move: [0, 0, 20], begins: 0, ends: 1, opens: { move: [0, 0, 30] } }],
  together: [{ id: "fit-1-2", label: "Box and Lid", status: "good", says: "0.3 mm of air on every side. That goes together well." }],
  bed: { fits: true, says: "All of them fit side by side on a printer of 256 × 256 × 256 mm." },
};
const built = (revision: string, parts: PartOfDesign[] | undefined = [box, lid], triangles = 3): BuiltRevision => ({ kind: revision.split("/")[0]!, revision, mesh: { vertices: [], indices: Array(triangles * 3).fill(0) as number[], parts } });

const answers = (data: unknown, ok = true) => vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify({ ok, data }), { status: ok ? 200 : 404 }));
afterEach(() => vi.restoreAllMocks());

describe("where a part is", () => {
  const at = (moves: Moves, apart: number, open: number, from = new Vector3()) => from.applyMatrix4(poseOf(moves, apart, open)).toArray().map((one) => Number(one.toFixed(3)) + 0);

  it("goes with the slider, and only while it is its turn", () => {
    const second: Moves = { move: [0, -40, 0], begins: 0.5, ends: 1, opens: null };
    expect([0, 0.5, 0.75, 1].map((apart) => at(second, apart, 0)[1])).toEqual([0, 0, -20, -40]);
  });

  it("opens in one direction, or round an edge that stays where it is", () => {
    expect(at(about.parts[1]!, 0, 0.5)).toEqual([0, 0, 15]);
    const hinge: Moves = { ...still, opens: { turn: -90, point: [0, 30, 40], along: [1, 0, 0] } };
    expect(at(hinge, 0, 1, new Vector3(5, 30, 40))).toEqual([5, 30, 40]);
    expect(at(hinge, 0, 1, new Vector3(5, -30, 40))).toEqual([5, 30, 100]); // the front of the lid stands above the hinge
  });

  it("is seen whole: the eye steps back as far as the parts spread, and comes back to where it was", () => {
    const whole = new Box3(new Vector3(0, 0, 0), new Vector3(10, 10, 10));
    const { far, shift } = spreadOf([whole, whole], [poseOf(still, 1, 0), poseOf({ ...still, move: [0, 0, 10] }, 1, 0)], whole);
    expect(far).toBeCloseTo(Math.sqrt(600 / 300));
    expect(shift.toArray()).toEqual([0, 0, 5]);
    const [looksAt, eye, seen] = [new Vector3(1, 2, 3), new Vector3(4, 6, 8), { current: together() }];
    expect(follow(seen, { far: 2, shift: new Vector3(0, 5, 0) }, [[looksAt, eye]])).toBe(true);
    expect([looksAt.toArray(), eye.toArray()]).toEqual([[1, 7, 3], [7, 15, 13]]);
    follow(seen, together(), [[looksAt, eye]]);
    expect([looksAt.toArray(), eye.toArray()]).toEqual([[1, 2, 3], [4, 6, 8]]);
    expect(follow(seen, seen.current, [[looksAt, eye]])).toBe(false); // nothing is drawn when nothing changed
  });

  it("begins in the mesh where the part before it ends", () => {
    expect(beginnings([box, lid, box])).toEqual([0, 2, 3]);
  });

  it("can be told from its neighbour, whatever the colour", () => {
    for (const colour of ["#7fb8ad", "#f3f1ea", "#3a3b3d"]) {
      const [first, second] = [shade(colour, 0), shade(colour, 1)];
      expect(first).toBe(colour);
      expect(second).toMatch(/^#[0-9a-f]{6}$/);
      expect(second).not.toBe(colour);
    }
  });
});

describe("the parts on the graphics card", () => {
  it("rise as they stand: the lines of an arm that is bent at first are bent, too", () => {
    const [left, right] = blocks(5).parts!;
    const whole = partGeometry({ ...blocks(5), parts: [left!, { ...right!, on: "Left", bends: { label: "Arm", round: [[20, 0, 0], [20, 1, 0]], from: -90, to: 0, at: -90 } }] });
    const stands = asItStands(whole);
    expect(stands.box.max.toArray().map((one) => Math.round(one))).toEqual([20, 10, 10]); // it stands upright, and leans to nobody's side
    expect(whole.box.max.x).toBe(30);
    expect([asItStands(whole) === stands, asItStands(partGeometry(blocks(5))).box.max.x]).toEqual([true, 30]);
  });

  /** Two blocks beside each other, 10 mm wide and `high` mm high. */
  const blocks = (high: number): Mesh => ({
    vertices: [0, 20].flatMap((x) => [x, 0, 0, x + 10, 0, 0, x + 10, 10, 0, x, 10, 0, x, 0, high, x + 10, 0, high, x + 10, 10, high, x, 10, high]),
    indices: [0, 8].flatMap((from) => [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7].map((corner) => corner + from)),
    parts: [part("Left", 12), part("Right", 12)],
  });

  it("are the same corners, and each draws only its own", () => {
    const whole = partGeometry(blocks(5));
    const [left, right] = eachOf(whole) as [ReturnType<typeof eachOf>[number], ReturnType<typeof eachOf>[number]];
    expect(right.surface.getAttribute("position")).toBe(whole.surface.getAttribute("position"));
    expect([left.surface.drawRange, right.surface.drawRange]).toEqual([{ start: 0, count: 36 }, { start: 36, count: 36 }]);
    expect([left.edges.drawRange, right.edges.drawRange]).toEqual([{ start: 0, count: 24 }, { start: 24, count: 24 }]); // a block has 12 edges
    expect(right.own.min.toArray()).toEqual([20, 0, 0]);
    const gone = vi.fn();
    right.surface.addEventListener("dispose", gone);
    whole.surface.dispose();
    expect(gone).toHaveBeenCalledOnce();
  });

  it("move along while a hand is on a slider", () => {
    const between = blender();
    const [low, high] = [blocks(5), blocks(9)];
    const first = eachOf(between.at(low, high, 0));
    const then = eachOf(between.at(low, high, 0.5));
    expect(then[1]!.surface).toBe(first[1]!.surface);
    expect(then[1]!.own.max.z).toBe(7);
  });

  it("tell whose a spot is, and one that is hidden can't be meant", () => {
    const mesh = blocks(5);
    const area = { min: [22, 2, 5], max: [28, 8, 5] } as never;
    expect(nearest(partGeometry(mesh), area)).toBe(1);
    const found = featuresOf(mesh);
    const screen = (point: Vector3) => [point.x * 10, point.y * 10, 100 - point.z] as const;
    expect(meant(found, () => screen, null, 200, 50)?.feature.on).toBeGreaterThanOrEqual(12);
    expect(meant(found, (triangle) => (triangle < 12 ? screen : null), null, 200, 50)).toBeNull();
  });
});

describe("the room for the card", () => {
  const room = { left: 0, right: 388, top: 64, bottom: 78 };
  beforeAll(() => {
    for (const [name, wide] of [["--side-least", 236], ["--x12", 12], ["--gap", 10]]) document.documentElement.style.setProperty(name as string, `${wide}px`); // as in sizes.css, on a laptop
  });

  it("is taken from the design where there is enough, and the design moves over", () => {
    expect(roomBeside({ ...room, left: 292 }, 1512, true)).toMatchObject({ left: 292, narrow: false, none: false, room: { left: 292 + 248 } });
    expect(roomBeside(room, 1512, false).room).toBe(room); // folded
  });

  it("is not taken where the design needs it, and there is no card where it would be cut off", () => {
    expect(roomBeside({ ...room, left: 292 }, 1100, true)).toMatchObject({ narrow: true, none: false, room: { left: 292 } });
    expect(roomBeside({ ...room, left: 272 }, 800, true).none).toBe(true);
  });
});

describe("what one can do with the parts", () => {
  const having = (first: BuiltRevision | null) => renderHook(({ shown }) => useParts(shown, false), { initialProps: { shown: first } });

  it("is nothing for a design in one part, or when they don't add up to its mesh", () => {
    answers(about);
    expect(having(null).result.current).toBeNull();
    expect(having(built("one/1", [])).result.current).toBeNull();
    expect(having(built("one/3", [box])).result.current).toBeNull();
    expect(having(built("one/4", [box, lid], 7)).result.current).toBeNull();
  });

  it("is a lithophane alone, too, so that it can be lit before there is a lamp around it", () => {
    answers(about);
    const panel = { ...lid, name: "Lithophane", relief: { style: "curved", inner_radius: 60, arc: 90, height: 40, thick: 3, thin: 0.8, z: 0 } } as PartOfDesign;
    expect(having(built("lamp/1", [panel], 1)).result.current?.list.map((one) => one.name)).toEqual(["Lithophane"]);
  });

  it("opens a lid or pulls apart, but not both at once, and a lit part is never hidden", async () => {
    answers(about);
    const { result } = having(built("tin/1"));
    await waitFor(() => expect(result.current?.fresh).toBe(true));
    act(() => result.current!.pull(0.6));
    expect(result.current).toMatchObject({ apart: 0.6, moved: true });
    act(() => result.current!.lift(1));
    expect(result.current).toMatchObject({ apart: 0, open: new Set([1]), moved: true });
    act(() => result.current!.close());
    expect(result.current!.moved).toBe(false);
    act(() => result.current!.light(1));
    act(() => result.current!.hide(1));
    expect(result.current).toMatchObject({ lit: null, hidden: new Set([1]) });
    act(() => result.current!.light(1));
    expect(result.current).toMatchObject({ lit: 1, hidden: new Set() });
    act(() => result.current!.light(1));
    expect(result.current!.lit).toBeNull();
  });

  it("stays when a size changes, and begins anew with another design", async () => {
    answers(about);
    const { result, rerender } = having(built("jar/1"));
    await waitFor(() => expect(result.current?.about).not.toBeNull());
    act(() => result.current!.pull(1));
    rerender({ shown: built("jar/2") });
    expect(result.current).toMatchObject({ apart: 1, fresh: false }); // it goes on moving like the one before, until the new one is known
    expect(result.current!.about).not.toBeNull();
    await waitFor(() => expect(result.current!.fresh).toBe(true));
    rerender({ shown: built("cup/1") });
    expect(result.current).toMatchObject({ apart: 0, about: null });
    await waitFor(() => expect(result.current!.fresh).toBe(true));
  });
});

describe("the list of parts", () => {
  const Card = ({ shown }: { shown: BuiltRevision }) => {
    const parts = useParts(shown, false);
    return parts ? <PartsCard parts={parts} left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} /> : <p>One part</p>;
  };

  it("names each with its size, lights it, hides it and opens it, also with the keyboard", async () => {
    answers(about);
    render(<Card shown={built("list/1")} />);
    const card = within(screen.getByRole("region", { name: "Parts" }));
    const row = card.getByRole("button", { name: /^Lid/ });
    expect(row).toHaveTextContent("40 × 40 × 7 mm");
    await userEvent.tab({ shift: false }); // folding, the line of the design, its fold, all of them, Box's eye, then Box
    for (let more = 0; more < 5; more++) await userEvent.tab();
    await userEvent.keyboard("{Enter}");
    expect(card.getByRole("button", { name: /^Box/ })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(card.getByRole("button", { name: "Show Box" }));
    expect(card.getByRole("button", { name: "Show Box" })).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(await card.findByRole("button", { name: "Open Lid" }));
    expect(card.getByRole("button", { name: "Close Lid" })).toBeVisible();
    expect(card.queryByRole("button", { name: "Open Box" })).toBeNull();
    expect(card.getByRole("slider", { name: "Pull the parts apart" })).toHaveAttribute("aria-valuetext", "Together");
    expect(card.getByText(/0.3 mm of air/)).toBeVisible();
    await userEvent.click(card.getByRole("button", { name: "Fold the parts away" }));
    expect(screen.queryByRole("region", { name: "Parts" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "2 parts" }));
    expect(screen.getByRole("region", { name: "Parts" })).toBeVisible();
  });

  it("shows the colour of each, and where one changes it", async () => {
    answers(about);
    const Coloured = () => <PartsCard parts={useParts(built("list/5"), false)!} left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "", parts: { Lid: { hexes: ["#c0392b"], finish: "" } } }} colouring={(part) => <p>Colours for {part}</p>} />;
    render(<Coloured />);
    const [box, lid] = ["Box", "Lid"].map((name) => screen.getByRole("button", { name: `Colour of ${name}` }));
    expect([box, lid].map((dot) => dot!.querySelector("i")!.style.background)).toEqual([expect.stringContaining("rgb(127, 184, 173)"), expect.stringContaining("rgb(192, 57, 43)")]);
    await userEvent.click(lid!);
    expect(screen.getByText("Colours for Lid")).toBeVisible();
    await userEvent.click(box!);
    expect(screen.queryByText("Colours for Lid")).toBeNull();
    await userEvent.click(box!);
    expect(screen.queryByText("Colours for Box")).toBeNull();
  });

  it("marks what one buys, which has no filament and is not printed", async () => {
    answers(about);
    const light: PartOfDesign = { ...part("Light", 1), bought: "Battery LED puck light, 71 mm" };
    const white = { maker: "Bambu Lab", line: "PLA Basic", name: "Jade White", hexes: ["#ffffff"] } as Filament;
    const Bought = () => <PartsCard parts={useParts(built("list/8", [box, lid, light], 4), false)!} left={12} below={false} colour={{ hexes: ["#ffffff"], finish: "" }} filament={() => white} colouring={(one) => <p>Colours for {one}</p>} />;
    render(<Bought />);
    expect(screen.getByRole("button", { name: /^Light/ })).toHaveTextContent("Buy: Battery LED puck light, 71 mm");
    expect(screen.queryByRole("button", { name: "Colour of Light" })).toBeNull();
    expect(screen.getByRole("button", { name: "Colour of Lid" })).toBeVisible();
    expect(within(screen.getByRole("group", { name: "Filaments" })).getByText("2 parts")).toBeVisible();
    expect(filamentsOf([box, lid, light], () => white, { hexes: ["#ffffff"], finish: "" })).toEqual([expect.objectContaining({ parts: 2 })]);
  });

  it("is a tree: the design at the top with its parts, each shown alone or all hidden, and folded in", async () => {
    answers(about);
    const Tree = () => {
      const parts = useParts(built("list/6"), false);
      return parts ? <><PartsCard parts={parts} left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} title="Tin" /><button type="button" onClick={() => parts.light(1)}>Press the lid in the view</button></> : null;
    };
    render(<Tree />);
    const card = within(screen.getByRole("region", { name: "Parts" }));
    expect(card.getByText("Tin")).toBeVisible();
    expect(card.getByText("2 parts")).toBeVisible();
    await userEvent.click(card.getByRole("button", { name: "Show only Lid" }));
    expect(card.getByRole("button", { name: "Show Box" })).toHaveAttribute("aria-pressed", "false");
    expect(card.getByRole("button", { name: "Show only Lid" })).toHaveAttribute("aria-pressed", "true");
    expect(card.getByRole("button", { name: "Show only Lid" }).parentElement).toHaveAttribute("data-on"); // what is on stays on the line, the rest waits for the pointer
    expect(card.getByRole("button", { name: "Show only Box" }).parentElement).not.toHaveAttribute("data-on");
    expect(card.getByText("1 of 2 parts shown")).toBeVisible();
    await userEvent.click(card.getByRole("button", { name: "Show only Lid" }));
    expect(card.getByRole("button", { name: "Show Box" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(card.getByRole("button", { name: "Show all parts" }));
    expect(card.getByRole("button", { name: "Show Lid" })).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(card.getByRole("button", { name: "Show all" }));
    expect(card.getByRole("button", { name: "Show all parts" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(card.getByRole("button", { name: "Fold the parts in" }));
    expect(card.queryByRole("button", { name: /^Lid/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Press the lid in the view" }));
    expect(card.getByRole("button", { name: /^Lid/ })).toHaveAttribute("aria-pressed", "true"); // its line is seen again
  });

  it("puts the parts of a group under one line, which hides all of them and folds them in", async () => {
    answers(about);
    const base = part("Base", 1), pens = { ...part("Pens", 1), group: "Left side" }, cards = { ...part("Cards", 1), group: "Right side" }, stand = { ...part("Stand", 1), group: "Left side" };
    const Tree = () => {
      const parts = useParts(built("groups/1", [base, pens, cards, stand], 4), false);
      return parts ? <PartsCard parts={parts} left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} /> : null;
    };
    render(<Tree />);
    const card = within(screen.getByRole("region", { name: "Parts" }));
    const names = card.getAllByRole("treeitem").map((line) => line.querySelector(".its-name b")?.textContent);
    expect(names).toEqual(["The design", "Base", "Left side", "Pens", "Stand", "Right side", "Cards"]); // a group stands where its first part does
    expect(card.getByText("2 parts")).toBeVisible();
    await userEvent.click(card.getByRole("button", { name: "Show Left side" }));
    expect(card.getByRole("button", { name: "Show Pens" })).toHaveAttribute("aria-pressed", "false");
    expect(card.getByRole("button", { name: "Show Stand" })).toHaveAttribute("aria-pressed", "false");
    expect(card.getByRole("button", { name: "Show Cards" })).toHaveAttribute("aria-pressed", "true");
    expect(card.getByText("0 of 2 shown")).toBeVisible();
    await userEvent.click(card.getByRole("button", { name: "Show Left side" }));
    expect(card.getByRole("button", { name: "Show Pens" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(card.getByRole("button", { name: "Fold Left side in" }));
    expect(card.queryByRole("button", { name: "Show Pens" })).toBeNull();
    expect(card.getByRole("button", { name: "Show Cards" })).toBeVisible();
    await userEvent.click(card.getByRole("button", { name: "Show the parts of Left side" }));
    expect(card.getByRole("button", { name: "Show Pens" })).toBeVisible();
  });

  it("calls a part in a group by its shorter label, and still knows it by its name", async () => {
    answers(about);
    const base = part("Base", 1), stand = { ...part("Left: MagSafe stand", 1), group: "Left side", label: "MagSafe stand" };
    const Tree = () => {
      const parts = useParts(built("labels/1", [base, stand], 2), false);
      return parts ? <PartsCard parts={parts} left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} /> : null;
    };
    render(<Tree />);
    const card = within(screen.getByRole("region", { name: "Parts" }));
    expect(card.getAllByRole("treeitem").map((line) => line.querySelector(".its-name b")?.textContent)).toEqual(["The design", "Base", "Left side", "MagSafe stand"]);
    expect(card.getByRole("treeitem", { name: "Left: MagSafe stand" })).toBeVisible();
    expect(card.getByRole("button", { name: "Show Left: MagSafe stand" })).toBeVisible();
  });

  it("is a tree to walk with the arrows: each line joined to its folder, folders that fold, and parts that light up", async () => {
    answers(about);
    const base = part("Base", 1), pens = { ...part("Pens", 1), group: "Left side" }, light = { ...part("Light", 1), group: "Left side", bought: "A puck light" }, cards = { ...part("Cards", 1), group: "Right side" };
    const Tree = () => {
      const parts = useParts(built("walk/1", [base, pens, light, cards], 4), false);
      return parts ? <PartsCard parts={parts} title="Lamp" left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} /> : null;
    };
    render(<Tree />);
    const tree = screen.getByRole("tree", { name: "Parts of Lamp" });
    const lines = () => within(tree).getAllByRole("treeitem");
    const focused = () => document.activeElement?.getAttribute("aria-label");
    expect(lines().map((one) => [one.getAttribute("aria-label"), one.getAttribute("aria-level"), one.getAttribute("aria-expanded")])).toEqual([
      ["Lamp", "1", "true"], ["Base", "2", null], ["Left side", "2", "true"], ["Pens", "3", null], ["Light", "3", null], ["Right side", "2", "true"], ["Cards", "3", null],
    ]);
    const guides = (name: string) => [...within(tree).getByRole("treeitem", { name }).querySelectorAll(".guides i")].map((one) => one.getAttribute("data-guide"));
    expect([guides("Base"), guides("Pens"), guides("Light"), guides("Right side"), guides("Cards")]).toEqual([["tee"], ["pipe", "tee"], ["pipe", "end"], ["end"], ["none", "end"]]);
    const sign = (name: string) => within(tree).getByRole("treeitem", { name }).querySelector(".part-sign, .fold")!.querySelectorAll("path");
    expect([sign("Lamp"), sign("Left side"), sign("Pens"), sign("Light")].map((paths) => paths[paths.length - 1]!.getAttribute("d")?.slice(0, 6))).toEqual(["M4 8V6", "M4 8V6", "M12 3.", "M3.5 5"]); // folders, a part, and a cart for what is bought
    expect(lines().filter((one) => one.tabIndex === 0)).toHaveLength(1);

    lines()[0]!.focus();
    await userEvent.keyboard("{ArrowDown}{ArrowDown}");
    expect(focused()).toBe("Left side");
    await userEvent.keyboard("{ArrowLeft}"); // folds it
    expect(within(tree).queryByRole("treeitem", { name: "Pens" })).toBeNull();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}"); // opens it, then goes in
    expect(focused()).toBe("Pens");
    await userEvent.keyboard("{Enter}");
    expect(within(tree).getByRole("button", { name: /^Pens/ })).toHaveAttribute("aria-pressed", "true");
    await userEvent.keyboard("{Enter}"); // what is lit up keeps the tree open, so all alike again
    expect(within(tree).getByRole("button", { name: /^Pens/ })).toHaveAttribute("aria-pressed", "false");
    await userEvent.keyboard("{ArrowLeft}"); // up to its folder
    expect(focused()).toBe("Left side");
    await userEvent.keyboard("{End}");
    expect(focused()).toBe("Cards");
    await userEvent.keyboard("{Home}{Enter}"); // the design folds all of it in
    expect(lines()).toHaveLength(1);
    await userEvent.tab();
    expect(focused()).not.toBe("Lamp");
    await userEvent.tab({ shift: true });
    expect(focused()).toBe("Lamp"); // one stop for the tree, where one was
  });

  it("says each part's filament by its name, the filaments it needs, and colours all of it from the top", async () => {
    answers(about);
    const white = { id: "numakers/pla-plus/white", maker: "Numakers", line: "PLA+", name: "White", hexes: ["#f4f4f0"], finish: "", material: "PLA" } satisfies Filament;
    const red = { id: "", maker: "", line: "", name: "Red", hexes: ["#c0392b"], finish: "", material: "" } satisfies Filament;
    const Named = () => <PartsCard parts={useParts(built("list/7"), false)!} left={12} below={false} colour={{ hexes: ["#f4f4f0"], finish: "", parts: { Lid: { hexes: ["#c0392b"], finish: "" } } }} filament={(part) => (part === "Lid" ? red : white)} colouring={(part) => <p>Colours for {part ?? "all of it"}</p>} />;
    render(<Named />);
    expect(screen.getByRole("button", { name: /^Box/ })).toHaveTextContent("Numakers · PLA+ · White");
    const needed = within(screen.getByRole("group", { name: "Filaments" }));
    expect(needed.getByText("2 filaments")).toBeVisible();
    expect(needed.getByText("Numakers · PLA+ · White")).toBeVisible();
    expect(needed.getAllByText("1 part")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Colour of all parts" }));
    expect(screen.getByText("Colours for all of it")).toBeVisible();
  });

  it("shows a lock beside a part that its program keeps in one filament, and says why where its colours would be", async () => {
    answers(about);
    const white = { id: "numakers/pla-plus/pure-white", maker: "Numakers", line: "PLA+", name: "Pure White", hexes: ["#f1ece1"], finish: "", material: "PLA+", locked: "Light comes through white only." } satisfies Filament;
    const grey = { id: "numakers/pla-plus/simply-silver", maker: "Numakers", line: "PLA+", name: "Simply Silver", hexes: ["#8b97a3"], finish: "", material: "PLA+" } satisfies Filament;
    const Locked = () => <PartsCard parts={useParts(built("list/9"), false)!} left={12} below={false} colour={{ hexes: ["#8b97a3"], finish: "" }} filament={(part) => (part === "Lid" ? white : grey)} colouring={(part) => <p>Colours for {part ?? "all of it"}</p>} />;
    const { container } = render(<Locked />);
    expect(container.querySelectorAll("[data-locked]")).toHaveLength(1);
    expect(screen.getByRole("button", { name: /^Lid/ })).toHaveTextContent("Numakers · PLA+ · Pure White");
    expect(screen.getByRole("button", { name: "Colour of Lid" })).toHaveAttribute("data-more", "Light comes through white only.");
    expect(screen.getByRole("button", { name: "Colour of Box" })).toHaveAttribute("data-more", "Choose the filament for this part alone");
  });

  it("isn't there when there is only one", () => {
    answers(about);
    render(<Card shown={built("list/2", [])} />);
    expect(screen.getByText("One part")).toBeVisible();
  });

  it("says one by one only what doesn't go together, and has no slider when nothing comes apart", async () => {
    const row = (at: number, status: "good" | "look") => ({ id: `fit-${at}`, label: `Pair ${at}`, status, says: status === "look" ? "Too tight." : "Fine." });
    answers({ ...about, parts: [still, still], together: [row(1, "good"), ...[2, 3, 4, 5].map((at) => row(at, "look"))] });
    render(<Card shown={built("list/3")} />);
    expect(await screen.findByText("Pair 2.")).toBeVisible();
    expect(screen.queryByText("Pair 1.")).toBeNull();
    expect(screen.getByText(/And 1 more/)).toBeVisible();
    expect(screen.queryByRole("slider")).toBeNull();
  });

  it("is there also when nobody knows how they move", async () => {
    const asked = answers(null, false);
    render(<Card shown={built("list/4")} />);
    await waitFor(() => expect(asked).toHaveBeenCalledOnce());
    expect(screen.getByRole("button", { name: /^Lid/ })).toBeVisible();
    expect(screen.queryByRole("slider")).toBeNull();
  });
});

it("saves all parts on the bed, each as a file, or only one, and says when one bed is not enough", async () => {
  answers({ ...about, bed: { fits: false, says: "They don't all fit on one bed." } });
  const files = { parts: [box, lid], file: (ending: string, says: ReactNode) => <a key={ending} href={`/api/designs/tower/3${ending}`}>{says}</a> };
  const { rerender } = render(<SaveParts revision="tower/3" {...files} />);
  const goes = (name: RegExp) => screen.getByRole("link", { name }).getAttribute("href");
  expect([goes(/^3MF/), goes(/^STL/), goes(/^Lid/)]).toEqual(["/api/designs/tower/3.3mf", "/api/designs/tower/3/parts.zip", "/api/designs/tower/3/parts/2.stl"]);
  expect(await screen.findByRole("status")).toHaveTextContent("don't all fit on one bed");
  rerender(<SaveParts revision={null} {...files} />); // its sizes are others by now, and nobody has laid those on the bed
  expect(screen.queryByRole("status")).toBeNull();
  rerender(<SaveParts revision={null} {...files} parts={[box, { ...part("Light", 1), bought: "A light" }, lid]} />);
  expect(screen.queryByRole("link", { name: "Light" })).toBeNull(); // what is bought is not printed
  expect(goes(/^Lid/)).toBe("/api/designs/tower/3/parts/2.stl");
});

describe("an arm with joints", () => {
  const axis = (x: number, z: number) => [[x, 0, z], [x, 1, z]];
  /** A foot, an arm that stands on it, and a head at the end of it, 10 mm to the right. */
  const foot = part("Foot", 1);
  const arm: PartOfDesign = { ...part("Arm", 1), on: "Foot", bends: { label: "Lower arm", round: axis(0, 0), from: -30, to: 90, at: 20 } };
  const head: PartOfDesign = { ...part("Head", 1), on: "Arm", bends: { label: "Head", round: axis(0, 100), from: -45, to: 45, at: 0 } };
  const lamp = [foot, arm, head];
  const places = (apart: number, bent: number[]) => posesOf(lamp, [still, still, { ...still, move: [50, 0, 0] }], apart, [0, 0, 0], bent).map((pose) => new Vector3(10, 0, 100).applyMatrix4(pose).toArray().map((one) => Math.round(one) + 0));

  it("bends at each of them, and what sits on a part goes along with it", () => {
    expect(places(0, [0, 0, 0])).toEqual([[10, 0, 100], [10, 0, 100], [10, 0, 100]]);
    expect(places(0, [0, 90, 0])).toEqual([[10, 0, 100], [100, 0, -10], [100, 0, -10]]);
    expect(places(0, [0, 90, -90])[2]).toEqual([110, 0, 0]); // the head has turned back, at the end of an arm that lies
  });

  it("stands straight before its parts come off", () => {
    expect(places(0.2, [0, 90, 0])[2]).toEqual([10, 0, 100]);
    expect(places(1, [0, 90, 0])[2]).toEqual([60, 0, 100]);
    expect(places(0.5, [0, 0, 0])[2]).toEqual([35, 0, 100]); // nothing to straighten
    const both = posesOf(lamp, [still, { ...still, move: [0, 0, 30] }, { ...still, move: [50, 0, 0] }], 1, [0, 0, 0], [0, 0, 0]);
    expect(new Vector3().applyMatrix4(both[2]!).toArray()).toEqual([50, 0, 30]); // the head goes along with the arm that carries it
  });

  it("is lifted when a part would go down through the table", () => {
    const [low, high] = [new Box3(new Vector3(0, 0, 0), new Vector3(9, 9, 2)), new Box3(new Vector3(0, 0, 2), new Vector3(9, 9, 9))];
    const poses = [poseOf({ ...still, move: [0, 0, -20] }, 1, 0), poseOf(still, 1, 0)];
    expect(lifted([low, high], poses, 0).map((pose) => new Vector3().applyMatrix4(pose).z)).toEqual([0, 20]);
    expect(lifted([low, high], [poses[1]!, poses[1]!], 0)[0]).toBe(poses[1]);
  });

  it("goes along with a slider: its joints lie between those of two drawings", () => {
    const longer = lamp.map((one) => (one.name === "Head" ? { ...one, bends: { ...one.bends!, round: axis(0, 140) } } : one));
    expect(partsBetween(lamp, longer, 0.5)[2]!.bends!.round).toEqual(axis(0, 120));
    expect(partsBetween(lamp, longer, 0.5)[0]).toBe(foot);
  });

  /** With the version that it is of, which what somebody bends belongs to. */
  const made = (number: number, parts: PartOfDesign[]): BuiltRevision => {
    const shown = built(`lamp/${number}`, parts);
    return { ...shown, of: { design: "lamp", number, why: "", made_at: "", size_mm: [1, 1, 1], notes: [], sizes: {}, schema: {}, code: "", ours: true, mesh: shown.mesh } };
  };

  it("has a slider for each joint, one step for each pull, and stops at their ends", async () => {
    answers({ ...about, parts: [still, still, still] });
    let changes!: Changes;
    const Card = ({ shown }: { shown: BuiltRevision }) => {
      changes = useChanges(shown.of!);
      return <PartsCard parts={useParts(shown, false)!} left={0} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} />;
    };
    const { rerender } = render(<Card shown={made(1, lamp)} />);
    const slider = screen.getByRole("slider", { name: "Lower arm" });
    expect([slider.getAttribute("min"), slider.getAttribute("max"), slider]).toEqual(["-30", "90", expect.objectContaining({ value: "20" })]);
    expect(changes).toMatchObject({ unsaved: false, undo: undefined });
    fireEvent.pointerDown(slider);
    for (const to of ["50", "80"]) fireEvent.change(slider, { target: { value: to } });
    fireEvent.pointerUp(document.body); // the hand is beside it by now
    expect(slider).toHaveAttribute("aria-valuetext", "80 degrees");
    expect(toSave(made(1, lamp).of!)).toEqual({ sizes: {}, bent: { Arm: 80 } });
    act(() => changes.undo!());
    expect(slider).toHaveValue("20");
    expect(changes).toMatchObject({ unsaved: false, undo: undefined });
    act(() => changes.redo!());
    expect(slider).toHaveValue("80");
    act(() => changes.reset());
    expect(slider).toHaveValue("20");
    rerender(<Card shown={made(2, [foot, { ...arm, bends: { ...arm.bends!, at: 60, to: 60 } }, head])} />); // as it was saved
    expect(screen.getByRole("slider", { name: "Lower arm" })).toHaveValue("60");
    act(() => forget());
  });

  it("stands as it is drawn when somebody measures it", async () => {
    answers({ ...about, parts: [still, still, still] });
    const { result } = renderHook(() => useParts(built("lamp/9", lamp), false));
    await waitFor(() => expect(result.current?.fresh).toBe(true));
    expect(result.current).toMatchObject({ moved: true, bent: [0, 20, 0] });
    act(() => result.current!.measure(true));
    expect(result.current).toMatchObject({ moved: false, bent: [0, 0, 0] });
    act(() => result.current!.measure(false));
    expect(result.current).toMatchObject({ bent: [0, 20, 0] }); // it was only looked at
  });
});
