import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ComponentProps } from "react";
import type { CheckRow, Size, Version } from "../api/types";
import { FIRST, lithophanes } from "../lithophanes/api";
import { forget, saved, useChanges } from "../live/live";
import { Unsaved } from "../live/Unsaved";
import { Adjust } from "./Adjust";
import { digits, SizeSlider } from "./SizeSlider";
import { TextSize } from "./TextSize";

const size = (more: Partial<Size> = {}) => ({ value: 40, min: 20, max: 80, step: 0.5, label: "Width", ...more }) as Size & { value: number };

describe("a size", () => {
  const onDone = vi.fn();
  const One = ({ of = size(), at = 40 }: { of?: ReturnType<typeof size>; at?: number }) => {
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
  afterEach(() => forget());

  it("shows a choice with nothing but None to offer only once it has more: the sides of a lamp come with the lamp", () => {
    const pick = (label: string, choices: string[], more: Partial<Size> = {}) => ({ value: 0, min: 0, max: choices.length - 1, step: 1, label, choices, picks: true, ...more }) as Size;
    const schema = { lamp: pick("Lamp", ["None", "Curved lamp"]), left: pick("Left side", ["None", "Pens"], { only: { "1": { lamp: [1] } } }) };
    const { rerender } = render(<Whole {...nothing} version={{ ...nothing.version, schema, sizes: { lamp: 0, left: 0 } }} />);
    expect(screen.getByRole("radiogroup", { name: "Lamp" })).toBeVisible();
    expect(screen.queryByRole("radiogroup", { name: "Left side" })).toBeNull();
    rerender(<Whole {...nothing} version={{ ...nothing.version, number: 2, schema, sizes: { lamp: 1, left: 0 } }} />);
    expect(within(screen.getByRole("radiogroup", { name: "Left side" })).getByRole("radio", { name: "Pens" })).toBeVisible();
  });

  it("shows a name only while a phone stand stands on either side, and keeps its words while it is hidden", () => {
    const pick = (label: string, choices: string[]) => ({ value: 0, min: 0, max: choices.length - 1, step: 1, label, choices, picks: true }) as Size;
    const name = { value: "Zoob", min: 0, max: 0, step: 0, label: "Name on the phone stand", text: true, longest: 40, shown_with: [{ left: [2] }, { right: [2] }] } as unknown as Size;
    const schema = { left: pick("Left side", ["None", "Pens", "Phone"]), right: pick("Right side", ["None", "Pens", "Phone"]), name };
    const at = (left: number, right: number, number: number) => <Whole {...nothing} version={{ ...nothing.version, number, schema, sizes: { left, right, name: "Zoob" } }} />;
    const { rerender } = render(at(0, 1, 1));
    expect(screen.queryByRole("textbox", { name: "Name on the phone stand" })).toBeNull();
    rerender(at(0, 2, 2));
    expect(screen.getByRole("textbox", { name: "Name on the phone stand" })).toHaveValue("Zoob");
    rerender(at(2, 0, 3));
    expect(screen.getByRole("textbox", { name: "Name on the phone stand" })).toBeVisible();
    rerender(at(1, 1, 4));
    expect(screen.queryByRole("textbox", { name: "Name on the phone stand" })).toBeNull();
  });

  it("has My lithophanes for a photo, and no field of words", async () => {
    vi.spyOn(lithophanes, "of").mockResolvedValue({ lithophanes: [] });
    const photo = { value: "", label: "Photo", text: true, longest: 12, picks: true, lithophane: "Panel" } as unknown as Size;
    render(<Whole {...nothing} version={{ ...nothing.version, schema: { ...nothing.version.schema, photo } }} />);
    expect(screen.queryByRole("textbox", { name: "Photo" })).toBeNull();
    expect(await screen.findByRole("radiogroup", { name: "Choose lithophane" })).toBeVisible();
    expect(lithophanes.of).toHaveBeenCalledWith({ design: "tray-1", number: 1, photo: "photo" });
    vi.restoreAllMocks();
  });

  it("puts the lithophane first, with the choice of its size, and choosing one made at another size sets that size too", async () => {
    const fetched = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(() => new Promise<Response>(() => undefined));
    vi.stubGlobal("fetch", fetched);
    vi.spyOn(lithophanes, "of").mockResolvedValue({ lithophanes: [{ id: "aaaaaaaaaaaa", name: "Grandma", made_at: "", geometry: {}, framing: FIRST, fits: true, says: "", size: 1 }] });
    const lamp: Version = {
      ...nothing.version,
      sizes: { wide: 40, size: 0, photo: "" },
      schema: {
        wide: size(),
        size: { value: 0, min: 0, max: 1, step: 1, label: "Size", choices: ["Small", "Medium"] },
        photo: { value: "", min: 0, max: 0, step: 0, label: "Photo", text: true, longest: 12, picks: true, lithophane: "Lithophane", sized_by: "size" },
      },
    };
    render(<Whole {...nothing} version={lamp} />);
    const section = await screen.findByRole("group", { name: "Photo" });
    expect(within(section).getByRole("button", { name: "Medium" })).toBeVisible(); // its size stands with it
    expect(section.compareDocumentPosition(screen.getByRole("textbox", { name: "Width" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy(); // and comes first
    await userEvent.click(within(section).getByRole("radio", { name: "Grandma" }));
    const unsaved = fetched.mock.calls.find(([path]) => path === "/api/unsaved");
    expect(JSON.parse(String(unsaved?.[1]?.body)).sizes).toMatchObject({ size: 1, photo: "aaaaaaaaaaaa" });
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("rests while an AI is at it, says so, and leaves the code to read", async () => {
    const { rerender } = render(<Whole {...nothing} rests="Your AI is changing it" />);
    expect(screen.getByText("Your AI is changing it")).toBeVisible();
    for (const one of [...screen.getAllByRole("slider"), ...screen.getAllByRole("textbox"), screen.getByRole("button", { name: "Will it print?" })]) expect(one).toBeDisabled();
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
    const slide = (to: string) => {
      const slider = screen.getAllByRole("slider")[0]!;
      fireEvent.pointerDown(slider);
      fireEvent.change(slider, { target: { value: to } });
      fireEvent.pointerUp(slider);
    };
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    slide("50");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onSave).toHaveBeenCalledOnce();
    rerender(<Panel saving />);
    for (const one of [screen.getByRole("button", { name: "Save" }), screen.getByRole("button", { name: "Reset" }), screen.getAllByRole("slider")[0]!]) expect(one).toBeDisabled();
    rerender(<Panel />);
    slide("40"); // back by hand: there is nothing to save any more
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    slide("60");
    await userEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(screen.getAllByRole("slider")[0]).toHaveValue("40");
    expect(screen.queryByRole("button", { name: "Reset" })).toBeNull();
    vi.unstubAllGlobals();
  });

  it("says that the numbers are old once the shape is another one, and measures that when one wants it", async () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => undefined)));
    const onChecking = vi.fn();
    render(<Adjust {...nothing} checks={rows} checking={1} onChecking={onChecking} />);
    expect(screen.queryByRole("button", { name: "Measure it with these sizes" })).toBeNull();
    fireEvent.change(screen.getAllByRole("slider")[0]!, { target: { value: "50" } });
    await userEvent.click(screen.getByRole("button", { name: "Measure it with these sizes" }));
    expect(onChecking).toHaveBeenCalledWith(true);
    vi.unstubAllGlobals();
  });

  it("shows all that was measured, the good as well, and measures each new version", async () => {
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

describe("words", () => {
  const onWrite = vi.fn();
  beforeEach(() => onWrite.mockClear());
  const field = () => screen.getByRole<HTMLInputElement>("textbox", { name: "Name on the stand" });

  it("are drawn when Enter is pressed or the field is left, and not with each letter", async () => {
    render(<TextSize label="Name on the stand" value="Ada" longest={12} onWrite={onWrite} />);
    expect(field().maxLength).toBe(12);
    await userEvent.clear(field());
    await userEvent.type(field(), "Grace");
    expect(onWrite).not.toHaveBeenCalled();
    await userEvent.keyboard("{Enter}");
    expect(onWrite).toHaveBeenCalledExactlyOnceWith("Grace");
    await userEvent.type(field(), " Hopper");
    fireEvent.blur(field());
    expect(onWrite).toHaveBeenLastCalledWith("Ada Hopper"); // the version still says Ada, until the drawing comes
  });

  it("go back with Escape, and the same words draw nothing", async () => {
    render(<TextSize label="Name on the stand" value="Ada" longest={12} onWrite={onWrite} />);
    await userEvent.type(field(), "x{Escape}");
    expect(field().value).toBe("Ada");
    fireEvent.blur(field());
    expect(onWrite).not.toHaveBeenCalled();
  });
});
