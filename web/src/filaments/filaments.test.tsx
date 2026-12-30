import { fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { api } from "../api/client";
import type { Design, Filament } from "../api/types";
import { colourOf, mainOf, paint, partsOf } from "../lib/colours";
import { heard, type Now } from "../state";
import { Colour } from "./Colour";
import { sample } from "./look";
import { defaultFilamentBrand, FilamentBrandPreference } from "./FilamentBrand";
import { useColours } from "./useColours";

const one = (maker: string, line: string, name: string, hex: string, more: Partial<Filament> = {}): Filament => ({ id: `${maker}/${line}/${name}`.toLowerCase(), maker, line, name, hexes: [hex], finish: "", material: "PLA", nozzle: [220], bed: [60], ...more });
const grass = one("Numakers", "PLA+", "Grass Green", "#61993b", { nozzle: [200, 230], bed: [40, 60] });

it("keeps the workshop preference separate from design colours", async () => {
  const catalogue = vi.spyOn(api, "filaments").mockResolvedValue({
    on: true, makers: [{ name: "Bambu Lab", lines: [] }, { name: "Numakers", lines: [] }], mine: [], sources: [],
  });
  try {
    render(<FilamentBrandPreference />);
    const preference = screen.getByRole("button", { name: "Default filament brand" });
    await waitFor(() => expect(preference).toHaveTextContent("Bambu Lab"));
    await userEvent.click(preference);
    await userEvent.click(screen.getByRole("button", { name: "Numakers" }));
    expect(preference).toHaveTextContent("Numakers");
    expect(defaultFilamentBrand()).toBe("Numakers");
  } finally {
    catalogue.mockRestore();
    localStorage.removeItem("open-maker.default-filament-brand");
  }
});

it("draws a sample for every finish and for several colours", () => {
  const finishes: Filament["finish"][] = ["", "matte", "silk", "glossy", "clear", "glitter", "marble", "glow"];
  for (const finish of finishes) expect(sample({ hexes: ["#61993b"], finish })).toContain("#61993b");
  expect(sample({ hexes: ["#000000", "#a34342"], finish: "" })).toBe("linear-gradient(135deg, #000000, #a34342)");
});

it("shows the design in the filament that the AI chose", () => {
  const design = { id: "label-1", title: "Label", made_at: "", shown: 1, versions: [], filament: grass };
  const before: Now = { health: null, design: { ...design, filament: undefined }, version: null, talk: [], working: true, drawing: false, settling: false, checks: null, permission: null, trouble: null };
  expect(heard(before, { kind: "filament", design }).design?.filament).toBe(grass);
});

describe("the colour of a design", () => {
  const lemon: Design = { id: "lemon-1", title: "Lemon", made_at: "", shown: 1, versions: [], filament: one("Numakers", "PLA+", "Bahama Yellow", "#ffcc33") };
  const nothing = { rests: false, onPaint: vi.fn(), onPicking: vi.fn() };

  it("is said by its name, and none of the eight is ringed", () => {
    render(<Colour filament={lemon.filament} hex="#ffcc33" {...nothing} />);
    expect(screen.getByText(/Bahama Yellow/)).toBeVisible();
    expect(screen.getAllByRole("radio")).toHaveLength(8);
    expect(screen.queryByRole("radio", { checked: true })).toBeNull();
  });

  it("is one of the eight when somebody presses it", async () => {
    render(<Colour filament={undefined} hex="#c0392b" {...nothing} />);
    expect(screen.getByRole("radio", { name: "Red" })).toBeChecked();
    expect(screen.getByRole("button", { name: "More colours" })).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(screen.getByRole("radio", { name: "Olive" }));
    expect(nothing.onPaint).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: "", name: "Olive", hexes: ["#6b6a3c"] }));
  });

  it("opens the design picker for a part and stays open while comparing colours", async () => {
    const onPaint = vi.fn();
    render(<Colour part="Lid" filament={lemon.filament} hex="#ffcc33" rests={false} onPaint={onPaint} />);
    expect(screen.getByRole("group", { name: "Colour of Lid" })).toBeVisible();
    expect(screen.queryByText(/Numakers|PLA|SpoolmanDB/)).toBeNull();
    const opener = screen.getByRole("button", { name: "More colours" });
    await userEvent.click(opener);
    const picker = screen.getByRole("dialog", { name: "Colour of Lid" });
    expect(within(picker).getAllByRole("radio")).toHaveLength(32);
    await userEvent.click(within(picker).getByRole("radio", { name: "Blue" }));
    expect(onPaint).toHaveBeenCalledWith({ id: "", maker: "", name: "Blue", hexes: [expect.stringMatching(/^#/)], material: "", line: "", finish: "" });
    expect(picker).toBeVisible();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("previews a custom hue and commits once per gesture, with outside dismissal", async () => {
    const onPaint = vi.fn();
    const onPreview = vi.fn();
    render(<Colour filament={undefined} hex="#ff0000" rests={false} onPaint={onPaint} onPreview={onPreview} />);
    await userEvent.click(screen.getByRole("button", { name: "More colours" }));
    const picker = within(screen.getByRole("dialog", { name: "Design colour" }));
    expect(picker.getByRole("slider", { name: "Strength and lightness" })).toBeVisible();
    const hue = picker.getByRole("slider", { name: "Hue" });
    fireEvent.change(hue, { target: { value: "120" } });
    fireEvent.change(hue, { target: { value: "240" } });
    expect(onPreview).toHaveBeenCalledWith("#0000ff");
    expect(onPaint).not.toHaveBeenCalled();
    fireEvent.pointerUp(hue);
    expect(onPaint).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ hexes: ["#0000ff"], material: "" }));
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("rests while an AI is at it, like everything in Adjust", () => {
    render(<Colour filament={lemon.filament} hex="#ffcc33" {...nothing} rests />);
    for (const each of [...screen.getAllByRole("radio"), screen.getByRole("button", { name: "More colours" })]) expect(each).toBeDisabled();
  });

  it("goes into the small pictures too, of this design and of all others in the list", async () => {
    paint("old-1", "#c0392b"); // from before there were filaments: its file says nothing
    const { result } = renderHook(() => useColours(lemon, [{ id: "lemon-1", colour: "#000000" }, { id: "whale-1", colour: "#536c8b" }, { id: "old-1" }]));
    expect(result.current).toMatchObject(lemon.filament!);
    await waitFor(() => expect([colourOf("lemon-1"), colourOf("whale-1"), colourOf("old-1")]).toEqual(["#ffcc33", "#536c8b", "#c0392b"]));
    expect(renderHook(() => useColours({ ...lemon, id: "old-1", filament: undefined }, null)).result.current.hexes).toEqual(["#c0392b"]);
  });

  it("is a different one for each part that has its own, also in the small pictures", async () => {
    const dressed = { Star: one("Numakers", "PLA+", "Bahama Yellow", "#ffcc33"), Ball: one("", "", "Red", "#c0392b") };
    const { result } = renderHook(() => useColours({ ...lemon, id: "tree-1", dressed }, [{ id: "cat-1", colour: "#e98b2d", dressed: { Hat: "#c0392b" } }], [{ name: "Tree" }, { name: "Star" }]));
    expect(result.current.parts).toBe(dressed);
    expect(renderHook(() => useColours({ ...lemon, id: "tree-1", dressed }, null, [{ name: "Trunk" }])).result.current.parts).toBeUndefined();
    await waitFor(() => expect(colourOf("tree-1")).toBe("#ffcc33\nBall\t#c0392b\nStar\t#ffcc33"));
    expect([mainOf(colourOf("cat-1")), ...partsOf(colourOf("cat-1"))]).toEqual(["#e98b2d", ["Hat", "#c0392b"]]);
  });

  it("of all parts can be chosen again when some have their own, also the one that it has", async () => {
    render(<Colour filament={lemon.filament} hex="#ffcc33" paintsAll {...nothing} />);
    expect(screen.getByRole("group", { name: "Colour for all parts" })).toBeVisible();
    expect(screen.queryByText(/Bahama Yellow/)).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: "Red" }));
    expect(nothing.onPaint).toHaveBeenLastCalledWith(expect.objectContaining({ hexes: ["#c0392b"] }));
  });
});
