import { render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { api } from "../api/client";
import type { Design, Filament, Filaments } from "../api/types";
import { colourOf, mainOf, paint, partsOf } from "../lib/colours";
import { heard, type Now } from "../state";
import { Colour } from "./Colour";
import { sample } from "./look";
import { FilamentBrandPreference } from "./FilamentBrand";
import { MoreColours } from "./MoreColours";
import { useColours } from "./useColours";
import { nameOf, valuesOf } from "./words";

const one = (maker: string, line: string, name: string, hex: string, more: Partial<Filament> = {}): Filament => ({ id: `${maker}/${line}/${name}`.toLowerCase(), maker, line, name, hexes: [hex], finish: "", material: "PLA", nozzle: [220], bed: [60], ...more });
const white = one("Bambu Lab", "PLA Basic", "Jade White", "#ffffff");
const red = one("Bambu Lab", "PLA Basic", "Red", "#c12e1f");
const tan = one("Bambu Lab", "PLA Matte", "Desert Tan", "#e8dbb7", { finish: "matte" });
const grass = one("Numakers", "PLA+", "Grass Green", "#61993b", { nozzle: [200, 230], bed: [40, 60] });
const every = [white, red, tan, grass];

let mine: Filament[];
beforeEach(() => {
  mine = [];
  const all = (): Filaments => ({
    on: true,
    makers: [{ name: "Bambu Lab", lines: [{ line: "PLA Basic", colours: 2 }, { line: "PLA Matte", colours: 1 }] }, { name: "Numakers", lines: [{ line: "PLA+", colours: 1 }] }, { name: "Sunlu", lines: [{ line: "PETG", colours: 0 }] }],
    mine,
    sources: [{ name: "SpoolmanDB", by: "Donkie", link: "https://example.com/a" }, { name: "Open Filament Database", by: "SimplyPrint", link: "https://example.com/b" }],
  });
  vi.spyOn(api, "filaments").mockImplementation(() => Promise.resolve(all()));
  vi.spyOn(api, "findFilaments").mockImplementation((what) => {
    const found = every.filter((one) => (what.words ? what.words.split(" ").every((word) => nameOf(one).toLowerCase().includes(word)) : one.maker === what.maker && (what.material ? one.material === what.material : one.line === what.line)));
    const lines = [...new Set(found.map(({ maker, line }) => `${maker}|${line}`))];
    return Promise.resolve({ groups: lines.map((both) => ({ maker: both.split("|")[0]!, line: both.split("|")[1]!, colours: found.filter(({ maker, line }) => `${maker}|${line}` === both) })), more: 0, exact: found.length > 0 });
  });
  vi.spyOn(api, "myFilament").mockImplementation((id, yes) => {
    mine = yes ? [...mine, every.find((one) => one.id === id)!] : mine.filter((one) => one.id !== id);
    return Promise.resolve({ mine });
  });
});
afterEach(() => vi.restoreAllMocks());

const onChoose = vi.fn();
function Page({ from = null }: { from?: Filament | null }) {
  const [chosen, setChosen] = useState(from);
  return <section className="adjust"><MoreColours chosen={chosen} onChoose={(one) => { onChoose(one); setChosen(one); }} /><button type="button">Elsewhere</button></section>;
}
const open = async (from: Filament | null = null) => {
  onChoose.mockClear();
  render(<Page from={from} />);
  await userEvent.click(screen.getByRole("button", { name: "More colours" }));
  await screen.findAllByRole("radio");
  return screen.getByRole("dialog", { name: "More colours" });
};

describe("more colours", () => {
  it("uses one brand dropdown, starting with Bambu Lab unless the user selects another brand", async () => {
    const card = await open();
    expect(within(card).getByRole("button", { name: "Filament brand" })).toHaveTextContent("Bambu Lab");
    expect(within(card).getByRole("radiogroup", { name: "Bambu Lab, PLA Basic" })).toBeVisible();
    await userEvent.click(within(card).getByRole("button", { name: "Filament brand" }));
    await userEvent.click(within(card).getByRole("button", { name: "Numakers" }));
    await userEvent.click(await within(card).findByRole("radio", { name: "Grass Green" }));
    expect(onChoose).toHaveBeenCalledExactlyOnceWith(grass);
    expect(card).toHaveTextContent("nozzle 200–230 °C, bed 40–60 °C");
    expect(document.querySelector(".more-colours")).toHaveTextContent("Grass Green, Numakers PLA+");
  });

  it("keeps the active line when the current brand is chosen again", async () => {
    const card = await open(tan);
    const brand = within(card).getByRole("button", { name: "Filament brand" });
    await userEvent.click(brand);
    await userEvent.click(within(card).getByRole("button", { name: "Bambu Lab", pressed: true }));
    expect(brand).toHaveFocus();
    expect(within(card).getByRole("button", { name: "Material" })).toHaveTextContent("PLA Matte");
    expect(within(card).getByRole("radio", { name: "Desert Tan, matte" })).toBeChecked();
    expect(onChoose).not.toHaveBeenCalled();
  });

  it("keeps colour counts in the material menu and closes only the top menu with Escape", async () => {
    const card = await open();
    const material = within(card).getByRole("button", { name: "Material" });
    await userEvent.click(material);
    expect(within(card).getByRole("button", { name: "PLA Basic", pressed: true })).toHaveTextContent("2 colours");
    expect(within(card).getByRole("button", { name: "PLA Matte" })).toHaveTextContent("one colour");
    await userEvent.keyboard("{Escape}");
    expect(material).toHaveFocus();
    expect(material).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(material);
    await userEvent.click(within(card).getByRole("button", { name: "PLA Matte" }));
    expect(material).toHaveTextContent("PLA Matte");
    expect(await within(card).findByRole("radio", { name: "Desert Tan, matte" })).toBeVisible();
  });

  it("remembers the workshop brand while leaving the chosen filament alone", async () => {
    onChoose.mockClear();
    render(<><FilamentBrandPreference /><Page /></>);
    const preference = screen.getByRole("button", { name: "Default filament brand" });
    await waitFor(() => expect(preference).toHaveTextContent("Bambu Lab"));
    await userEvent.click(preference);
    await userEvent.click(screen.getByRole("button", { name: "Numakers" }));
    expect(preference).toHaveTextContent("Numakers");
    await userEvent.click(screen.getByRole("button", { name: "More colours" }));
    const card = screen.getByRole("dialog", { name: "More colours" });
    await within(card).findByRole("radio", { name: "Grass Green" });
    expect(within(card).getByRole("button", { name: "Filament brand" })).toHaveTextContent("Numakers");
    expect(onChoose).not.toHaveBeenCalled();
    localStorage.removeItem("open-maker.default-filament-brand");
  });

  it("says once that a screen is no plastic, and names where the colours come from", async () => {
    const card = await open();
    expect(within(card).getAllByText(/never quite the same/)).toHaveLength(1);
    expect(within(card).getByRole("link", { name: "SpoolmanDB" })).toHaveAttribute("data-hint", "By Donkie");
    expect(within(card).getByRole("link", { name: "Open Filament Database" })).toBeVisible();
  });

  it("opens where the chosen one is, and finds others by words", async () => {
    const card = await open(tan);
    expect(within(card).getByRole("radio", { name: "Desert Tan, matte" })).toBeChecked();
    await userEvent.type(within(card).getByRole("searchbox"), "grass green");
    expect(await within(card).findByRole("radio", { name: "Grass Green" })).toBeVisible();
    expect(within(card).getByText("Numakers · PLA+")).toBeVisible();
    await userEvent.type(within(card).getByRole("searchbox"), " xyzzy");
    expect(await within(card).findByText(/No filament has these words/)).toBeVisible();
  });

  it("can be used without a mouse, and gives the focus back", async () => {
    const card = await open();
    expect(within(card).getByRole("searchbox")).toHaveFocus();
    const samples = within(card).getAllByRole("radio");
    expect(samples.filter((one) => one.tabIndex === 0)).toHaveLength(1);
    samples[0]!.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(within(card).getByRole("radio", { name: "Red" })).toHaveFocus();
    expect(onChoose).not.toHaveBeenCalled();
    await userEvent.keyboard("{Enter}");
    expect(onChoose).toHaveBeenCalledExactlyOnceWith(red);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("button", { name: "More colours" })).toHaveFocus();
  });

  it("keeps what one owns, and begins with it the next time", async () => {
    const card = await open(grass);
    await userEvent.click(within(card).getByRole("button", { name: "Put it into My filaments" }));
    expect(api.myFilament).toHaveBeenCalledExactlyOnceWith(grass.id, true);
    await userEvent.click(within(card).getByRole("button", { name: "Filament brand" }));
    expect(await within(card).findByRole("button", { name: "My filaments" })).toBeVisible();
    expect(within(card).getByRole("button", { name: "Take it out of My filaments" })).toHaveAttribute("aria-pressed", "true");
  });

  it("offers favourite filaments in the brand dropdown", async () => {
    mine = [grass];
    const card = await open();
    await userEvent.click(within(card).getByRole("button", { name: "Filament brand" }));
    await userEvent.click(within(card).getByRole("button", { name: "My filaments" }));
    expect(await within(card).findByRole("radio", { name: "Numakers · PLA+ · Grass Green" })).toBeVisible();
  });

  it("goes when somebody presses anywhere else, but not when they turn the design", async () => {
    await open();
    const canvas = document.body.appendChild(Object.assign(document.createElement("canvas"), { className: "canvas" }));
    await userEvent.click(canvas);
    expect(screen.getByRole("dialog")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Elsewhere" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    canvas.remove();
  });
});

it("still shows a filament that the list has no more", async () => {
  const gone = one("Bambu Lab", "PLA Old", "Lost Blue", "#0000ff");
  const card = await open(gone);
  expect(document.querySelector(".more-colours")).toHaveTextContent("Lost Blue, Bambu Lab PLA Old");
  expect(within(card).getByRole("button", { name: "Filament brand" })).toHaveTextContent("Bambu Lab");
});

it("says what is known and what isn't", () => {
  expect(valuesOf(tan)).toBe("matte, nozzle 220 °C, bed 60 °C");
  expect(valuesOf({ id: "", maker: "", line: "", name: "Teal", hexes: ["#7fb8ad"], finish: "", material: "" })).toBe("No temperatures in the data");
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
    render(<Colour filament={lemon.filament} hex="#ffcc33" filaments {...nothing} />);
    expect(screen.getByText(/Bahama Yellow/)).toBeVisible();
    expect(screen.getAllByRole("radio")).toHaveLength(8);
    expect(screen.queryByRole("radio", { checked: true })).toBeNull();
  });

  it("is one of the eight when somebody presses it", async () => {
    render(<Colour filament={undefined} hex="#c0392b" filaments={false} {...nothing} />);
    expect(screen.getByRole("radio", { name: "Red" })).toBeChecked();
    expect(screen.queryByRole("button", { name: "More colours" })).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: "Olive" }));
    expect(nothing.onPaint).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: "", name: "Olive", hexes: ["#6b6a3c"] }));
  });

  it("rests while an AI is at it, like everything in Adjust", () => {
    render(<Colour filament={lemon.filament} hex="#ffcc33" filaments {...nothing} rests />);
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
    render(<Colour filament={lemon.filament} hex="#ffcc33" paintsAll filaments {...nothing} />);
    expect(screen.getByRole("group", { name: "Colour for all parts" })).toBeVisible();
    expect(screen.queryByText(/Bahama Yellow/)).toBeNull();
    await userEvent.click(screen.getByRole("radio", { name: "Red" }));
    expect(nothing.onPaint).toHaveBeenLastCalledWith(expect.objectContaining({ hexes: ["#c0392b"] }));
  });
});
