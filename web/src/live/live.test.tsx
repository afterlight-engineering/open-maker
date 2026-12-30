import { act, fireEvent, render, screen } from "@testing-library/react";
import type { Mesh, Size, Version } from "../api/types";
import { Adjust } from "../components/Adjust";
import { blender, partGeometry, stretched } from "../viewer/geometry";
import { setHosted } from "../lib/hosted";
import { axesOf, follow, slopesFrom, type Drawn } from "./follow";
import { bring, forget, onTrouble, toSave, useChanges, useMoving, useSeen, type Changes } from "./live";

/** A block, with the same corners in the same order whatever its size. */
const block = (x: number, y: number, z: number): Mesh => ({
  vertices: [0, 0, 0, x, 0, 0, x, y, 0, 0, y, 0, 0, 0, z, x, 0, z, x, y, z, 0, y, z],
  indices: [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7],
});
const size = (label: string, value: number, more: Partial<Size> = {}): Size => ({ value, min: 1, max: 200, step: 1, label, ...more });
const drawn = (sizes: Record<string, number>, x: number, y: number, z: number, more: Partial<Drawn> = {}): Drawn => ({ sizes, mesh: block(x, y, z), size_mm: [x, y, z], ...more });

describe("the outer sizes that a slider moves", () => {
  const schema = { wide: size("Width", 78), high: size("Height", 95), wall: size("Wall", 2.4), foot: size("Dicke des Fußes", 4) };
  const cup = drawn({ wide: 78, high: 95, wall: 2.4, foot: 4 }, 78, 78, 95);

  it("are found by its number and its label", () => {
    expect(axesOf("wide", schema, cup)).toEqual([0, 1]); // round, so both
    expect(axesOf("high", schema, cup)).toEqual([2]);
    expect(axesOf("wall", schema, cup)).toEqual([]);
  });

  it("are not mixed up when two sizes are equal", () => {
    const tray = { ...schema, deep: size("Depth", 78) };
    const square = { ...cup, sizes: { ...cup.sizes, deep: 78 } };
    expect([axesOf("wide", tray, square), axesOf("deep", tray, square)]).toEqual([[0], [1]]);
  });

  it("grow by as much when a lid comes on top", () => {
    const high = drawn({ ...cup.sizes }, 78, 78, 101);
    expect(axesOf("high", schema, high)).toEqual([2]);
    expect(follow([high], schema, { ...cup.sizes, high: 115 })).toMatchObject({ mesh: high.mesh, size_mm: [78, 78, 121] });
  });
});

describe("what stands for a size until it is drawn", () => {
  const schema = { wide: size("Width", 40), hole: size("Hole", 5) };
  const first = drawn({ wide: 40, hole: 5 }, 40, 20, 10);

  it("does not treat degrees or percentages as lengths when a number matches the width", () => {
    for (const kind of ["angle", "percent", "ratio"] as const) {
      const one = { ...schema, wide: size("Width", 40, { kind }) };
      expect(follow([first], one, { wide: 50, hole: 5 }).size_mm).toEqual([40, 20, 10]);
    }
  });

  it("keeps the nearest real pattern while waiting for a new count", () => {
    const one = { ...schema, wide: size("Teeth", 40, { kind: "count" }) };
    const other = drawn({ wide: 44, hole: 5 }, 48, 20, 10);
    const wanted = { wide: 41, hole: 5 };
    const slopes = slopesFrom(other, [first]);
    for (const drawings of [[first], [first, other]]) {
      expect(follow(drawings, one, wanted, slopes)).toMatchObject({ mesh: first.mesh, size_mm: [40, 20, 10] });
    }
  });

  it("is the nearest shape, stretched", () => {
    const far = drawn({ wide: 60, hole: 5 }, 60, 20, 10);
    expect(follow([first, { ...far, mesh: { ...far.mesh, indices: [0, 1, 2] } }], schema, { wide: 63, hole: 5 })).toMatchObject({ stretch: [1.05, 1, 1], size_mm: [63, 20, 10] });
  });

  it("is between two shapes, or a little beyond, when they have the same corners", () => {
    const other = drawn({ wide: 44, hole: 5 }, 44, 20, 11);
    const stand = follow([other, first], schema, { wide: 50, hole: 5 });
    if (!("from" in stand)) throw new Error("not between");
    expect(stand.size_mm).toEqual([50, 20, 12.5]);
    expect(blender().at(stand.from, stand.to, stand.share).box.max.toArray()).toEqual([50, 20, 12.5]);
  });

  it("grows as two drawings have shown, whatever its name", () => {
    const more = drawn({ wide: 40, hole: 7 }, 44, 20, 10);
    const slopes = slopesFrom(more, [drawn({ wide: 30, hole: 9 }, 30, 20, 10), first]);
    expect(slopes).toEqual({ hole: [2, 0, 0] });
    expect(follow([first], schema, { wide: 40, hole: 10 }, slopes).size_mm).toEqual([50, 20, 10]);
    expect(follow([first], schema, { wide: 40, hole: 10 }).size_mm).toEqual([40, 20, 10]); // nobody knows yet
  });

  it("is the real one as soon as there is one, and the fine one before a rough one", () => {
    const [rough, fine] = [drawn({ wide: 50, hole: 5 }, 50, 20, 12, { rough: true }), drawn({ wide: 50, hole: 5 }, 50, 20, 12)];
    expect(follow([rough, first], schema, { wide: 50, hole: 5 })).toMatchObject({ mesh: rough.mesh, stretch: [1, 1, 1] });
    expect(follow([rough, fine, first], schema, { wide: 50, hole: 5 })).toHaveProperty("mesh", fine.mesh);
  });
});

