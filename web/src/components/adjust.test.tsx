import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ComponentProps } from "react";
import { api } from "../api/client";
import type { CheckRow, Size, Version } from "../api/types";
import { setHosted } from "../lib/hosted";
import { forget, onTrouble, saved, toSave, useChanges, useMoving } from "../live/live";
import { Unsaved } from "../live/Unsaved";
import { Adjust } from "./Adjust";
import { digits, SizeSlider } from "./SizeSlider";

const size = (more: Partial<Size> = {}): Size => ({ value: 40, min: 20, max: 80, step: 0.5, label: "Width", ...more });

describe("a size", () => {
  const onDone = vi.fn();
  const One = ({ of = size(), at = 40 }: { of?: Size; at?: number }) => {
    const [value, setValue] = useState(at);
    return <SizeSlider label={of.label} unit="mm" size={of} value={value} onMove={setValue} onDone={onDone} />;
  };
  const field = () => screen.getByRole<HTMLInputElement>("textbox", { name: "Width" });
  beforeEach(() => onDone.mockClear());
  afterEach(() => vi.useRealTimers());

  it("can be typed, with a comma too, and Enter or leaving takes it", async () => {
    render(<One />);
    await userEvent.type(field(), "52,5{Enter}", { initialSelectionStart: 0, initialSelectionEnd: 9 });
    expect(onDone).toHaveBeenCalledExactlyOnceWith(52.5);
    expect(field()).toHaveValue("52.5");
    await userEvent.clear(field());
    await userEvent.type(field(), "61");
    await userEvent.tab();
    expect(onDone).toHaveBeenLastCalledWith(61);
  });

  it("takes the whole number with one press, also on its unit", async () => {
    render(<One />);
    await userEvent.click(screen.getByText("mm"));
    expect(field()).toHaveFocus();
    expect([field().selectionStart, field().selectionEnd]).toEqual([0, 2]);
  });

  it("is brought to the most or the least when more is asked for, and says so", async () => {
    render(<One />);
    await userEvent.clear(field());
    await userEvent.type(field(), "900{Enter}");
    expect(onDone).toHaveBeenLastCalledWith(80);
    expect(screen.getByRole("status")).toHaveTextContent("Most");
    await userEvent.clear(field());
    await userEvent.type(field(), "3{Enter}");
    expect(onDone).toHaveBeenLastCalledWith(20);
    expect(screen.getByRole("status")).toHaveTextContent("Least");
  });

  it("goes by one step with an arrow key and by ten with Shift, and is done when they rest", () => {
    vi.useFakeTimers();
    render(<One />);
    fireEvent.keyDown(field(), { key: "ArrowUp" });
    fireEvent.keyDown(field(), { key: "ArrowUp", shiftKey: true });
    expect(field()).toHaveValue("45.5");
    fireEvent.keyDown(field(), { key: "ArrowDown" });
    expect(onDone).not.toHaveBeenCalled();
    act(() => vi.advanceTimersByTime(700));
    expect(onDone).toHaveBeenCalledExactlyOnceWith(45);
  });

  it("gets its first value back with a double click on its name", async () => {
    render(<One at={71} />);
    await userEvent.dblClick(screen.getByText("Width"));
    expect(onDone).toHaveBeenCalledExactlyOnceWith(40);
    expect(field()).toHaveValue("40");
  });

  it("keeps the knob under the finger between two steps, and the number on a step", () => {
    render(<One of={size({ step: 10 })} />);
    const slider = screen.getByRole<HTMLInputElement>("slider");
    fireEvent.pointerDown(slider);
    fireEvent.change(slider, { target: { value: "57.4" } });
    expect(slider).toHaveValue("57.4");
    expect(field()).toHaveValue("60");
    fireEvent.pointerUp(slider);
    expect(slider).toHaveValue("60");
    expect(onDone).toHaveBeenCalledExactlyOnceWith(60);
  });

  it("is done when the hand lets go beside it, and never captures the pointer: in Safari it would stand still", () => {
    const capture = vi.fn();
    Object.assign(Element.prototype, { setPointerCapture: capture });
    const { unmount } = render(<One />);
    const slider = screen.getByRole("slider");
    fireEvent.pointerDown(slider);
    fireEvent.change(slider, { target: { value: "60" } });
    expect(onDone).not.toHaveBeenCalled();
    fireEvent.pointerUp(document.body);
    expect(onDone).toHaveBeenCalledExactlyOnceWith(60);
    fireEvent.pointerUp(document.body);
    expect(onDone).toHaveBeenCalledOnce();
    fireEvent.pointerDown(slider);
    fireEvent.change(slider, { target: { value: "30" } });
    unmount();
    fireEvent.pointerUp(document.body);
    expect(onDone).toHaveBeenCalledOnce();
    expect(capture).not.toHaveBeenCalled();
    delete (Element.prototype as Partial<Element>).setPointerCapture;
  });

  it("has a field as wide as its longest number", () => {
    expect([digits([size()]), digits([size({ max: 120, step: 1 })]), digits([size({ min: 1.6, max: 140, step: 0.25 })])]).toEqual([4, 3, 6]);
  });
});

