import { act, fireEvent, render, screen } from "@testing-library/react";
import type { Mesh, Size, Version } from "../api/types";
import { Adjust } from "../components/Adjust";
import { blender, partGeometry, stretched } from "../viewer/geometry";
import { axesOf, follow, slopesFrom, type Drawn } from "./follow";
import { forget, useMoving } from "./live";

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
  let asked: { sizes: Record<string, number>; answer: Answer }[];
  let seen: ReturnType<typeof useMoving>;
  let known: Record<string, number[]>;
  const Sees = ({ version }: { version: Version }) => {
    seen = useMoving(version);
    return null;
  };
  const nothing = { rests: null, colour: "", checks: null, checking: 0, onChecking: vi.fn(), onCheck: vi.fn(), onFix: vi.fn(), onProgram: vi.fn(), onFold: vi.fn() };
  const page = (version: Version, onResize: Parameters<typeof Adjust>[0]["onResize"]) => <><Adjust {...nothing} version={version} onResize={onResize} /><Sees version={version} /></>;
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
    known = {};
    vi.stubGlobal("fetch", vi.fn((path: string, { body, signal }: { body: string; signal: AbortSignal }) => new Promise((done, fail) => {
      if (path === "/api/moves") return done({ json: async () => ({ ok: true, data: { slopes: known } }) });
      signal.addEventListener("abort", () => fail(new Error("gone")));
      const { sizes } = JSON.parse(body) as { sizes: Record<string, number> };
      asked.push({ sizes, answer: (mesh) => done({ json: async () => ({ ok: true, data: { mesh, ...(mesh ? { size_mm: [sizes.wide, 20, sizes.high] } : {}) } }) }) });
    })));
  });
  afterEach(() => {
    forget();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("moves the design at once, asks for one shape at a time, and always for the last size", async () => {
    render(page(at(1, 40), vi.fn()));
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
    render(page({ ...at(1, 40), code: "a piece", size_mm: [40, 20, 25] }, vi.fn()));
    await act(async () => undefined);
    slide(15, "Height");
    expect(seen!.size_mm).toEqual([40, 30, 30]);
  });

  it("looks how the design moves when a hand comes near, and not when it only crosses the panel", async () => {
    const { container } = render(page({ ...at(1, 40), code: "a new one" }, vi.fn()));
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
    render(page(at(1, 40), vi.fn()));
    slide(41);
    slide(60);
    await act(async () => vi.advanceTimersByTime(1001));
    expect(asked.map((one) => one.sizes.wide)).toEqual([41, 60]);
    await act(async () => asked[0]!.answer(null)); // given up over there
    expect(wide()).toBe(60);
  });

  it("makes one version when the hand lets go, and the design stays as it is until that is there", async () => {
    let made: (version: Version | null) => void = () => undefined;
    const onResize = vi.fn(() => new Promise<Version | null>((done) => (made = done)));
    const { rerender } = render(page(at(1, 40), onResize));
    slide(50);
    await act(async () => { fireEvent.pointerUp(slider()); });
    expect(onResize).toHaveBeenCalledExactlyOnceWith({ wide: 50 }, 1);
    expect(wide()).toBe(50);
    slide(12, "Height"); // on with the next one, without waiting
    await act(async () => { fireEvent.pointerUp(slider("Height")); });
    expect(onResize).toHaveBeenCalledOnce();
    await act(async () => made(at(2, 50)));
    rerender(page(at(2, 50), onResize));
    expect(onResize).toHaveBeenLastCalledWith({ wide: 50, high: 12 }, 2);
    expect(seen!.size_mm).toEqual([50, 20, 12]);
    await act(async () => made(at(3, 50, 12)));
    rerender(page(at(3, 50, 12), onResize));
    expect(seen).toBeNull();
    rerender(page(at(1, 40), onResize)); // undone twice
    expect(seen).toBeNull();
    expect(slider()).toHaveValue("40");
  });

  it("goes back when it can't be drawn", async () => {
    render(page(at(1, 40), vi.fn().mockResolvedValue(null)));
    slide(50);
    await act(async () => { fireEvent.pointerUp(slider()); });
    expect(seen).toBeNull();
    expect(slider()).toHaveValue("40");
  });

  it("makes one version of many presses of an arrow key, and none when it is back where it began", async () => {
    const onResize = vi.fn().mockResolvedValue(at(2, 43));
    const { unmount } = render(page(at(1, 40), onResize));
    for (const to of [41, 42, 43]) {
      press(to);
      await act(async () => { fireEvent.keyUp(slider(), { key: "ArrowRight" }); });
      await act(async () => vi.advanceTimersByTime(200));
    }
    expect(onResize).not.toHaveBeenCalled();
    await act(async () => vi.advanceTimersByTime(600));
    expect(onResize).toHaveBeenCalledExactlyOnceWith({ wide: 43 }, 1);
    unmount();
    onResize.mockClear();
    render(page(at(7, 40), onResize));
    slide(50);
    slide(40);
    await act(async () => { fireEvent.pointerUp(slider()); });
    expect(onResize).not.toHaveBeenCalled();
  });

  it("follows a number while it is typed, and Escape takes it back", async () => {
    const onResize = vi.fn();
    render(page(at(1, 40), onResize));
    const field = screen.getByRole("textbox", { name: "Width" });
    fireEvent.change(field, { target: { value: "6" } });
    expect(seen).toBeNull(); // too small to be meant
    fireEvent.change(field, { target: { value: "65" } });
    expect(wide()).toBe(65);
    await act(async () => { fireEvent.keyDown(field, { key: "Escape" }); });
    expect(seen).toBeNull();
    expect(field).toHaveValue("40");
    expect(onResize).not.toHaveBeenCalled();
  });
});