it("draws the twelve edges of a block, and stretches it without making it anew", () => {
  const part = partGeometry(block(10, 20, 30));
  expect(part.edges.index?.count).toBe(24);
  expect(part.edges.getAttribute("position")).toBe(part.surface.getAttribute("position"));
  expect(part.edges.index?.array.byteLength).toBe(48);
  const higher = stretched(part, [1, 1, 2]);
  expect(higher.surface).toBe(part.surface);
  expect(higher.box.max.z).toBe(60);
});

it("keeps both ends of a line beyond the first 65535 corners", () => {
  const mesh = block(10, 20, 30);
  mesh.indices = [...Array<number>(65535).fill(0), 1, 2, 3];
  const { edges } = partGeometry(mesh);
  expect(Array.from(edges.index!.array.slice(-6))).toEqual([65535, 65536, 65536, 65537, 65537, 65535]);
});

it("moves the same edge endpoints as the surface, in the same order, until the slider is released", () => {
  const blend = blender();
  const from = block(10, 20, 30);
  const to = block(30, 40, 50);
  const start = blend.at(from, to, 0);
  const middle = blend.at(from, to, 0.5);
  expect(middle.sides).toBe(partGeometry(from).sides);
  expect(middle.edges.index).toBe(start.edges.index);
  expect(middle.edges.getAttribute("position")).toBe(middle.surface.getAttribute("position"));
  const expected = block(20, 30, 40);
  const ends = Array.from(middle.sides).flatMap((side) => [side, side % 3 === 2 ? side - 2 : side + 1]).flatMap((corner) => {
    const at = expected.indices[corner]! * 3;
    return expected.vertices.slice(at, at + 3);
  });
  expect(Array.from(middle.edges.toNonIndexed().getAttribute("position").array)).toEqual(ends);
  blend.clear();
  expect(blend.at(from, to, 0).surface).not.toBe(start.surface);
});

