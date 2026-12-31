import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { Box3, Vector3 } from "three";
import type { BuiltRevision, Mesh } from "../api/types";
import { featuresOf } from "../viewer/features";
import { blender, partGeometry, stretched } from "../viewer/geometry";
import { meant } from "../viewer/pick";
import type { About } from "./about";
import { asItStands, eachOf, nearest } from "./each";
import { PartsCard } from "./PartsCard";
import { grown, beginnings, lifted, partsBetween, poseOf, posesOf, shade, spreadOf, type Moves, type PartOfDesign } from "./pose";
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

  it("uses the current slide distance for a drawer and the parts it carries", () => {
    const drawer = { ...box, opens: { to: "front", by: 200 } };
    const handle = { ...lid, on: box.name };
    const moves = [{ ...still, move: [0, 600, 0], opens: { move: [0, -600, 0] } }, still];
    const poses = posesOf([drawer, handle], moves, 0, [0.5, 0], []);
    expect(poses.map((pose) => pose.elements[13])).toEqual([-100, -100]);
    expect(posesOf([drawer], moves, 1, [0], [])[0]!.elements[13]).toBe(600);
    const farther = { ...drawer, opens: { to: "front", by: 400 } };
    expect(partsBetween([drawer], [farther], 0.25)[0]!.opens).toEqual({ to: "front", by: 250 });
  });

  it("opens in one direction, or round an edge that stays where it is", () => {
    expect(at(about.parts[1]!, 0, 0.5)).toEqual([0, 0, 15]);
    const hinge: Moves = { ...still, opens: { turn: -90, point: [0, 30, 40], along: [1, 0, 0] } };
    expect(at(hinge, 0, 1, new Vector3(5, 30, 40))).toEqual([5, 30, 40]);
    expect(at(hinge, 0, 1, new Vector3(5, -30, 40))).toEqual([5, 30, 100]); // the front of the lid stands above the hinge
  });

  it("scales slides in both directions and returns to the original travel without shortening the exploded view", () => {
    const slide: Moves = { ...still, move: [0, 600, 0], opens: { move: [0, -600, 0] } };
    const up: Moves = { ...still, opens: { move: [0, 0, 600] } };
    const [drawer, lid] = grown([slide, up], 2) as [Moves, Moves];
    expect(at(drawer, 0, 1)).toEqual([0, -1200, 0]);
    expect(at(lid, 0, 1)).toEqual([0, 0, 1200]);
    expect(grown([drawer, lid], 0.5)).toEqual([slide, up]);
    expect(at(grown([slide], 20)[0]!, 0, 1)).toEqual([0, -12000, 0]);
    expect(at(drawer, 1, 0)).toEqual([0, 1200, 0]);
  });

  it("goes further, and turns as far as before, when all of it is larger", () => {
    const hinge: Moves = { ...still, move: [0, 0, 20], opens: { turn: -90, point: [0, 30, 40], along: [1, 0, 0] } };
    const [lid, turning] = grown([about.parts[1]!, hinge], 1.5) as [Moves, Moves];
    expect([at(lid, 1, 0), at(lid, 0, 1), at(turning, 1, 0)]).toEqual([[0, 0, 30], [0, 0, 45], [0, 0, 30]]);
    expect(at(turning, 0, 1, new Vector3(5, -45, 60))).toEqual([5, 45, 150]); // as at 100 %, only 1.5 times as far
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
    expect(stands.edges.getAttribute("position").count).toBe(48);
    expect(stands.edges.getAttribute("position").getX(24)).toBe(20);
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
    expect(right.edges.index).toBe(whole.edges.index);
    expect(right.surface.getAttribute("position")).toBe(whole.surface.getAttribute("position"));
    expect([left.surface.drawRange, right.surface.drawRange]).toEqual([{ start: 0, count: 36 }, { start: 36, count: 36 }]);
    expect([left.edges.drawRange, right.edges.drawRange]).toEqual([{ start: 0, count: 24 }, { start: 24, count: 24 }]); // a block has 12 edges
    expect(right.own.min.toArray()).toEqual([20, 0, 0]);
    const gone = vi.fn();
    right.surface.addEventListener("dispose", gone);
    whole.surface.dispose();
    expect(gone).toHaveBeenCalledOnce();
  });

  it("reuses local bounds through stretches and refreshes them with positions or spans", () => {
    const whole = partGeometry(blocks(5));
    const original = eachOf(whole);
    const scaled = stretched(whole, [2, 1, 1]);
    const larger = eachOf(scaled);
    expect(larger[1]!.own).toBe(original[1]!.own);
    expect(larger[1]!.box.max.x).toBe(60);
    expect(original[1]!.box.max.x).toBe(30);
    const points = whole.surface.getAttribute("position");
    points.setX(0, -4);
    points.needsUpdate = true;
    expect(eachOf(scaled)[0]!.own.min.x).toBe(-4);
    expect(original[0]!.own.min.x).toBe(0);
    const alternate = { ...whole, parts: [part("Left", 13), part("Right", 11)] };
    expect(eachOf(alternate)[0]!.own.max.x).toBe(30);
    expect(eachOf(whole)[0]!.own.max.x).toBe(10);
    expect(eachOf(whole)[1]!.surface.drawRange.start).toBe(36);
  });

  it("refreshes the windows when a replacement buffer has the same version or the part count changes", () => {
    const whole = partGeometry(blocks(5));
    const saved = eachOf(whole);
    const replacement = whole.surface.getAttribute("position").clone();
    replacement.setX(0, -10);
    whole.surface.setAttribute("position", replacement);
    whole.edges.setAttribute("position", replacement);
    const updated = eachOf(whole);
    expect(updated[0]!.own.min.x).toBe(-10);
    expect(saved[0]!.own.min.x).toBe(0);
    expect(updated[0]!.surface.getAttribute("position")).toBe(replacement);
    const more = eachOf({ ...whole, parts: [part("First", 6), part("Second", 6), part("Right", 12)] });
    expect(more[2]!.own.min.x).toBe(20);
    expect(updated[1]!.surface.drawRange.start).toBe(36);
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

  it("uses the finished mesh after a count change without applying moves for the saved parts", async () => {
    const requests = answers(about);
    const grid = (count: number) => built("grid/1", Array.from({ length: count }, (_, i) => part(`Block ${i + 1}`, 1)), count);
    const saved = grid(101);
    const { result, rerender } = renderHook(({ shown }) => useParts(saved, false, shown), { initialProps: { shown: saved } });
    await waitFor(() => expect(result.current?.fresh).toBe(true));
    act(() => result.current!.hide(100));
    rerender({ shown: grid(99) });
    expect(result.current?.list).toHaveLength(99);
    expect(result.current).toMatchObject({ hidden: new Set(), fresh: false, about: null });
    rerender({ shown: grid(100) });
    expect(result.current?.list.at(-1)?.name).toBe("Block 100");
    act(() => result.current!.hide(99));
    expect(result.current?.hidden).toEqual(new Set([99]));
    rerender({ shown: grid(1) });
    expect(result.current).toBeNull();
    rerender({ shown: saved });
    expect(result.current?.list).toHaveLength(101);
    await waitFor(() => expect(result.current?.fresh).toBe(true));
    expect(requests).toHaveBeenCalledTimes(1);
  });

  it("retains the pose for the same names and discards it if the order changes", async () => {
    answers(about);
    const saved = built("ordered/1");
    const { result, rerender } = renderHook(({ shown }) => useParts(saved, false, shown), { initialProps: { shown: saved } });
    await waitFor(() => expect(result.current?.fresh).toBe(true));
    act(() => result.current!.hide(1));
    rerender({ shown: built("ordered/1", [box, lid]) });
    expect(result.current?.hidden).toEqual(new Set([1]));
    rerender({ shown: built("ordered/1", [lid, box]) });
    expect(result.current).toMatchObject({ list: [lid, box], hidden: new Set(), about: null });
  });

  it("keeps a temporary list separate from the original lid position and hidden parts", async () => {
    answers(about);
    const saved = built("preview/1");
    const { result, rerender } = renderHook(({ shown, holding }) => useParts(saved, false, shown, holding),
      { initialProps: { shown: saved, holding: false } });
    await waitFor(() => expect(result.current?.fresh).toBe(true));
    act(() => result.current!.hide(0));
    act(() => result.current!.lift(1));
    const pose = { hidden: new Set([0]), open: new Set([1]) };
    rerender({ shown: built("preview/1", [box, lid]), holding: true });
    expect(result.current).toMatchObject(pose);
    rerender({ shown: built("preview/1", [box, lid, part("Clip", 1)], 4), holding: true });
    expect(result.current).toMatchObject({ changedList: true, hidden: new Set(), open: new Set(), about: null });
    rerender({ shown: built("preview/1", [box], 2), holding: true });
    expect(result.current).toBeNull();
    rerender({ shown: saved, holding: false });
    expect(result.current).toMatchObject(pose);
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

  it("measures a resized mesh while retaining the saved lid pose, including stretched previews and undo", async () => {
    answers(about);
    const saved = built("measures/1");
    const resized = built("measures/1", [box, { ...lid, size_mm: [42, 40, 7] }]);
    const Moving = ({ shown }: { shown: { mesh: Mesh; stretch?: number[] } }) => {
      const parts = useParts(saved, false, shown)!;
      return <PartsCard parts={parts} left={12} below={false} colour={{ hexes: ["#7fb8ad"], finish: "" }} />;
    };
    const { rerender } = render(<Moving shown={saved} />);
    await userEvent.click(await screen.findByRole("button", { name: "Open Lid" }));
    const row = () => screen.getByRole("button", { name: /^Lid/ });
    rerender(<Moving shown={{ mesh: resized.mesh, stretch: [1.5, 1, 1] }} />);
    expect(row()).toHaveTextContent("63 × 40 × 7 mm");
    rerender(<Moving shown={resized} />);
    expect(row()).toHaveTextContent("42 × 40 × 7 mm");
    expect(row().getAttribute("data-hint")).toContain("42 × 40 × 7 mm");
    expect(screen.getByRole("button", { name: "Close Lid" })).toBeVisible();
    rerender(<Moving shown={saved} />);
    expect(row()).toHaveTextContent("40 × 40 × 7 mm");
  });

  it("names each with its size, lights it, hides it and opens it, also with the keyboard", async () => {
    answers(about);
    render(<Card shown={built("list/1")} />);
    const card = within(screen.getByRole("region", { name: "Parts" }));
    const row = card.getByRole("button", { name: /^Lid/ });
    expect(row).toHaveTextContent("40 × 40 × 7 mm");
    await userEvent.tab(); // folding
    await userEvent.tab();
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
