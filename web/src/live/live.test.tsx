import { act, fireEvent, render, screen } from "@testing-library/react";
import type { Mesh, Size, SizeValue, Version } from "../api/types";
import { Adjust } from "../components/Adjust";
import { blender, partGeometry, stretched } from "../viewer/geometry";
import { axesOf, follow, slopesFrom, type Drawn } from "./follow";
import { bring, forget, onTrouble, toSave, useChanges, useMoving, useSeen, type Changes } from "./live";

/** A block, with the same corners in the same order whatever its size. */
const block = (x: number, y: number, z: number): Mesh => ({
  vertices: [0, 0, 0, x, 0, 0, x, y, 0, 0, y, 0, 0, 0, z, x, 0, z, x, y, z, 0, y, z],
  indices: [0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4, 1, 2, 6, 1, 6, 5, 2, 3, 7, 2, 7, 6, 3, 0, 4, 3, 4, 7],
});
const size = (label: string, value: number, more: Partial<Size> = {}): Size => ({ value, min: 1, max: 200, step: 1, label, ...more });
const drawn = (sizes: Record<string, SizeValue>, x: number, y: number, z: number, more: Partial<Drawn> = {}): Drawn => ({ sizes, mesh: block(x, y, z), size_mm: [x, y, z], ...more });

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

  it("is the shape as it is while new words are drawn, never a stretched one", () => {
    const plate = { wide: size("Width", 60), name: { value: "Ada", min: 0, max: 0, step: 1, label: "Name", text: true, longest: 20 } as Size };
    const ada = drawn({ wide: 60, name: "Ada" }, 72, 20, 3);
    expect(follow([ada], plate, { wide: 60, name: "Grace" })).toMatchObject({ mesh: ada.mesh, stretch: [1, 1, 1], size_mm: [72, 20, 3] });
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
  expect(part.edges.getAttribute("position").count).toBe(24);
  const higher = stretched(part, [1, 1, 2]);
  expect(higher.surface).toBe(part.surface);
  expect(higher.box.max.z).toBe(60);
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
    const place = container.querySelectorAll(".one-size")[1]!;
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

describe("a choice", () => {
  const schema: Record<string, Size> = { wide: size("Width", 40, { min: 20, max: 80 }), side: { ...size("Beside it", 1, { min: 0, max: 2 }), choices: ["Nothing", "A cup", "A peg"], picks: true } };
  const at = (side: number): Version => ({ design: "stand-1", number: 1, why: "", made_at: "", size_mm: [50, 20, 10], notes: [], sizes: { wide: 40, side }, schema, code: "a stand", ours: true, mesh: block(50, 20, 10) });
  let asked: { sizes: Record<string, number>; fine: boolean }[];
  let written: Record<string, number>[];
  let seen: ReturnType<typeof useMoving>;
  const Sees = ({ version }: { version: Version }) => {
    seen = useMoving(version);
    return null;
  };
  const nothing = { rests: null, saving: false, unsaved: null, colour: "", checks: null, checking: 0, onChecking: vi.fn(), onCheck: vi.fn(), onFix: vi.fn(), onProgram: vi.fn(), onFold: vi.fn() };

  beforeEach(() => {
    vi.useFakeTimers();
    [asked, written] = [[], []];
    vi.stubGlobal("fetch", vi.fn((path: string, { body }: { body: string }) => new Promise((done) => {
      if (path === "/api/moves") return done({ json: async () => ({ ok: true, data: { slopes: {} } }) });
      const { sizes, fine } = JSON.parse(body) as { sizes: Record<string, number>; fine: boolean };
      if (path === "/api/unsaved") written.push(sizes);
      else asked.push({ sizes, fine });
      if (path === "/api/unsaved") done({ json: async () => ({ ok: true, data: {} }) });
    })));
  });
  afterEach(() => {
    forget();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("is a tile for each, and a press asks once for the real shape, with no guess in between", async () => {
    const { container } = render(<><Adjust {...nothing} version={at(1)} /><Sees version={at(1)} /></>);
    expect(screen.queryByRole("slider", { name: "Beside it, slider" })).toBeNull();
    expect(screen.getByRole("radio", { name: "A cup" })).toHaveAttribute("aria-checked", "true"); // it picks parts, so it is a tile with a picture
    fireEvent.pointerEnter(container.querySelectorAll(".one-size")[1]!);
    await act(async () => vi.advanceTimersByTime(500));
    expect(asked.every((one) => one.sizes.side === 1)).toBe(true); // a hand near it draws no other choice ahead, only the slider's sizes
    asked = [];
    await act(async () => { fireEvent.click(screen.getByRole("radio", { name: "A peg" })); });
    expect(asked).toEqual([{ sizes: { wide: 40, side: 2 }, fine: true }]);
    expect(written).toEqual([{ side: 2 }]);
    expect(screen.getByRole("radio", { name: "A peg" })).toHaveAttribute("aria-checked", "true");
    expect(seen).toMatchObject({ size_mm: [50, 20, 10], stand: { stretch: [1, 1, 1] } }); // the one there is, as it is
  });

  it("draws the pictures of its choices again once another size is drawn finely, and not while a hand is on it", async () => {
    const answers: (() => void)[] = [];
    vi.stubGlobal("fetch", vi.fn((path: string, { body }: { body: string }) => new Promise((done) => {
      if (path !== "/api/moving") return done({ json: async () => ({ ok: true, data: { slopes: {} } }) });
      const { sizes } = JSON.parse(body) as { sizes: Record<string, number> };
      answers.push(() => done({ json: async () => ({ ok: true, data: { mesh: block(sizes.wide! + 10, 20, 10), size_mm: [sizes.wide! + 10, 20, 10] } }) }));
    })));
    render(<Adjust {...nothing} version={at(1)} />);
    const picture = () => screen.getByRole("radio", { name: "A peg" }).querySelector("img")?.getAttribute("src");
    expect(picture()).toBe("/api/designs/stand-1/1/choices/side/2.png");
    const slider = screen.getByRole("slider", { name: "Width, slider" });
    fireEvent.pointerDown(slider);
    fireEvent.change(slider, { target: { value: 55 } });
    await act(async () => answers.shift()!()); // a rough one, while the hand is still on it
    expect(picture()).toBe("/api/designs/stand-1/1/choices/side/2.png");
    await act(async () => { fireEvent.pointerUp(slider); });
    await act(async () => vi.advanceTimersByTime(1000));
    await act(async () => answers.shift()!()); // as finely as a version
    expect(picture()).toBe("/api/designs/stand-1/1/choices/side/2.png?wide=55");
    fireEvent.pointerDown(slider);
    fireEvent.change(slider, { target: { value: 40 } }); // back to the saved width, which is drawn already
    await act(async () => { fireEvent.pointerUp(slider); });
    await act(async () => vi.advanceTimersByTime(1000));
    expect(picture()).toBe("/api/designs/stand-1/1/choices/side/2.png");
  });

  it("is never stretched or blended into another one", () => {
    const [cup, peg] = [drawn({ wide: 40, side: 1 }, 50, 20, 10), drawn({ wide: 40, side: 2 }, 52, 20, 12)];
    expect(follow([cup], schema, { wide: 40, side: 2 }, { side: [10, 0, 0] })).toMatchObject({ mesh: cup.mesh, stretch: [1, 1, 1], size_mm: [50, 20, 10] });
    expect(follow([cup, peg], schema, { wide: 40, side: 0 })).not.toHaveProperty("share");
  });
});