describe("a slider", () => {
  const schema = { wide: size("Width", 40, { min: 20, max: 80 }), high: size("Height", 10, { max: 30 }) };
  const at = (number: number, wide: number, high = 10): Version => ({ design: "tray-1", number, why: "", made_at: "", size_mm: [wide, 20, high], notes: [], sizes: { wide, high }, schema, code: "", ours: true, mesh: block(wide, 20, high) });
  type Answer = (mesh: Mesh | null) => void;
  let asked: { sizes: Record<string, number>; fine: boolean; answer: Answer; refuse: (why: string) => void; vanish: () => void }[];
  /** What was written down, for which version. */
  let written: [number, Record<string, number>][];
  let changes: Changes;
  let seen: ReturnType<typeof useMoving>;
  let known: Record<string, number[]>;
  const Sees = ({ version }: { version: Version }) => {
    seen = useMoving(version);
    changes = useChanges(version);
    return null;
  };
  const nothing = { rests: null, saving: false, unsaved: null, colour: "", checks: null, checking: 0, onChecking: vi.fn(), onCheck: vi.fn(), onFix: vi.fn(), onProgram: vi.fn(), onFold: vi.fn() };
  const page = (version: Version) => <><Adjust {...nothing} version={version} /><Sees version={version} /></>;
  const slider = (name = "Width") => screen.getByRole("slider", { name: `${name}, slider` });
  const press = (to: number, name?: string) => fireEvent.change(slider(name), { target: { value: to } });
  const slide = (to: number, name?: string) => {
    fireEvent.pointerDown(slider(name));
    press(to, name);
  };
  const wide = () => seen?.size_mm[0];

  beforeEach(() => {
    vi.useFakeTimers();
    asked = [];
    written = [];
    known = {};
    vi.stubGlobal("fetch", vi.fn((path: string, { body, signal }: { body: string; signal: AbortSignal }) => new Promise((done, fail) => {
      if (path === "/api/moves") return done({ json: async () => ({ ok: true, data: { slopes: known } }) });
      const { sizes, fine, number } = JSON.parse(body) as { sizes: Record<string, number>; fine: boolean; number: number };
      if (path === "/api/unsaved") {
        written.push([number, sizes]);
        return done({ json: async () => ({ ok: true, data: {} }) });
      }
      signal.addEventListener("abort", () => fail(new Error("gone")));
      asked.push({ sizes, fine, refuse: (message) => done({ json: async () => ({ ok: false, error: { message } }) }), vanish: () => fail(new Error("offline")), answer: (mesh) => done({ json: async () => ({ ok: true, data: { mesh, ...(mesh ? { size_mm: [sizes.wide, 20, sizes.high] } : {}) } }) }) });
    })));
  });
  afterEach(() => {
    forget();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("moves the design at once, asks for one shape at a time, and always for the last size", async () => {
    render(page(at(1, 40)));
    slide(41);
    expect(wide()).toBe(41); // with the same event: stretched
    for (const to of [44, 47, 52]) slide(to);
    expect(wide()).toBe(52);
    expect(asked.map((one) => one.sizes.wide)).toEqual([41]);
    await act(async () => asked[0]!.answer(block(41, 20, 10)));
    expect(wide()).toBe(52); // the older shape came, and nothing jumps back
    expect(asked.map((one) => one.sizes.wide)).toEqual([41, 52]);
    await act(async () => asked[1]!.answer(block(52, 20, 10)));
    expect(seen).toMatchObject({ stand: { stretch: [1, 1, 1] } });
  });

  it("moves a piece of the start page at once, also with a size that only the piece itself knows", async () => {
    known = { high: [0, 2, 1] };
    render(page({ ...at(1, 40), code: "a piece", size_mm: [40, 20, 25] }));
    await act(async () => undefined);
    slide(15, "Height");
    expect(seen!.size_mm).toEqual([40, 30, 30]);
  });

  it("looks how the design moves when a hand comes near, and not when it only crosses the panel", async () => {
    const { container } = render(page({ ...at(1, 40), code: "a new one" }));
    const place = container.querySelectorAll(".one-size")[2]!; // the first is how large all of it is
    fireEvent.pointerEnter(place);
    act(() => vi.advanceTimersByTime(80));
    fireEvent.pointerLeave(place);
    act(() => vi.advanceTimersByTime(500));
    expect(asked).toEqual([]);
    fireEvent.pointerEnter(place);
    act(() => vi.advanceTimersByTime(200));
    expect(asked.map((one) => one.sizes)).toEqual([{ wide: 40, high: 13 }]);
    fireEvent.pointerLeave(container.querySelector(".body")!);
    await act(async () => asked[0]!.answer(block(40, 20, 13)));
    expect(asked).toHaveLength(1); // the hand has gone, so the other size isn't looked at
    expect(seen).toBeNull(); // and nobody sees anything of it
  });

  it("asks for a newer size on top when a drawing takes long", async () => {
    render(page(at(1, 40)));
    slide(41);
    slide(60);
    await act(async () => vi.advanceTimersByTime(1001));
    expect(asked.map((one) => one.sizes.wide)).toEqual([41, 60]);
    await act(async () => asked[0]!.answer(null)); // given up over there
    expect(wide()).toBe(60);
  });

  it("sends the exact release immediately even with two outstanding previews", async () => {
    render(page(at(1, 40)));
    slide(41);
    slide(60);
    act(() => vi.advanceTimersByTime(1001));
    slide(61);
    await letGo();
    expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[41, false], [60, false], [61, true]]);
  });

  it("asks less often on a server while the hand moves, and at once when it lets go", async () => {
    setHosted(true);
    render(page(at(1, 40)));
    for (let step = 1; step <= 20; step += 1) { // a second, and each answer comes at once
      slide(40 + step);
      expect(wide()).toBeCloseTo(40 + step); // what is on the screen goes with the hand all the same
      for (const one of asked) await act(async () => one.answer(block(one.sizes.wide!, 20, 10)));
      await act(async () => vi.advanceTimersByTime(50));
    }
    expect(asked.map((one) => one.sizes.wide)).toEqual([41, 48, 56]);
    await act(async () => { fireEvent.pointerUp(slider()); });
    expect([asked.length, asked.at(-1)!.sizes.wide, asked.at(-1)!.fine]).toEqual([4, 60, true]);
    setHosted(false);
  });

  it("draws where the hand rests on a server, too", async () => {
    setHosted(true);
    render(page(at(1, 40)));
    slide(41);
    await act(async () => asked[0]!.answer(block(41, 20, 10)));
    slide(60);
    expect(asked).toHaveLength(1);
    await act(async () => vi.advanceTimersByTime(400));
    expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[41, false], [60, false]]);
    setHosted(false);
  });

  const letGo = (name?: string) => act(async () => { fireEvent.pointerUp(slider(name)); });
  const pull = async (to: number, name?: string) => {
    slide(to, name);
    await letGo(name);
  };

  it("makes no version when the hand lets go: it writes the change down, and draws it finely", async () => {
    render(page(at(1, 40)));
    await pull(50);
    expect(written).toEqual([[1, { wide: 50 }]]);
    expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[50, false], [50, true]]);
    await act(async () => asked[0]!.answer(block(50, 20, 10)));
    await act(async () => asked[1]!.answer(block(50, 20, 10)));
    expect(seen).toMatchObject({ size_mm: [50, 20, 10], stand: { stretch: [1, 1, 1] } });
    await act(async () => vi.advanceTimersByTime(5000));
    expect(asked).toHaveLength(2); // and that is all
    expect(toSave(at(1, 40))).toEqual({ sizes: { wide: 50 }, bent: {} });
  });

  it("lets one point at a spot of what is on the screen, as soon as that is drawn finely", async () => {
    let on: ReturnType<typeof useSeen> = null;
    const version = at(1, 40);
    const built = { kind: "tray-1", revision: "tray-1/1", mesh: version.mesh, of: version };
    const Points = () => {
      on = useSeen(built);
      return null;
    };
    render(<>{page(version)}<Points /></>);
    expect(on).toBe(built);
    await pull(50);
    expect(on).toBeNull(); // a guess has no spots
    const drawn = block(50, 20, 10);
    await act(async () => asked.at(-1)!.answer(drawn));
    expect(on).toMatchObject({ kind: "tray-1", mesh: drawn });
    const before = on!.revision;
    expect(before).not.toBe(built.revision);
    await pull(60);
    await act(async () => asked.at(-1)!.answer(block(60, 20, 10)));
    expect(on!.revision).not.toBe(before); // so a spot on the shape of before is gone
    await act(async () => changes.reset());
    expect(on).toBe(built);
  });

  it("goes back one pull at a time, and forward again", async () => {
    render(page(at(1, 40)));
    expect(changes).toMatchObject({ unsaved: false, undo: undefined, redo: undefined });
    await pull(50);
    await pull(12, "Height");
    await pull(60);
    const sizes = () => [slider(), slider("Height")].map((one) => Number((one as HTMLInputElement).value));
    const seenAt = [sizes()];
    for (const way of ["undo", "undo", "undo", "redo"] as const) {
      await act(async () => changes[way]!());
      seenAt.push(sizes());
    }
    expect(seenAt).toEqual([[60, 12], [50, 12], [50, 10], [40, 10], [50, 10]]);
    await pull(20, "Height"); // what was undone is gone from here on
    expect(changes.redo).toBeUndefined();
    expect(written.at(-1)).toEqual([1, { wide: 50, high: 20 }]);
  });

  it("goes back to the version with Reset, which can be undone, too", async () => {
    render(page(at(1, 40)));
    await pull(50);
    await pull(12, "Height");
    await act(async () => changes.reset());
    expect([seen, changes.unsaved, written.at(-1)]).toEqual([null, false, [1, {}]]);
    await act(async () => changes.undo!());
    expect(seen!.size_mm).toEqual([50, 20, 12]);
    expect(changes.unsaved).toBe(true);
  });

  it("is unsaved no more when it is back at the sizes of the version", async () => {
    render(page(at(1, 40)));
    await pull(50);
    expect(changes.unsaved).toBe(true);
    await pull(40);
    expect([changes.unsaved, toSave(at(1, 40)), written.at(-1)]).toEqual([false, null, [1, {}]]);
  });

  it("goes back to the last sizes that could be drawn, and says why", async () => {
    const told = vi.fn();
    onTrouble(told);
    render(page(at(1, 40)));
    await pull(50);
    await act(async () => asked.at(-1)!.answer(block(50, 20, 10)));
    await pull(70);
    await act(async () => asked.at(-1)!.refuse("The hole is wider than the tray."));
    expect(slider()).toHaveValue("50");
    expect(told).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ message: "The hole is wider than the tray." }));
    expect(written.at(-1)).toEqual([1, { wide: 50 }]);
    expect(changes.redo).toBeUndefined();
  });

  it("uses a matching row while scrubbing counts and requests the exact release", async () => {
    const row = (count: number): Mesh => ({
      vertices: Array.from({ length: count }, (_, x) => [x, 0, 0, x, 1, 0, x, 0, 1]).flat(),
      indices: Array.from({ length: count * 3 }, (_, i) => i),
      parts: Array.from({ length: count }, (_, i) => ({ name: "Part " + i, triangles: 1, opens: null, lies_on: "bottom", size_mm: [0, 1, 1] })),
    });
    const model = { ...at(1, 40), mesh: row(40), schema: { ...schema, wide: size("Width", 40, { kind: "count" }) } };
    let second: ReturnType<typeof useMoving> = null;
    const Subscriber = () => {
      second = useMoving(model);
      return null;
    };
    render(<>{page(model)}<Subscriber /></>);
    slide(39);
    await act(async () => asked[0]!.answer(row(39)));
    press(38);
    act(() => vi.advanceTimersByTime(205));
    press(36);
    act(() => vi.advanceTimersByTime(205));
    expect(seen).toMatchObject({ settled: false, stand: { mesh: row(36) } });
    expect(second).toBe(seen);
    const estimate = seen;

    expect(asked).toHaveLength(1);
    await letGo();
    expect(asked.map((q) => [q.sizes.wide, q.fine])).toEqual([[39, false], [36, true]]);
    await act(async () => asked[1]!.answer(row(36)));
    expect(seen).not.toBe(estimate);
    expect(seen).toMatchObject({ settled: true });
  });

  it("shares CPU with a moving assembly while always drawing the released size immediately", async () => {
    const model = at(1, 40);
    model.mesh.parts = ["Base", "Arm"].map((name) => ({
      name, triangles: 6, lies_on: "", size_mm: [40, 20, 10], opens: null,
    }));
    render(page(model));
    slide(41);
    press(43);
    await act(async () => asked[0]!.answer(block(41, 20, 10)));
    expect(wide()).toBe(43);
    act(() => vi.advanceTimersByTime(60));
    press(44);
    expect(wide()).toBe(44);
    expect(asked).toHaveLength(1);
    act(() => vi.advanceTimersByTime(65));
    expect(asked.map((q) => q.sizes.wide)).toEqual([41, 44]);
    press(45);
    await letGo();
    expect(asked.map((q) => [q.sizes.wide, q.fine])).toEqual([[41, false], [44, false], [45, true]]);
    await act(async () => asked[2]!.answer(block(45, 20, 10)));
    await act(async () => asked[1]!.answer(block(44, 20, 10)));
    expect(seen).toMatchObject({ sizes: { wide: 45 }, settled: true });
    act(() => vi.advanceTimersByTime(500));
    expect(asked).toHaveLength(3);
  });

  it("shares a bracketed assembly estimate until a pause or release", async () => {
    const pair = (width: number): Mesh => ({
      ...block(width, 20, 10),
      parts: ["Base", "Arm"].map((name) => ({ name, triangles: 6, lies_on: "", size_mm: [width, 20, 10], opens: null })),
    });
    const model = { ...at(1, 40), mesh: pair(40) };
    let other: ReturnType<typeof useMoving> = null;
    const Subscriber = () => {
      other = useMoving(model);
      return null;
    };
    render(<>{page(model)}<Subscriber /></>);
    slide(60);
    await act(async () => asked[0]!.answer(pair(60)));
    press(50);
    expect(seen).toMatchObject({ settled: false, stand: { share: 0.5 } });
    expect(other).toBe(seen);
    act(() => vi.advanceTimersByTime(200));
    press(46);
    act(() => vi.advanceTimersByTime(210));
    expect(wide()).toBe(46);
    expect(asked).toHaveLength(1);
    act(() => vi.advanceTimersByTime(250));
    press(48);
    await letGo();
    expect(asked.map((q) => [q.sizes.wide, q.fine])).toEqual([[60, false], [46, false], [48, true]]);
    await act(async () => asked[2]!.answer(pair(48)));
    await act(async () => asked[1]!.answer(pair(46)));
    expect(seen).toMatchObject({ sizes: { wide: 48 }, settled: true });
  });

  it("defers costly speculative previews during a dense drag and sends the final immediately", async () => {
    const large = at(1, 40);
    large.mesh.indices = new Array<number>(360000).fill(0);
    const { container } = render(page(large));
    fireEvent.pointerEnter(container.querySelectorAll(".one-size")[1]!);
    act(() => vi.advanceTimersByTime(600));
    expect(asked).toHaveLength(0);
    slide(45);
    act(() => vi.advanceTimersByTime(150));
    press(46);
    expect(wide()).toBe(46);
    expect(asked).toHaveLength(0);
    await letGo();
    expect(asked.map((q) => [q.sizes.wide, q.fine])).toEqual([[46, true]]);
    await act(async () => asked[0]!.answer(block(46, 20, 10)));
    act(() => vi.advanceTimersByTime(2000));
    expect(asked).toHaveLength(1);
    slide(49);
    act(() => vi.advanceTimersByTime(500));
    expect(asked.map((q) => [q.sizes.wide, q.fine])).toEqual([[46, true], [49, false]]);
  });

  it("waits for the page to catch up before treating a slow frame as a pause", async () => {
    const large = at(1, 40);
    large.mesh.indices = new Array<number>(360000).fill(0);
    const pending = new Map<number, FrameRequestCallback>();
    let id = 0;
    const request = vi.spyOn(window, "requestAnimationFrame").mockImplementation((call) => {
      pending.set(++id, call);
      return id;
    });
    const cancel = vi.spyOn(window, "cancelAnimationFrame").mockImplementation((key) => { pending.delete(key); });
    const frames = (...delays: number[]) => act(() => {
      for (const elapsed of delays) {
        vi.advanceTimersByTime(elapsed);
        const due = [...pending.values()];
        pending.clear();
        for (const call of due) call(performance.now());
      }
    });
    try {
      const { rerender } = render(page(large));
      slide(45);
      // A recorded scrub stalled for 746 ms and then delivered three frames in 9 ms.
      frames(7, 746, 1, 8);
      expect(asked).toHaveLength(0);
      press(46);
      frames(100, 100, 100, 100);
      expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[46, false]]);
      press(47);
      frames(800);
      await act(async () => asked[0]!.answer(block(46, 20, 10)));
      expect(asked).toHaveLength(1);
      expect(wide()).toBe(47);
      press(44);
      await letGo();
      expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[46, false], [44, true]]);
      expect(pending.size).toBe(0);
      await act(async () => asked[1]!.answer(block(44, 20, 10)));
      expect(seen?.settled).toBe(true);
      slide(49);
      rerender(page(at(2, 40)));
      expect(pending.size).toBe(0);
      frames(100, 100, 100, 100);
      expect(asked).toHaveLength(2);
    } finally {
      request.mockRestore();
      cancel.mockRestore();
    }
  });

  it("does not let an old answer start another dense build in the middle of a drag", async () => {
    const large = at(1, 40);
    large.mesh.indices = new Array<number>(360000).fill(0);
    render(page(large));
    slide(45);
    act(() => vi.advanceTimersByTime(500));
    slide(46);
    const late = block(45, 20, 10);
    await act(async () => asked[0]!.answer(late));
    expect(asked).toHaveLength(1);
    expect(seen?.stand).toMatchObject({ mesh: large.mesh });
    slide(47);
    await letGo();
    expect(asked.map((q) => [q.sizes.wide, q.fine])).toEqual([[45, false], [47, true]]);
    await act(async () => asked[1]!.answer(block(47, 20, 10)));
    act(() => vi.advanceTimersByTime(500));
    expect(asked).toHaveLength(2);
  });

  it("can always reset to the saved mesh even after preview eviction", async () => {
    render(page(at(1, 40)));
    slide(41);
    for (let to = 41; to <= 52; to++) {
      if (to > 41) press(to);
      await act(async () => asked.at(-1)!.answer(block(to, 20, 10)));
    }
    await letGo();
    await act(async () => asked.at(-1)!.answer(block(52, 20, 10)));
    const count = asked.length;
    await act(async () => changes.reset());
    expect(seen).toBeNull();
    expect(asked).toHaveLength(count);
  });

  it("keeps an exact release through a long scrub and undo, even if a rough answer arrives last", async () => {
    render(page(at(1, 40)));
    await pull(50);
    const exact = block(50, 20, 10);
    await act(async () => asked[1]!.answer(exact));
    await act(async () => asked[0]!.answer(block(50, 20, 9)));
    slide(51);
    for (let to = 51; to <= 62; to++) {
      if (to > 51) press(to);
      await act(async () => asked.at(-1)!.answer(block(to, 20, 10)));
    }
    await letGo();
    await act(async () => asked.at(-1)!.answer(block(62, 20, 10)));
    const sent = asked.length;
    await act(async () => changes.undo!());
    expect(asked).toHaveLength(sent);
    expect(seen?.settled).toBe(true);
    expect(seen && "mesh" in seen.stand && seen.stand.mesh).toBe(exact);
    expect(written.at(-1)).toEqual([1, { wide: 50 }]);
  });

  it("promotes a repeated final so a later release evicts the least recently used one", async () => {
    const large = at(1, 40);
    large.mesh.indices = new Array<number>(360000).fill(0);
    render(page(large));
    for (let to = 41; to <= 48; to++) {
      await pull(to);
      await act(async () => asked.at(-1)!.answer(block(to, 20, 10)));
    }
    await pull(41);
    expect(asked).toHaveLength(8);
    await pull(49);
    await act(async () => asked.at(-1)!.answer(block(49, 20, 10)));
    await pull(41);
    expect(asked).toHaveLength(9);
    expect(seen?.settled).toBe(true);
    await pull(42);
    expect(asked).toHaveLength(10);
    expect(seen?.settled).toBe(false);
  });

  it("never reuses a final from a replaced program with the same design and version number", async () => {
    const { rerender } = render(page(at(1, 40)));
    await pull(50);
    await act(async () => asked[1]!.answer(block(50, 20, 10)));
    rerender(page({ ...at(1, 40), code: "a different program" }));
    expect(seen?.settled).toBe(false);
    expect(asked).toHaveLength(3);
    expect(asked.at(-1)?.fine).toBe(true);
  });

  it("undoes a rapid release without letting the old final evict the displayed mesh", async () => {
    const large = at(1, 40);
    large.mesh.indices = new Array<number>(360000).fill(0);
    render(page(large));
    const original = block(41, 20, 10);
    await pull(41);
    await act(async () => asked[0]!.answer(original));
    for (let to = 42; to <= 48; to++) {
      await pull(to);
      await act(async () => asked.at(-1)!.answer(block(to, 20, 10)));
    }
    await pull(49);
    for (let step = 0; step < 8; step++) await act(async () => changes.undo!());
    await act(async () => asked[8]!.answer(block(49, 20, 10)));
    expect(asked).toHaveLength(9);
    expect(seen?.settled).toBe(true);
    expect(seen && "mesh" in seen.stand && seen.stand.mesh).toBe(original);
  });

  it("identifies the temporary preview until a fine mesh matches this release", async () => {
    render(page(at(1, 40)));
    expect(screen.queryByText("Preview")).toBeNull();
    slide(53);
    expect(screen.getByText("Preview")).toBeVisible();
    await act(async () => asked[0]!.answer(block(53, 20, 10)));
    await letGo();
    expect(screen.getByText("Preview")).toBeVisible();
    await act(async () => asked.at(-1)!.answer(block(53, 20, 10)));
    expect(screen.queryByText("Preview")).toBeNull();
  });

  it("retries the same target when a previous release fails during a new drag", async () => {
    const large = at(1, 40);
    large.mesh.indices = new Array<number>(360000).fill(0);
    render(page(large));
    await pull(55);
    slide(56);
    slide(55);
    await act(async () => asked[0]!.refuse("The drawing timed out."));
    await letGo();
    expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[55, true], [55, true]]);
    await act(async () => asked[1]!.answer(block(55, 20, 10)));
    expect(seen?.settled).toBe(true);
  });

  it("lets the person retry the same size after a failed final build", async () => {
    onTrouble(vi.fn());
    render(page(at(1, 40)));
    await pull(55);
    await act(async () => asked.at(-1)!.refuse("The drawing timed out."));
    expect(slider()).toHaveValue("40");
    const sent = asked.length;
    await pull(55);
    await act(async () => vi.advanceTimersByTime(1200));
    expect(asked.slice(sent).some((one) => one.fine && one.sizes.wide === 55)).toBe(true);
    await act(async () => asked.findLast((one) => one.fine)!.answer(block(55, 20, 10)));
    expect(seen?.settled).toBe(true);
  });

  it("keeps the change when nobody answers", async () => {
    const told = vi.fn();
    onTrouble(told);
    render(page(at(1, 40)));
    await pull(50);
    await act(async () => asked.at(-1)!.vanish());
    expect(slider()).toHaveValue("50");
    expect(told).not.toHaveBeenCalled();
  });

  it("does not ask again and again when the answer is that there is none", async () => {
    render(page(at(1, 40)));
    await pull(50);
    for (let round = 0; round < 5; round += 1) await act(async () => asked.at(-1)!.answer(null));
    expect(asked.length).toBeLessThan(4);
    await act(async () => vi.advanceTimersByTime(300));
    await act(async () => asked.at(-1)!.answer(block(50, 20, 10)));
    expect(wide()).toBe(50);
  });

  it("is as it was left when somebody comes back, to this version and no other", async () => {
    const { rerender } = render(page(at(1, 40)));
    await pull(50);
    rerender(page(at(2, 45)));
    expect([seen, changes.unsaved]).toEqual([null, false]);
    await pull(55);
    rerender(page(at(1, 40)));
    expect([wide(), changes.unsaved]).toEqual([50, true]);
    await act(async () => changes.undo!());
    expect(slider()).toHaveValue("40");
    rerender(page(at(2, 45)));
    expect(wide()).toBeCloseTo(55);
  });

  it("begins with what the server has kept, also in another window", async () => {
    bring(at(1, 40), { sizes: { wide: 66, gone: 3 }, bent: {} });
    render(page(at(1, 40)));
    expect([wide(), changes.unsaved]).toEqual([66, true]);
    expect(asked.map((one) => [one.sizes.wide, one.fine])).toEqual([[66, true]]);
    await act(async () => changes.undo!());
    expect([seen, written.at(-1)]).toEqual([null, [1, {}]]);
  });

  it("writes down also what the hand holds while the page goes", async () => {
    render(page(at(1, 40)));
    slide(50);
    expect(written).toEqual([]);
    await act(async () => { window.dispatchEvent(new Event("pagehide")); });
    expect(written).toEqual([[1, { wide: 50 }]]);
  });

  it("is a step when an arrow key rests, and none when it is back where it began", async () => {
    render(page(at(1, 40)));
    for (const to of [41, 42, 43]) {
      press(to);
      await act(async () => { fireEvent.keyUp(slider(), { key: "ArrowRight" }); });
      await act(async () => vi.advanceTimersByTime(200));
    }
    expect(written).toEqual([]);
    await act(async () => vi.advanceTimersByTime(600));
    expect(written).toEqual([[1, { wide: 43 }]]);
    slide(50);
    slide(43);
    await letGo();
    expect(written).toHaveLength(1);
    await act(async () => changes.undo!());
    expect(changes.undo).toBeUndefined();
  });

  it("follows a number while it is typed, and Escape takes it back", async () => {
    render(page(at(1, 40)));
    const field = screen.getByRole("textbox", { name: "Width" });
    fireEvent.change(field, { target: { value: "6" } });
    expect(seen).toBeNull(); // too small to be meant
    fireEvent.change(field, { target: { value: "65" } });
    expect(wide()).toBe(65);
    await act(async () => { fireEvent.keyDown(field, { key: "Escape" }); });
    expect(seen).toBeNull();
    expect(field).toHaveValue("40");
    expect([changes.unsaved, changes.undo, written]).toEqual([false, undefined, []]);
  });
});