describe("the panel", () => {
  const at = (number: number, sizes: Record<string, number>, design = "tray-1"): Version => ({ design, number, why: "", made_at: "", size_mm: [sizes.wide!, 20, 10], notes: [], sizes, schema: { wide: size(), wall: size({ label: "Wall", value: 2, min: 1, max: 4 }) }, code: "", ours: true, mesh: { vertices: [], indices: [] } });
  const does = { onCheck: vi.fn(), onFix: vi.fn(), onProgram: vi.fn(), onFold: vi.fn() };
  const nothing = { version: at(1, { wide: 40, wall: 2 }), rests: null, saving: false, unsaved: null, colour: "", checks: null, ...does };
  const Whole = (given: Omit<ComponentProps<typeof Adjust>, "checking" | "onChecking">) => {
    const [checking, setChecking] = useState(0);
    return <Adjust {...given} checking={checking} onChecking={(open) => setChecking(open ? 1 : 0)} />;
  };
  const rows: CheckRow[] = [
    { id: "solid", label: "Closed all around", status: "good", says: "None of its 36 edges is open." },
    { id: "hangs", label: "Prints without supports", status: "look", says: "2.1 cm² hang in the air as it is drawn." },
  ];
  const lit = (container: HTMLElement) => [...container.querySelectorAll(".was-changed")].map((one) => one.parentElement!.querySelector(".name")!.textContent);
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => act(() => { forget(); setHosted(false); }));

  describe("groups of sizes", () => {
    beforeEach(() => {
      vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
      vi.spyOn(api, "moving").mockImplementation(() => new Promise(() => undefined));
      vi.spyOn(api, "unsaved").mockResolvedValue({});
    });
    afterEach(() => vi.restoreAllMocks());

    it("locks a size for the AI and still lets the person edit it", async () => {
      const onLock = vi.fn();
      const { rerender } = render(<Whole {...nothing} onLock={onLock} />);
      const lock = () => screen.getByRole("button", { name: "Lock Width for AI edits" });
      expect(lock()).toHaveAttribute("aria-pressed", "false");
      expect(screen.queryByRole("button", { name: "Lock Size for AI edits" })).toBeNull();
      await userEvent.click(lock());
      expect(onLock).toHaveBeenCalledExactlyOnceWith("wide", true);
      rerender(<Whole {...nothing} locked={["wide"]} onLock={onLock} />);
      expect(lock()).toHaveAttribute("aria-pressed", "true");
      const field = screen.getByRole("textbox", { name: "Width" });
      fireEvent.change(field, { target: { value: "50" } });
      fireEvent.keyDown(field, { key: "Enter" });
      expect(screen.getByRole("slider", { name: "Width, slider" })).toHaveValue("50");
      expect(lock()).toHaveAttribute("aria-pressed", "true");
      await userEvent.click(lock());
      expect(onLock).toHaveBeenLastCalledWith("wide", false);
      rerender(<Whole {...nothing} onLock={onLock} rests="Your AI is changing it" />);
      expect(lock()).toBeDisabled();
      rerender(<Whole {...nothing} onLock={onLock} version={{ ...nothing.version, ours: false }} />);
      expect(screen.queryByRole("button", { name: /for AI edits/ })).toBeNull();
    });

    it("leaves short forms and a single category in their original order", () => {
      const { rerender } = render(<Whole {...nothing} />);
      expect(screen.queryByRole("group")).toBeNull();
      expect(screen.getAllByRole("textbox").map((one) => one.getAttribute("aria-label"))).toEqual(["Size", "Width", "Wall"]);
      const schema = { wall: size({ label: "Wall" }) };
      rerender(<Whole {...nothing} version={{ ...nothing.version, schema }} />);
      expect(screen.queryByRole("group")).toBeNull();
      rerender(<Whole {...nothing} version={{ ...nothing.version, schema: { wide: size(), high: size({ label: "Höhe" }), wallpaper: size({ label: "Length" }) } }} />);
      expect(screen.queryByRole("group")).toBeNull();
    });

    it("keeps the labels and order within each group, and follows that order by keyboard", async () => {
      const schema = {
        wallThickness: size({ label: "壁厚", kind: "length" }),
        twist: size({ label: "Drehung", kind: "angle" }),
        wide: size({ label: "Breite" }),
        n: size({ label: "Löcher", kind: "count", step: 1 }),
        height: size({ label: "Höhe" }),
        effect: size({ label: "Flutes", kind: "count", step: 1 }),
      };
      const version = { ...nothing.version, schema, sizes: Object.fromEntries(Object.keys(schema).map((name) => [name, 40])) };
      render(<Whole {...nothing} version={version} />);
      expect(screen.getAllByRole("group").map((group) => within(group).getByRole("heading").textContent)).toEqual(["Dimensions", "Appearance", "Structure"]);
      const names = (group: string) => within(screen.getByRole("group", { name: group })).getAllByRole("textbox").map((one) => one.getAttribute("aria-label"));
      expect(names("Dimensions")).toEqual(["Breite", "Höhe"]);
      expect(names("Appearance")).toEqual(["Drehung", "Flutes"]);
      expect(names("Structure")).toEqual(["壁厚", "Löcher"]);
      const user = userEvent.setup();
      act(() => screen.getByRole("slider", { name: "Höhe, slider" }).focus());
      await user.tab();
      const field = screen.getByRole("textbox", { name: "Drehung" });
      expect(field).toHaveFocus();
      await user.keyboard("{ArrowUp}");
      expect(field).toHaveValue("40.5");
      expect(field).toHaveFocus();
      await user.tab();
      expect(screen.getByRole("slider", { name: "Drehung, slider" })).toHaveFocus();
      expect(version.sizes.twist).toBe(40);
    });
  });

  describe("the spiral vase controls", () => {
    // Only the numeric controls. Preview replies stand in for the worker, with an identifying height and width.
    const schema = {
      height: { label: "Height", min: 150, max: 235, step: 5, value: 180 },
      width: { label: "Body scale (mm)", min: 86, max: 110, step: 2, value: 100 },
      twist: { label: "Twist (degrees)", min: 35, max: 110, step: 5, value: 90 },
      depth: { label: "Rib depth", min: 2, max: 5, step: 0.5, value: 4 },
    };
    const sizes = { height: 180, width: 100, twist: 90, depth: 4 };
    const version = { ...nothing.version, design: "vase", schema, sizes, size_mm: [100, 100, 180] };
    const preview = (at: Version["sizes"]) => ({ mesh: version.mesh, size_mm: [at.width!, at.width!, at.height!] });
    const slider = (label = "Height") => screen.getByRole("slider", { name: `${label}, slider` });
    let seen: ReturnType<typeof useMoving>;
    const Panel = () => {
      const changes = useChanges(version);
      seen = useMoving(version);
      return <Whole {...nothing} version={version} unsaved={<><button onClick={changes.reset}>Reset</button><button onClick={changes.undo}>Undo</button></>} />;
    };
    beforeEach(() => {
      vi.spyOn(api, "moves").mockResolvedValue({ slopes: {} });
      vi.spyOn(api, "moving").mockImplementation(async (_design, _number, at) => preview(at));
      vi.spyOn(api, "unsaved").mockResolvedValue({});
    });
    afterEach(() => {
      onTrouble(() => undefined);
      vi.restoreAllMocks();
    });

    it.each(Object.entries(schema))("moves %s through every step both ways without changing another field", async (name, { label, min, max, step, value }) => {
      render(<Panel />);
      const group = name === "height" || name === "width" ? "Dimensions" : "Appearance";
      const field = within(screen.getByRole("group", { name: group })).getByRole("textbox", { name: label });
      expect(screen.queryByRole("group", { name: "Structure" })).toBeNull();
      const knob = slider(label);
      expect(knob).toHaveValue(String(value));
      const steps = Array.from({ length: (max - min) / step + 1 }, (_, i) => min + step * i);
      for (const direction of [steps, [...steps].reverse()]) {
        fireEvent.pointerDown(knob);
        for (const at of direction) {
          await act(async () => { fireEvent.change(knob, { target: { value: String(at) } }); });
          expect(knob).toHaveValue(String(at));
          expect(field).toHaveValue(String(at));
          expect(seen?.sizes ?? version.sizes).toEqual({ ...sizes, [name]: at });
        }
        await act(async () => { fireEvent.pointerUp(knob); });
        expect(seen?.settled).toBe(true);
        expect(toSave(version)?.sizes).toEqual({ [name]: direction.at(-1) });
      }
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Undo" })); });
      expect(field).toHaveValue(String(max));
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Reset" })); });
      expect(field).toHaveValue(String(value));
      expect(toSave(version)).toBeNull();
    });

    it("ignores an older preview that arrives after the final drawing", async () => {
      let late!: (reply: ReturnType<typeof preview>) => void;
      vi.mocked(api.moving).mockImplementationOnce(() => new Promise((reply) => { late = reply; }));
      render(<Panel />);
      const knob = slider();
      fireEvent.pointerDown(knob);
      fireEvent.change(knob, { target: { value: "185" } });
      fireEvent.change(knob, { target: { value: "220" } });
      await act(async () => { fireEvent.pointerUp(knob); });
      expect(seen).toMatchObject({ settled: true, size_mm: [100, 100, 220] });
      await act(async () => late(preview({ ...sizes, height: 185 })));
      expect(seen).toMatchObject({ settled: true, size_mm: [100, 100, 220] });
      expect(knob).toHaveValue("220");
    });

    it("returns to the last good height on a failed final draw and accepts the next edit", async () => {
      const trouble = vi.fn();
      onTrouble(trouble);
      render(<Panel />);
      const knob = slider();
      fireEvent.pointerDown(knob);
      await act(async () => { fireEvent.change(knob, { target: { value: "210" } }); });
      vi.mocked(api.moving).mockRejectedValueOnce(new Error("Drawing failed"));
      await act(async () => { fireEvent.pointerUp(knob); });
      expect(trouble).toHaveBeenCalledOnce();
      expect(knob).toHaveValue("180");
      expect(toSave(version)).toBeNull();
      fireEvent.pointerDown(knob);
      fireEvent.change(knob, { target: { value: "230" } });
      await act(async () => { fireEvent.pointerUp(knob); });
      expect(seen).toMatchObject({ settled: true, size_mm: [100, 100, 230] });
    });

    it("still draws the final size when only the rough preview failed", async () => {
      vi.mocked(api.moving).mockRejectedValueOnce(new Error("Preview failed"));
      render(<Panel />);
      const knob = slider();
      fireEvent.pointerDown(knob);
      await act(async () => { fireEvent.change(knob, { target: { value: "210" } }); });
      await act(async () => { fireEvent.pointerUp(knob); });
      expect(seen).toMatchObject({ settled: true, size_mm: [100, 100, 210] });
    });
  });

  it("shows the drawing notes only for the saved version they belong to", () => {
    const note = "A corner radius was reduced from 8 mm to 4.99 mm.";
    const { rerender } = render(<Whole {...nothing} version={{ ...nothing.version, notes: [note] }} />);
    expect(screen.getByText(note)).toBeVisible();
    rerender(<Whole {...nothing} version={at(2, { wide: 40, wall: 3 })} />);
    expect(screen.queryByText(note)).toBeNull();
  });

  it("uses declared units even when the labels are in another language", () => {
    const schema = {
      wide: size({ label: "Turns", kind: "length" }),
      wall: size({ label: "Löcher", kind: "count", step: 1 }),
      tilt: size({ label: "傾き", kind: "angle" }),
      ratio: size({ label: "Verhältnis", kind: "ratio" }),
      fraction: size({ label: "Anteil", kind: "percent" }),
    };
    render(<Whole {...nothing} version={{ ...nothing.version, schema }} />);
    expect(screen.getAllByText("mm")).toHaveLength(1);
    expect(screen.getByText("°")).toBeVisible();
    expect(screen.getAllByText("%")).toHaveLength(2);
  });

  describe("a size limited by another", () => {
    const version = at(1, { wide: 40, wall: 12 });
    version.schema.wall = size({ label: "Wall", min: 1, value: 12, max: 24, step: 0.1, max_from: "wide", max_factor: 0.5, max_offset: -0.1 });
    const width = () => screen.getByRole("slider", { name: "Width, slider" });
    const wall = () => screen.getByRole("slider", { name: "Wall, slider" });
    const field = (name: string) => screen.getByRole("textbox", { name });
    const slide = (slider: HTMLElement, value: string) => {
      fireEvent.pointerDown(slider);
      fireEvent.change(slider, { target: { value } });
      fireEvent.pointerUp(slider);
    };
    beforeEach(() => {
      vi.spyOn(api, "moving").mockImplementation(() => new Promise(() => undefined));
      vi.spyOn(api, "unsaved").mockResolvedValue({});
    });
    afterEach(() => vi.restoreAllMocks());

    describe("editing linked sizes together", () => {
      const button = (name: string) => screen.getByRole("button", { name });
      const open = () => fireEvent.click(button("Edit linked sizes"));
      const enter = (name: string, value: string) => fireEvent.change(within(screen.getByRole("dialog")).getByRole("textbox", { name }), { target: { value } });
      beforeEach(() => {
        if (!HTMLDialogElement.prototype.showModal) {
          HTMLDialogElement.prototype.showModal = function () { this.open = true; };
          HTMLDialogElement.prototype.close = function () { this.open = false; };
        }
      });

      it("applies both sides of a square as a single undoable edit without intermediate drawings", async () => {
        const square = at(1, { wide: 20, wall: 20 });
        square.schema = { wide: size({ max_from: "wall" }), wall: size({ label: "Depth", max_from: "wide" }) };
        const Panel = () => {
          const { undo, redo } = useChanges(square);
          return <Whole {...nothing} version={square} unsaved={<><button onClick={undo}>Undo</button><button onClick={redo}>Redo</button></>} />;
        };
        render(<Panel />);
        open();
        enter("Width", "24");
        fireEvent.click(button("Apply"));
        expect(screen.getByRole("alert")).toHaveTextContent("20 mm");
        expect(toSave(square)).toBeNull();
        expect(api.moving).not.toHaveBeenCalled();
        enter("Depth", "24");
        await act(async () => { fireEvent.click(button("Apply")); });
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(toSave(square)?.sizes).toEqual({ wide: 24, wall: 24 });
        expect(api.moving).toHaveBeenCalledOnce();
        expect(api.unsaved).toHaveBeenCalledOnce();
        fireEvent.click(button("Undo"));
        expect(toSave(square)).toBeNull();
        fireEvent.click(button("Redo"));
        expect(toSave(square)?.sizes).toEqual({ wide: 24, wall: 24 });
      });

      it("leaves the prior edit intact after invalid values, cancel or Escape", () => {
        render(<Whole {...nothing} version={version} />);
        slide(width(), "44");
        open();
        for (const value of ["", "100", "abc"]) {
          enter("Width", value);
          fireEvent.click(button("Apply"));
          expect(screen.getByRole("alert")).toBeVisible();
        }
        enter("Width", "44.2");
        fireEvent.click(button("Apply"));
        expect(screen.getByRole("alert")).toHaveTextContent("44 mm");
        fireEvent.click(button("Cancel"));
        expect(field("Width")).toHaveValue("44");
        open();
        enter("Wall", "9");
        fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(toSave(version)?.sizes).toEqual({ wide: 44 });
      });

      it("rejects fractional counts and hides the editor on read-only designs", () => {
        const counts = at(1, { wide: 4, wall: 3 });
        counts.schema = { wide: size({ label: "Slots", kind: "count", min: 1, step: 1 }), wall: size({ label: "Pegs", kind: "count", min: 1, step: 1, max_from: "wide" }) };
        const { rerender } = render(<Whole {...nothing} version={counts} />);
        open();
        enter("Pegs", "2.5");
        fireEvent.click(button("Apply"));
        expect(screen.getByRole("alert")).toHaveTextContent("whole number");
        expect(toSave(counts)).toBeNull();
        rerender(<Whole {...nothing} version={{ ...counts, ours: false }} />);
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(screen.queryByRole("button", { name: "Edit linked sizes" })).toBeNull();
      });
    });

    it("updates the upper limit during a drag, on reset and on undo, within the declared maximum", () => {
      const Panel = () => {
        const changes = useChanges(version);
        return <Whole {...nothing} version={version} unsaved={<><button onClick={changes.reset}>Reset</button><button onClick={changes.undo}>Undo</button></>} />;
      };
      render(<Panel />);
      expect(wall()).toHaveAttribute("max", "19.9");
      expect(field("Wall")).toHaveAccessibleDescription("Up to 19.9 mm for Width 40 mm.");
      fireEvent.pointerDown(width());
      fireEvent.change(width(), { target: { value: "30" } });
      expect(wall()).toHaveAttribute("max", "14.9");
      expect(wall()).toHaveAccessibleDescription("Up to 14.9 mm for Width 30 mm.");
      fireEvent.pointerUp(width());
      slide(width(), "60");
      expect(wall()).toHaveAttribute("max", "24");
      fireEvent.click(screen.getByText("Undo"));
      expect(wall()).toHaveAttribute("max", "14.9");
      fireEvent.click(screen.getByText("Reset"));
      expect(wall()).toHaveAttribute("max", "19.9");
      expect(field("Wall")).toHaveValue("12");
    });

    it("explains a blocked change without moving a different slider or sending an invalid drawing", () => {
      render(<Whole {...nothing} version={version} />);
      slide(width(), "20");
      expect(screen.getByRole("alert")).toHaveTextContent("For Width 20 mm, reduce Wall to 9.9 mm or less.");
      expect(width()).toHaveAccessibleDescription(/reduce Wall/);
      expect(field("Width")).toHaveValue("40");
      expect(field("Wall")).toHaveValue("12");
      slide(wall(), "9");
      slide(width(), "20");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(field("Width")).toHaveValue("20");
      expect(field("Wall")).toHaveValue("9");
      expect(vi.mocked(api.moving).mock.calls.map((call) => call[2])).not.toContainEqual({ wide: 20, wall: 12 });
    });

    it("forgets a rejected width once the wall has been reduced", () => {
      render(<Whole {...nothing} version={version} />);
      slide(width(), "20");
      expect(screen.getByRole("alert")).toHaveTextContent(/reduce Wall/);
      slide(wall(), "9");
      expect(screen.queryByRole("alert")).toBeNull();
      slide(wall(), "14");
      expect(field("Width")).toHaveValue("40");
      expect(screen.queryByRole("alert")).toBeNull();
    });

    it("refuses typed or double-clicked values above the limit and keeps the last valid edit", () => {
      render(<Whole {...nothing} version={version} />);
      slide(wall(), "9");
      slide(width(), "20");
      fireEvent.change(field("Wall"), { target: { value: "11" } });
      expect(field("Wall")).toHaveAttribute("aria-invalid", "true");
      expect(field("Wall")).toHaveAccessibleDescription(/9.9 mm/);
      fireEvent.keyDown(field("Wall"), { key: "Enter" });
      expect(field("Wall")).toHaveValue("9");
      fireEvent.doubleClick(screen.getByText("Wall"));
      expect(field("Wall")).toHaveValue("9");
      expect(screen.getByRole("alert")).toHaveTextContent(/9.9 mm/);
    });

    it("asks to increase the source when even the smallest size would not fit", () => {
      const schema = { ...version.schema, wall: { ...version.schema.wall!, min: 10 } };
      render(<Whole {...nothing} version={{ ...version, schema }} />);
      slide(width(), "20");
      expect(screen.getByRole("alert")).toHaveTextContent("Increase Width. No Wall fits at Width 20 mm.");
      expect(field("Width")).toHaveValue("40");
      expect(field("Wall")).toHaveValue("12");
    });

    it("skips an invalid warm preview when the field gets focus", () => {
      render(<Whole {...nothing} version={{ ...version, sizes: { wide: 40, wall: 19.9 } }} />);
      fireEvent.focus(field("Wall"));
      expect(api.moving).toHaveBeenCalledOnce();
      expect(vi.mocked(api.moving).mock.calls[0]?.[2]).toEqual({ wide: 46, wall: 19.9 });
    });

    it("accepts the displayed limit even when it falls between two steps", () => {
      const schema = { ...version.schema, wall: { ...version.schema.wall!, step: 1 } };
      render(<Whole {...nothing} version={{ ...version, schema }} />);
      fireEvent.change(field("Wall"), { target: { value: "19.9" } });
      fireEvent.keyDown(field("Wall"), { key: "Enter" });
      expect(field("Wall")).toHaveValue("19.9");
      expect(screen.queryByRole("alert")).toBeNull();
    });

    it("does not turn a decimal rounding error into an impossible adjustment", () => {
      const schema = {
        wide: size({ min: 1, value: 4, step: 1 }),
        wall: size({ label: "Wall", min: 0.1, value: 0.9, step: 0.1, max_from: "wide", max_factor: 0.3 }),
      };
      render(<Whole {...nothing} version={{ ...version, schema, sizes: { wide: 4, wall: 0.9 } }} />);
      slide(width(), "3");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(field("Wall")).toHaveValue("0.9");
      expect(wall()).toHaveAttribute("max", "0.9");
    });

    it("hides the saved slice while changing a count and restores it and the linked slider on reset", () => {
      const schema = {
        slots: size({ label: "Slots", kind: "count", min: 1, value: 4, step: 1 }),
        pegs: size({ label: "Pegs", kind: "count", min: 1, value: 1, step: 1, max_from: "slots" }),
      };
      const tray = { ...version, schema, sizes: { slots: 4, pegs: 1 } };
      const Panel = () => {
        const changes = useChanges(tray);
        return <Whole {...nothing} version={tray} sliceReview="Review slice" unsaved={changes.unsaved && <button onClick={changes.reset}>Reset</button>} />;
      };
      render(<Panel />);
      const slots = screen.getByRole("slider", { name: "Slots, slider" });
      const pegs = screen.getByRole("slider", { name: "Pegs, slider" });
      expect(screen.getByText("Review slice")).toBeVisible();
      fireEvent.pointerDown(slots);
      fireEvent.change(slots, { target: { value: "1" } });
      expect(screen.queryByText("Review slice")).toBeNull();
      expect(pegs).toBeDisabled();
      expect(pegs).toHaveAccessibleDescription("Up to 1 for Slots 1.");
      fireEvent.pointerUp(slots);
      expect(screen.queryByText("Review slice")).toBeNull();
      fireEvent.click(screen.getByText("Reset"));
      expect(screen.getByText("Review slice")).toBeVisible();
      expect(pegs).toBeEnabled();
      expect(pegs).toHaveAttribute("max", "4");
    });

    it("rounds count limits down without losing a whole step to decimal noise", () => {
      const schema = {
        wide: size({ label: "Slots", kind: "count", value: 50, step: 1 }),
        wall: size({ label: "Pegs", kind: "count", min: 1, value: 8, step: 1, max_from: "wide", max_factor: 0.58 }),
      };
      render(<Whole {...nothing} version={{ ...version, schema, sizes: { wide: 50, wall: 8 } }} />);
      const pegs = screen.getByRole("slider", { name: "Pegs, slider" });
      expect(pegs).toHaveAccessibleDescription("Up to 29 for Slots 50.");
      slide(screen.getByRole("slider", { name: "Slots, slider" }), "49");
      expect(pegs).toHaveAttribute("max", "28");
    });
  });

  it("rests while an AI is at it, says so, and leaves the code to read", async () => {
    const { rerender } = render(<Whole {...nothing} rests="Your AI is changing it" />);
    expect(screen.getByText("Your AI is changing it")).toBeVisible();
    for (const one of [...screen.getAllByRole("slider"), ...screen.getAllByRole("textbox"), screen.getByRole("button", { name: "Print" })]) expect(one).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "View code" }));
    expect(does.onProgram).toHaveBeenCalledOnce();
    rerender(<Whole {...nothing} />);
    expect(screen.getAllByRole("slider")[0]).toBeEnabled();
  });

  it("lights up the sizes that somebody else changed, and no others", () => {
    const { container, rerender } = render(<Whole {...nothing} />);
    expect(lit(container)).toEqual([]);
    rerender(<Whole {...nothing} version={at(2, { wide: 40, wall: 3 })} />);
    expect(lit(container)).toEqual(["Wall"]);
    rerender(<Whole {...nothing} version={at(1, { wide: 60, wall: 1 }, "another-2")} />);
    expect(lit(container)).toEqual([]);
  });

  it("does not light up what one moved oneself", () => {
    const made = at(2, { wide: 50, wall: 2 });
    const { container, rerender } = render(<Whole {...nothing} />);
    saved(nothing.version, made);
    rerender(<Whole {...nothing} version={made} />);
    expect(lit(container)).toEqual([]);
  });

  it("offers Reset and Save while something is changed, and only then", async () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => undefined)));
    const onSave = vi.fn();
    const Panel = ({ saving = false }: { saving?: boolean }) => <Whole {...nothing} saving={saving} unsaved={<Unsaved changes={useChanges(nothing.version)} saving={saving} onSave={onSave} />} />;
    const { rerender } = render(<Panel />);
    const slider = () => screen.getByRole("slider", { name: "Width, slider" });
    const slide = (to: string) => {
      fireEvent.pointerDown(slider());
      fireEvent.change(slider(), { target: { value: to } });
      fireEvent.pointerUp(slider());
    };
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    slide("50");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSave).toHaveBeenCalledOnce();
    rerender(<Panel saving />);
    for (const one of [screen.getByRole("button", { name: "Save" }), screen.getByRole("button", { name: "Reset" }), slider()]) expect(one).toBeDisabled();
    rerender(<Panel />);
    slide("40"); // back by hand: there is nothing to save any more
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    slide("60");
    await userEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(slider()).toHaveValue("40");
    expect(screen.queryByRole("button", { name: "Reset" })).toBeNull();
    vi.unstubAllGlobals();
  });

  it("says that the hosted numbers are old once the shape is another one, and measures that when one wants it", async () => {
    act(() => setHosted(true));
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => undefined)));
    const onChecking = vi.fn();
    render(<Adjust {...nothing} checks={rows} checking={1} onChecking={onChecking} />);
    expect(screen.queryByRole("button", { name: "Measure it with these sizes" })).toBeNull();
    fireEvent.change(screen.getAllByRole("slider")[0]!, { target: { value: "50" } });
    await userEvent.click(screen.getByRole("button", { name: "Measure it with these sizes" }));
    expect(onChecking).toHaveBeenCalledWith(true);
    vi.unstubAllGlobals();
  });

  it("asks the app to open Print on this computer", async () => {
    const onChecking = vi.fn();
    render(<Adjust {...nothing} checks={rows} checking={0} onChecking={onChecking} />);
    await userEvent.click(screen.getByRole("button", { name: "Print" }));
    expect(onChecking).toHaveBeenCalledExactlyOnceWith(true);
  });

  it("shows all hosted checks in Adjust and measures each new version", async () => {
    act(() => setHosted(true));
    const { rerender } = render(<Whole {...nothing} />);
    await userEvent.click(screen.getByRole("button", { name: "Will it print?" }));
    expect(does.onCheck).toHaveBeenCalledOnce();
    rerender(<Whole {...nothing} checks={rows} />);
    expect(screen.getByText("One thing to look at")).toBeVisible();
    expect(screen.getByText("None of its 36 edges is open.")).toBeVisible();
    expect(screen.getByText(/Wall thickness and strength are not measured/)).toBeVisible();
    await userEvent.click(within(screen.getByText("Prints without supports").closest("li")!).getByRole("button", { name: "Ask for it" }));
    expect(does.onFix).toHaveBeenCalledWith(expect.stringContaining("2.1 cm² hang in the air"));
    rerender(<Whole {...nothing} version={at(2, { wide: 50, wall: 2 })} checks={null} />);
    expect(does.onCheck).toHaveBeenCalledTimes(2);
    expect(screen.getByText("None of its 36 edges is open.")).toBeVisible(); // until the new ones come
    await userEvent.click(screen.getByRole("button", { name: "Will it print?" }));
    expect(screen.queryByText("None of its 36 edges is open.")).toBeNull();
  });
});
