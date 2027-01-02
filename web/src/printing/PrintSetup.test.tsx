import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { PrintPanel } from "./PrintPanel";
import type { FilamentProfile } from "../filaments/FilamentProfiles";

const a1 = { maker: "Bambu Lab", cover: true, name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament", from: "https://example.test/a1" } as const;
const mini = { maker: "Prusa", name: "Original Prusa MINI+", size: [180, 180, 180], kind: "filament", from: "https://example.test/mini" } as const;
const green = { id: "green", maker: "Bambu Lab", material: "PLA", line: "PLA Basic", name: "Green", finish: "" as const, hexes: ["#008000"] };
const extra = Array.from({ length: 11 }, (_, i) => ({ ...green, id: `colour-${i}`, name: `Colour ${i + 2}` }));
const printerSetup = { workshop: { ...a1, size: [...a1.size] }, onChoose: async () => {} };
const props = { printerSetup, design: "tray", version: 4, material: "PLA", colour: "#ffffff", supports: false };


function fixture(slicers = [{ id: "slicer" }]) {
  const requests: { path: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, options?: RequestInit) => {
    const body = options?.body ? JSON.parse(String(options.body)) : null;
    requests.push({ path, body });
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printers") return ok({ printers: [a1, mini] });
    if (path === "/api/printing") return ok({ printers: [], slicers });
    if (path === "/api/printing/open") return ok({ input: "3mf", options: [
      { key: "layer_height", label: "Layer height", group: "Quality", unit: "mm", min: 0.08, max: 0.28, step: 0.01 },
      { key: "wall_loops", label: "Walls", group: "Walls", unit: "", min: 1, max: 8, step: 1 },
      { key: "sparse_infill_density", label: "Infill", group: "Walls", unit: "%", min: 0, max: 100, step: 1 },
      { key: "fuzzy_skin", label: "Fuzzy skin", group: "Surface", choices: { none: "Off", external: "Outer walls" } },
    ] });
    if (path === "/api/printing/plates") return ok({ nozzle: 0.4, plates: [{ plate: 1, parts: [], supports: false, brim: false }] });
    if (path === "/api/printing/advice") return ok({ use: "strong", reason: "For repeated use.", settings: { layer_height: "0.2", wall_loops: "4", sparse_infill_density: "42%" } });
    if (path === "/api/printing/slice") return ok({ job: "cube", filename: "Tray.gcode.3mf", seconds: 30, grams: 2, layers: 10, warnings: [] });
    if (path === "/api/filaments") return ok({ on: true, makers: [{ name: "Bambu Lab", lines: [{ line: "PLA Basic", material: "PLA", colours: 12 }] }, { name: "Numakers", lines: [{ line: "PLA+", material: "PLA", colours: 1 }] }], mine: [], sources: [] });
    if (path === "/api/filaments/find") return ok({ groups: [{ maker: "Bambu Lab", line: "PLA Basic", colours: [green, ...extra] }], more: 0 });
    return ok({});
  }));
  return requests;
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

const profiles = [
  { name: "Bambu PLA Basic @BBL A1", material: "PLA", vendor: "Bambu Lab" },
  { name: "Generic PLA @BBL A1", material: "PLA", vendor: "Generic" },
  { name: "Generic PLA @BBL", material: "PLA", vendor: "Generic" },
  { name: "Generic PETG @BBL A1", material: "PETG" },
];

function nativeFixture(available: FilamentProfile[] = profiles) {
  const requests = fixture([{ id: "OrcaSlicer" }]);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    const path = String(input);
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printing") return ok({ printers: [], slicers: [{ id: "OrcaSlicer", native: true }] });
    if (path === "/api/printers?slicer=OrcaSlicer") return ok({ printers: [a1, mini] });
    if (path.startsWith("/api/printing/filaments")) {
      requests.push({ path, body: null });
      return ok({ filaments: available, defaults: { fuzzy_skin: "none" } });
    }
    return fallback(input, options);
  });
  return requests;
}

it("matches the design within each profile and never carries a print override to another material", async () => {
  const shade = (name: string, hex: string) => ({ ...green, id: name, name, hexes: [hex] });
  const requests = nativeFixture([
    { ...profiles[0]!, colours: [green, shade("Deep blue", "#042F56")] },
    { ...profiles[3]!, colours: [green, shade("Navy", "#042b52")].map(one => ({ ...one, material: "PETG" })) },
  ]);
  render(<PrintPanel {...props} colour="#042f56" />);
  expect(await screen.findByRole("radio", { name: "Deep blue" })).toBeChecked();
  fireEvent.click(screen.getByRole("radio", { name: "Green" }));
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  click("Material"); click("PETG");
  expect(screen.getByText(/#042F56/)).toBeVisible();
  expect(screen.queryByRole("radio", { checked: true })).toBeNull();
  click("Use Navy");
  expect(screen.getByRole("radio", { name: "Navy" })).toBeChecked();
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  click("Slice settings"); click("Slice");
  await screen.findByText("2 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({
    material: "PETG", colour: "#042b52", filament_profile: profiles[3]!.name,
  });
});

it("loads a nozzle's own profiles and layer limits and drops the old slice", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (input === "/api/printers?slicer=OrcaSlicer") return ok({ printers: [{ ...a1, nozzles: [0.4, 0.2] }] });
    const body = options?.body ? JSON.parse(String(options.body)) : {};
    if (input === "/api/printing/filaments" && body.nozzle === 0.2) {
      return ok({ filaments: [{ name: "Fine PLA", material: "PLA" }], layer_height: { min: 0.08, max: 0.14 } });
    }
    return fallback(input, options);
  });
  render(<PrintPanel {...props} />);
  const button = (name: string) => screen.getByRole("button", { name });
  const click = (name: string) => fireEvent.click(button(name));
  await waitFor(() => expect(button("Slice settings")).toBeEnabled());
  expect(button("Nozzle")).toHaveTextContent("0.4 mm");
  click("Slice settings"); click("Slice");
  await screen.findByText("2 g");
  click("Edit slice settings"); click("Change setup"); click("Nozzle");
  expect(screen.queryByRole("button", { name: "0.6 mm" })).toBeNull();
  click("0.2 mm");
  await waitFor(() => expect(button("Filament profile")).toHaveTextContent("Fine PLA"));
  await waitFor(() => expect(button("Slice settings")).toBeEnabled());
  click("Slice settings");
  expect(screen.queryByRole("button", { name: "Download sliced file" })).toBeNull();
  click("Slice");
  await screen.findByText("2 g");
  expect(requests.filter(({ path }) => path.endsWith("/slice")).at(-1)?.body).toMatchObject({
    nozzle: 0.2, filament_profile: "Fine PLA", process: { layer_height: 0.14 },
  });
});

it("automatically previews a close shade without changing the design and lets me opt out", async () => {
  const matched = { ...profiles[0]!, colours: [green], match: { id: green.id, distance: 1, close: true } };
  const requests = nativeFixture([matched]);
  const colour = vi.fn();
  render(<PrintPanel {...props} colour="#008001" onColour={colour} />);
  expect(await screen.findByRole("radio", { name: "Green" })).toBeChecked();
  expect(screen.getByText(/Design #008001/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Use design colour" }));
  expect(screen.getByRole("radio", { name: "Green" })).not.toBeChecked();
  expect(colour).toHaveBeenLastCalledWith(null);
  expect(requests.some(({ path }) => path.endsWith("/paint"))).toBe(false);
});

it("offers a better shade from another brand only on a compatible profile and switches on request", async () => {
  const product = { name: "Numakers PLA+ @BBL A1", vendor: "Numakers", material: "PLA", plates: ["Textured PEI Plate"] };
  const other = (vendor: string, distance: number) => ({
    ...product, vendor, name: vendor + " PLA @BBL A1", colours: [{ ...green, maker: vendor }],
    match: { id: green.id, close: true, distance },
  });
  const requests = nativeFixture([
    { ...product, colours: [{ ...green, maker: "Numakers", name: "Forest Green", hexes: ["#008351"] }],
      colour_source: "SpoolmanDB", match: { id: green.id, close: false, distance: 8 } },
    { ...other("Bambu Lab", 3), plates: ["Cool Plate", "Textured PEI Plate"] },
    other("Numakers", 1), { ...other("Wrong plate", 1), plates: ["Cool Plate"] },
    { ...other("Wrong material", 1), material: "PETG" },
  ]);
  render(<PrintPanel {...props} filaments colour="#33965c" />);
  const alternatives = await screen.findByRole("group", { name: "Other brands" });
  expect(screen.getByText(/SpoolmanDB/)).toBeVisible();
  expect(within(alternatives).getAllByRole("button")).toHaveLength(1);
  const profile = screen.getByRole("button", { name: "Filament profile" });
  expect(profile).toHaveTextContent("Numakers");
  fireEvent.click(within(alternatives).getByRole("button", { name: /Bambu Lab PLA.*Green/ }));
  expect(profile).toHaveTextContent("Bambu Lab PLA");
  expect(screen.getByRole("radio", { name: "Green" })).toBeChecked();
  expect(screen.getByText(/Design #33965C/)).toBeVisible();
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Slice settings" }));
  fireEvent.click(screen.getByRole("button", { name: "Slice" }));
  await screen.findByText("2 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({
    filament_profile: "Bambu Lab PLA @BBL A1", colour: "#008000", material: "PLA", plate_type: "Textured PEI Plate",
  });
});

it("finds a compatible Numakers profile by its spoken name and keeps its slicer identity", async () => {
  const name = "Numakers PLA+ @BBL A1";
  const requests = nativeFixture([...profiles, { name, vendor: "Numakers", material: "PLA" }]);
  render(<PrintPanel {...props} />);
  fireEvent.click(await screen.findByRole("button", { name: "Filament profile" }));
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Newmakers" } });
  expect(screen.queryByRole("button", { name: "Bambu PLA Basic" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Numakers PLA+" }));
  await waitFor(() => expect(requests.filter(r => r.path.endsWith("/plates")).at(-1)?.body).toMatchObject({ filament_profile: name }));
});

it("explains where to find a brand and why the selected setup limits the search", async () => {
  nativeFixture([...profiles, ...["ABS", "ASA", "HIPS", "PET", "PC", "TPU", "PA"].map(material => ({ name: "Generic " + material, material }))]);
  render(<PrintPanel {...props} />);
  fireEvent.click(await screen.findByRole("button", { name: "Material" }));
  const search = () => fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Numakers" } });
  search();
  expect(screen.getByText(/Search brands in Filament profile/)).toBeVisible();
  fireEvent.keyDown(document, { key: "Escape" });
  fireEvent.click(screen.getByRole("button", { name: "Filament profile" }));
  search();
  expect(screen.getByText(/No matching PLA profile for this printer and nozzle/)).toBeVisible();
});

it("compares other brands for automatic and manual shades, brand switches and the original design", async () => {
  const pink = { ...green, id: "pink", name: "Pink", hexes: ["#ff88aa"] };
  const product = (vendor: string) => ({
    name: vendor + " PLA", vendor, material: "PLA", colours: [green, pink].map(one => ({ ...one, maker: vendor })),
    match: { id: "green", close: true, distance: 1 },
  });
  const requests = nativeFixture([product("Bambu"), product("Numakers"), product("Overture")]);
  render(<PrintPanel {...props} colour="#008001" />);
  const brands = within(await screen.findByRole("group", { name: "Other brands" }));
  expect(brands.getByRole("button", { name: /Numakers PLA.*Green/ })).toBeVisible();
  fireEvent.click(screen.getByRole("radio", { name: "Pink" }));
  expect(brands.queryByRole("button", { name: /Green/ })).toBeNull();
  fireEvent.click(brands.getByRole("button", { name: /Numakers PLA.*Pink/ }));
  expect(brands.getByRole("button", { name: /Bambu PLA.*Pink/ })).toBeVisible();
  expect(brands.queryByRole("button", { name: /Numakers/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Use design colour" }));
  expect(brands.getByRole("button", { name: /Overture PLA.*Green/ })).toBeVisible();
  expect(requests.filter(r => r.path === "/api/printing/filaments")).toHaveLength(1);
});

it("uses the saved PLA+ product when the installed slicer calls its material PLA", async () => {
  const spool = { ...green, maker: "Numakers", line: "PLA+" };
  nativeFixture([profiles[0]!, { name: "Numakers PLA+ @BBL A1", vendor: "Numakers", material: "PLA", colours: [spool] }]);
  render(<PrintPanel {...props} material="PLA+" designFilament={{ ...spool, material: "PLA+" }} />);
  expect(await screen.findByRole("button", { name: "Filament profile" })).toHaveTextContent("Numakers PLA+");
  expect(screen.getByRole("button", { name: "Material" })).toHaveTextContent("PLA");
});

it("keeps a reference colour when the slicer has no colour chart", async () => {
  nativeFixture();
  render(<PrintPanel {...props} colour="#abcdef" />);
  expect(await screen.findByText(/No colour chart/)).toBeVisible();
  expect(screen.getByText(/#ABCDEF/)).toBeVisible();
  expect(screen.queryByRole("radio")).toBeNull();
});

it("keeps the expanded palette in place while comparing colours and shows the last choice when collapsed", async () => {
  nativeFixture([{ ...profiles[0]!, colours: [green, ...extra] }]);
  const colour = vi.fn();
  render(<PrintPanel {...props} onColour={colour} />);
  const toggle = await screen.findByRole("button", { name: "More colours" });
  fireEvent.click(toggle);
  const palette = screen.getByRole("group", { name: "More colours" });
  colour.mockClear();
  const choices = within(palette).getAllByRole("radio");
  for (const swatch of choices.slice(-2)) {
    swatch.focus();
    fireEvent.click(swatch);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(palette).getAllByRole("radio")).toEqual(choices);
    expect(swatch).toHaveFocus();
    expect(swatch).toBeChecked();
  }
  expect(colour).toHaveBeenCalledTimes(2);
  fireEvent.keyDown(document, { key: "Escape" });
  expect(toggle).toHaveFocus();
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  expect(screen.getByRole("radio", { name: "Colour 12" })).toBeChecked();
  fireEvent.click(toggle);
  fireEvent.click(screen.getByRole("button", { name: "Fewer colours" }));
  expect(toggle).toHaveAttribute("aria-expanded", "false");
});

it("uses only compatible filament profiles and sends the exact choice even after changing colour", async () => {
  const available = profiles.map((one, i) => i === 1 ? { ...one, colours: [green, ...extra] } : one);
  const requests = nativeFixture(available);
  const colour = vi.fn();
  render(<PrintPanel {...props} filaments onColour={colour} />);
  const button = (name: string) => screen.getByRole("button", { name });
  const profile = await screen.findByRole("button", { name: "Filament profile" });
  expect(profile).toHaveTextContent("Bambu PLA Basic");
  expect(screen.queryByRole("button", { name: "Build plate" })).toBeNull();
  expect(profile).not.toHaveTextContent("@");
  expect(screen.queryByRole("button", { name: "Filament brand" })).toBeNull();
  fireEvent.click(button("Material"));
  const materials = within(screen.getByRole("group", { name: "Material" }));
  expect(materials.getAllByRole("button").map((one) => one.textContent)).toEqual(["PLA", "PETG"]);
  fireEvent.click(materials.getByRole("button", { name: "PLA" }));
  fireEvent.click(profile);
  expect(button("Generic PLA @BBL")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Generic PETG" })).toBeNull();
  fireEvent.change(screen.getByRole("searchbox", { name: "Search filament profiles" }), { target: { value: "Generic" } });
  expect(screen.queryByRole("button", { name: "Bambu PLA Basic" })).toBeNull();
  fireEvent.click(button("Generic PLA @BBL A1"));
  fireEvent.click(await screen.findByRole("button", { name: "More colours" }));
  fireEvent.click(screen.getByRole("radio", { name: "Colour 12" }));
  expect(colour).toHaveBeenCalledWith({ ...extra.at(-1), profile: profiles[1]!.name });
  expect(profile).toHaveTextContent("Generic PLA @BBL A1");
  await waitFor(() => expect(button("Slice settings")).toBeEnabled());
  fireEvent.click(button("Slice settings"));
  fireEvent.click(button("Slice"));
  await screen.findByText("2 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ material: "PLA", colour: "#008000", filament_profile: "Generic PLA @BBL A1" });
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).not.toHaveProperty("plate_type");
  fireEvent.click(button("Edit slice settings"));
  expect(button("Download sliced file")).toBeVisible();
  fireEvent.click(button("Change setup"));
  fireEvent.click(button("Filament profile"));
  fireEvent.click(button("Generic PLA @BBL"));
  await waitFor(() => expect(button("Slice settings")).toBeEnabled());
  fireEvent.click(button("Slice settings"));
  expect(button("Slice")).toBeEnabled();
  expect(requests.filter(({ path }) => path.startsWith("/api/printing/filaments"))).toHaveLength(1);
});

it("slices PETG with its preferred plate, invalidates changed plates and names the plate before download", async () => {
  const requests = nativeFixture([
    { name: "Basic PLA", material: "PLA", plates: ["Cool Plate", "Textured PEI Plate"] },
    { name: "Generic PETG", material: "PETG", plates: ["Textured PEI Plate", "Engineering Plate"] },
  ]);
  render(<PrintPanel {...props} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  const plate = await screen.findByRole("button", { name: "Build plate" });
  expect(plate).toHaveTextContent("Cool Plate");
  click("Material"); click("PETG");
  expect(plate).toHaveTextContent("Textured PEI Plate");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  click("Slice settings"); click("Slice");
  await screen.findByText("2 g");
  const slices = () => requests.filter(({ path }) => path.endsWith("/slice"));
  expect(screen.getByText("OrcaSlicer · Textured PEI Plate")).toBeVisible();
  expect(screen.getByText(/Generic PETG/)).toBeVisible();
  expect(slices()[0]?.body).toMatchObject({ material: "PETG", plate_type: "Textured PEI Plate" });
  click("Edit slice settings"); click("Change setup");
  click("Build plate"); click("Engineering Plate");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  click("Slice settings"); click("Slice");
  await screen.findByText("2 g");
  expect(slices()[1]?.body).toMatchObject({ material: "PETG", plate_type: "Engineering Plate" });
  expect(screen.getByText("OrcaSlicer · Engineering Plate")).toBeVisible();
  expect(screen.getByRole("link", { name: "Download Tray.gcode.3mf" })).toBeVisible();
  expect(requests.some(({ path }) => path.endsWith("/send"))).toBe(false);
});

it("keeps the chosen plate on each printer and blocks an incompatible filament change", async () => {
  nativeFixture([
    { name: "Basic PLA", material: "PLA", plates: ["Textured PEI Plate", "Cool Plate"] },
    { name: "PLA Matte", material: "PLA", plates: ["High Temp Plate", "Cool Plate"] },
    { name: "PETG HF", material: "PETG", plates: ["Textured PEI Plate"] },
  ]);
  render(<PrintPanel {...props} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  const plate = () => screen.findByRole("button", { name: "Build plate" });
  fireEvent.click(await plate()); click("Cool Plate");
  click("Printer"); await act(async () => { click(mini.name); });
  expect(await plate()).toHaveTextContent("Textured PEI Plate");
  click("Printer"); await act(async () => { click(a1.name); });
  expect(await plate()).toHaveTextContent("Cool Plate");
  click("Filament profile"); click("PLA Matte");
  expect(await plate()).toHaveTextContent("Cool Plate");
  click("Material"); click("PETG");
  expect(await plate()).toHaveTextContent("Choose a plate");
  expect(screen.getByRole("alert")).toHaveTextContent("Cool Plate");
  const configure = screen.getByRole("button", { name: "Slice settings" });
  expect(configure).toBeDisabled();
  click("Build plate");
  expect(screen.queryByRole("button", { name: "Cool Plate" })).toBeNull();
  click("Textured PEI Plate");
  expect(screen.queryByRole("alert")).toBeNull();
  await waitFor(() => expect(configure).toBeEnabled());
});

it("requires an explicit material change when only the slicer's PLA Basic is supported", async () => {
  const choices = [{ name: "Artillery PLA Basic @Hornet", material: "PLA Basic", vendor: "Artillery" }];
  const requests = nativeFixture(choices);
  render(<PrintPanel {...props} filaments />);
  const profile = await screen.findByRole("button", { name: "Filament profile" });
  const configure = screen.getByRole("button", { name: "Slice settings" });
  expect(profile).toBeDisabled();
  expect(configure).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("Choose a supported material");
  fireEvent.click(screen.getByRole("button", { name: "Material" }));
  expect(screen.queryByRole("button", { name: "PLA" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "PLA Basic" }));
  expect(profile).toHaveTextContent("Artillery PLA Basic");
  expect(screen.queryByRole("alert")).toBeNull();
  await waitFor(() => expect(configure).toBeEnabled());
  fireEvent.click(configure);
  fireEvent.click(screen.getByRole("button", { name: "Slice" }));
  await screen.findByText("2 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ material: "PLA Basic", filament_profile: choices[0]!.name });
  expect(requests.filter(({ path }) => path.startsWith("/api/printing/filaments"))).toHaveLength(1);
});

it("blocks slicing with no profiles instead of showing generic materials", async () => {
  nativeFixture([]);
  render(<PrintPanel {...props} />);
  expect(await screen.findByRole("button", { name: "Filament profile" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Material" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Slice settings" })).toBeDisabled();
  expect(screen.getByRole("alert")).toHaveTextContent("No compatible filament profiles");
});

it("sends the selected plate and flat adapter controls, without a second chat prompt", async () => {
  const requests = nativeFixture();
  render(<PrintPanel {...props} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  click("Slice settings");
  expect(screen.getAllByRole("slider", { name: "Walls, slider" })).toHaveLength(1);
  expect(requests.some(({ path }) => path.endsWith("/advice"))).toBe(false);
  expect(screen.queryByRole("textbox", { name: "Print goal" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Recommend a preset" })).toBeNull();
  click("Reinforced");
  fireEvent.click(screen.getByText("More settings"));
  expect(screen.getByRole("button", { name: "Fuzzy skin" })).toHaveTextContent("Off");
  click("Fuzzy skin"); click("Outer walls"); click("Slice");
  await screen.findByText("2 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toEqual({
    design: "tray", number: 4, plate: 1, slicer: "OrcaSlicer", printer: a1.name,
    filament_profile: profiles[0]!.name, material: "PLA", colour: "#ffffff", use: "strong", brim: false,
    background: true, process: { layer_height: 0.2, wall_loops: 4, sparse_infill_density: 40, fuzzy_skin: "external" },
  });
});

it("keeps the reviewed file while checks refresh but drops it after a rename", async () => {
  const requests = nativeFixture();
  const view = render(<PrintPanel {...props} reviewKey="Tray" />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  click("Slice settings"); click("Reinforced"); click("Slice");
  await screen.findByText("2 g");
  view.rerender(<PrintPanel {...props} reviewKey="Tray" sliceBlocked />);
  expect(screen.queryByText("Download G-code")).toBeNull();
  view.rerender(<PrintPanel {...props} reviewKey="Tray" />);
  expect(await screen.findByText("Download G-code")).toBeVisible();
  expect(requests.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  view.rerender(<PrintPanel {...props} reviewKey="Another tray" />);
  expect(screen.queryByText("Download G-code")).toBeNull();
  expect(screen.getByRole("button", { name: "Reinforced" })).toHaveAttribute("aria-pressed", "true");
});

it("keeps a saved printer when the selected slicer cannot use it", async () => {
  nativeFixture();
  const onChoose = vi.fn(async () => {});
  const workshop = { ...printerSetup.workshop, name: "Creality K2 Plus", size: [350, 350, 350] };
  render(<PrintPanel {...props} printerSetup={{ workshop, onChoose }} />);
  expect(await screen.findByText(/no compatible profile for Creality K2 Plus/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Slice settings" })).toBeDisabled();
  expect(onChoose).not.toHaveBeenCalled();
});

it("keeps automatic brims per plate when slicing the whole design", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (String(input).endsWith("/plates")) {
      const plates = ["Panel", "Peg"].map((part, i) => ({ plate: i + 1, parts: [part], supports: false, brim: i === 1 }));
      return Response.json({ ok: true, data: { nozzle: 0.4, plates } });
    }
    return fallback(input, options);
  });
  render(<PrintPanel {...props} multipart />);
  const button = (name: string) => screen.getByRole("button", { name });
  await waitFor(() => expect(button("Slice settings")).toBeEnabled());
  fireEvent.click(button("Slice settings"));
  fireEvent.click(screen.getByLabelText("Brim"));
  fireEvent.click(button("Use automatic brims"));
  await waitFor(() => expect(button("Slice all")).toBeEnabled());
  fireEvent.click(button("Slice all"));
  await waitFor(() => expect(requests.some(({ path }) => path.endsWith("/slice"))).toBe(true));
  const body = requests.find(({ path }) => path.endsWith("/slice"))?.body;
  expect(body).toMatchObject({ all_plates: true });
  expect(body).not.toHaveProperty("brim");
});

it("replans separate parts when a brim changes the number of plates", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    const body = JSON.parse(String(options?.body ?? "{}"));
    if (String(input).endsWith("/plates")) {
      const groups = body.brim ? [["Base"], ["Lid"]] : [["Base", "Lid"]];
      return Response.json({ ok: true, data: { nozzle: 0.4, plates: groups.map((parts, i) => ({ plate: i + 1, parts, supports: false, brim: !!body.brim })) } });
    }
    if (String(input).endsWith("/slice")) {
      requests.push({ path: String(input), body });
      return Response.json({ ok: true, data: { job: "lid", plate: 2, plates: 2, parts: ["Lid"], filename: "Lid.gcode.3mf", seconds: 30, grams: 2, layers: 10, warnings: [] } });
    }
    return fallback(input, options);
  });
  render(<PrintPanel {...props} multipart />);
  await screen.findByText("Plate 1 · Base, Lid");
  fireEvent.click(screen.getByRole("button", { name: "Slice settings" }));
  fireEvent.click(screen.getByLabelText("Brim"));
  fireEvent.click(await screen.findByRole("button", { name: "Plate to slice" }));
  fireEvent.click(screen.getByText("Plate 2"));
  expect(requests.some(({ path }) => path.endsWith("/advice"))).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Slice plate 2" }));
  await screen.findByText("Plate 2 · Lid");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ plate: 2, brim: true });
});

it("switches the saved profile when the new slicer has a different bed for the same name", async () => {
  nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const onChoose = vi.fn(async () => {});
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (input === "/api/printing") return Response.json({ ok: true, data: { slicers: ["OrcaSlicer", "Bambu Studio"].map((id) => ({ id, native: true })) } });
    if (String(input).startsWith("/api/printers?slicer=Bambu")) return Response.json({ ok: true, data: { printers: [{ ...a1, size: [250, 250, 256], slicer: "Bambu Studio" }] } });
    return fallback(input, options);
  });
  render(<PrintPanel {...props} printerSetup={{ workshop: { ...printerSetup.workshop, slicer: "OrcaSlicer" }, onChoose }} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Slicer" }));
  fireEvent.click(screen.getByText("Bambu Studio"));
  await waitFor(() => expect(onChoose).toHaveBeenCalledWith(expect.objectContaining({ size: [250, 250, 256], slicer: "Bambu Studio" })));
});

it("lets a click in the 3D plate overview choose the physical plate sent to the slicer", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const arrangement = { size: a1.size, placements: ["Base", "Lid"].map((name, i) => ({
    name, plate: i + 1, center: [128, 128, 2], axes: [1, 0, 0, 0, 1, 0, 0, 0, 1],
  })) };
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (String(input).endsWith("/plates")) return Response.json({ ok: true, data: {
      arrangement, nozzle: 0.4, plates: arrangement.placements.map(({ name, plate }) => ({ plate, parts: [name], brim: false, supports: false })),
    } });
    return fallback(input, options);
  });
  const show = vi.fn();
  const view = render(<PrintPanel {...props} multipart onArrangement={show} />);
  await waitFor(() => expect(show).toHaveBeenLastCalledWith(expect.objectContaining({ ...arrangement, selected: 1 })));
  act(() => show.mock.lastCall![0].choose(2));
  expect(screen.getByRole("button", { name: "Plate to slice" })).toHaveTextContent("Lid");
  fireEvent.click(screen.getByRole("button", { name: "Slice settings" }));
  fireEvent.click(screen.getByRole("button", { name: "Slice plate 2" }));
  await waitFor(() => expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ plate: 2 }));
  expect(show).toHaveBeenCalledWith(expect.objectContaining({ selected: 2, locked: true }));
  expect(await screen.findByRole("alert")).toHaveTextContent("parts on this plate changed");
  expect(screen.queryByText("Download G-code")).toBeNull();
  view.unmount();
  expect(show).toHaveBeenLastCalledWith(null);
});

function batchFixture(wrongPlate = false, evict = false) {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const plates = ["Base", "Lid"].map((part, i) => ({ plate: i + 1, parts: [part], supports: i === 1, brim: false }));
  const files = plates.map((plate, i) => ({ ...plate, plates: 2, filename: `Tray-plate-${i + 1}.gcode.3mf`, job: "job" + i,
    seconds: 60 * (i + 1), grams: i + 3, layers: i + 6, warnings: i ? ["Check the lid"] : [] }));
  if (wrongPlate) files[1]!.parts = ["Base"];
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (input === "/api/printing/plates") return Response.json({ ok: true, data: { nozzle: 0.4, plates } });
    if (input === "/api/printing/slice") {
      const body = JSON.parse(String(options?.body));
      requests.push({ path: input, body });
      if (body.plate) return Response.json({ ok: true, data: {
        ...files[body.plate - 1], saved: "saved" + body.plate, retained: evict ? [body.plate] : [1, 2],
      } });
      return Response.json({ ok: true, data: { batch: "a/b", filename: "Tray.gcode.3mf", files } });
    }
    return fallback(input, options);
  });
  return requests;
}

it("shows which plate needs support and lets me override automatic support for the batch", async () => {
  const requests = batchFixture();
  render(<PrintPanel {...props} multipart />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  expect(await screen.findByText("Automatic supports · Plate 2")).toBeVisible();
  click("Slice settings");
  expect(screen.getByRole("button", { name: "Supports" })).toHaveTextContent("Automatic");
  click("Supports"); click("Off");
  expect(screen.getByText(/Supports are off.*Plate 2/)).toBeVisible();
  click("Slice all");
  await screen.findByText("3 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ supports: false });
});

it("slices only missing plates from Preview with the reviewed settings and keeps individual downloads separate", async () => {
  const requests = batchFixture();
  const preview = vi.fn();
  const download = vi.fn();
  const view = render(<PrintPanel {...props} multipart aiReady onPreview={preview} onDownload={download} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  const slices = () => requests.filter(({ path }) => path.endsWith("/slice")).map(({ body }) => body);
  await screen.findByRole("button", { name: "Plate to slice" });
  click("Slice settings");
  fireEvent.click(await screen.findByRole("button", { name: "Slice plate 1" }));
  await screen.findByText("3 g");
  const first = preview.mock.lastCall![0].batch;
  expect(first).toMatchObject({ id: "job0", selected: 1, plates: [{ name: "Base", job: "job0" }, { name: "Lid", job: undefined }] });
  act(() => first.choose(2));
  expect(download).toHaveBeenLastCalledWith(null);
  await screen.findByText("4 g");
  expect(slices()).toEqual([expect.objectContaining({ plate: 1, use: "strong" }), { ...(slices()[0] as object), plate: 2 }]);
  expect(preview.mock.lastCall![0].batch).toMatchObject({ id: "job0", selected: 2, plates: [{ job: "job0" }, { job: "job1", warnings: ["Check the lid"] }] });
  expect(screen.queryByRole("link", { name: /Download all/ })).toBeNull();
  expect(download).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job1" }));
  expect(screen.getByText(/Saved in this version/)).toBeVisible();
  act(() => preview.mock.lastCall![0].batch.choose(1));
  expect(screen.getByText("3 g")).toBeVisible();
  expect(screen.queryByText(/Saved in this version/)).toBeNull();
  expect(download).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job0" }));
  expect(requests.filter(({ path }) => path.endsWith("/advice"))).toHaveLength(1);
  view.rerender(<PrintPanel {...props} multipart aiReady onPreview={preview} onDownload={download} reviewKey="changed" />);
  act(() => first.choose(2));
  expect(slices()).toHaveLength(2);
  expect(download).toHaveBeenLastCalledWith(null);
});

it("offers to slice an expired plate again and removes its stale download", async () => {
  const requests = batchFixture(false, true);
  const preview = vi.fn();
  const download = vi.fn();
  render(<PrintPanel {...props} multipart onPreview={preview} onDownload={download} />);
  await screen.findByRole("button", { name: "Plate to slice" });
  fireEvent.click(screen.getByRole("button", { name: "Slice settings" }));
  fireEvent.click(await screen.findByRole("button", { name: "Slice plate 1" }));
  await screen.findByText("3 g");
  act(() => preview.mock.lastCall![0].batch.choose(2));
  await screen.findByText("4 g");
  const batch = preview.mock.lastCall![0].batch;
  expect(batch.plates[0].job).toBeUndefined();
  act(() => batch.choose(1));
  expect(download).toHaveBeenLastCalledWith(null);
  await screen.findByText("3 g");
  expect(requests.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(3);
  act(() => preview.mock.lastCall![0].onExpired());
  expect(download).toHaveBeenLastCalledWith(null);
  expect(await screen.findByText(/slice has expired/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Slice plate 1" })).toBeEnabled();
});

it("keeps the first reviewed plate available if slicing the next plate fails", async () => {
  const requests = batchFixture(true);
  const preview = vi.fn();
  render(<PrintPanel {...props} multipart onPreview={preview} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  await screen.findByRole("button", { name: "Plate to slice" });
  click("Slice settings"); click("Slice plate 1");
  await screen.findByText("3 g");
  act(() => preview.mock.lastCall![0].batch.choose(2));
  expect(await screen.findByRole("alert")).toHaveTextContent("parts on this plate changed");
  expect(screen.getByRole("button", { name: "Slice plate 2" })).toBeEnabled();
  click("Plate to slice"); click("Plate 1"); click("Download sliced file");
  expect(screen.getByText("3 g")).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(requests.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(2);
});

it("reviews each plate of one batch, retaining custom settings, estimates and a combined sliced 3MF first", async () => {
  const requests = batchFixture();
  const preview = vi.fn();
  const download = vi.fn();
  const view = render(<PrintPanel {...props} multipart onPreview={preview} onDownload={download} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  await screen.findByRole("button", { name: "Plate to slice" });
  click("Slice settings"); click("Reinforced"); click("Slice all");
  await screen.findByText("3 g");
  expect(screen.getByText("All plates · 3 min · 7 g")).toBeVisible();
  const request = requests.find(({ path }) => path.endsWith("/slice"))?.body;
  expect(request).not.toHaveProperty("supports");
  expect(request).toMatchObject({ all_plates: true, use: "strong", background: true });
  expect(request).not.toHaveProperty("plate");
  expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job0" }));
  const combined = screen.getByRole("link", { name: "Download all plates .gcode.3mf" });
  expect(combined).toHaveAttribute("href", "/api/printing/download?batch=a%2Fb");
  expect(combined).toHaveAttribute("download", "Tray.gcode.3mf");
  expect(combined).toHaveClass("strong");
  expect(combined).toHaveTextContent("All plates");
  expect(combined.parentElement?.firstElementChild).toBe(combined);
  expect(screen.queryByText("3MF ZIP")).toBeNull();
  expect(screen.getByRole("link", { name: "Download all G-code files" })).toHaveAttribute("href", "/api/printing/download?batch=a%2Fb&format=gcode");
  act(() => preview.mock.lastCall![0].batch.choose(2));
  expect(await screen.findByText("4 g")).toBeVisible();
  expect(screen.getByText("Check the lid")).toBeVisible();
  expect(screen.getByRole("link", { name: "Download plate 2 .gcode" })).toHaveAttribute("href", "/api/printing/download?job=job1&format=gcode");
  expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job1" }));
  expect(download).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job1" }));
  click("Edit slice settings");
  expect(screen.getByRole("button", { name: "Reinforced" })).toHaveAttribute("aria-pressed", "true");
  click("Download sliced file");
  act(() => preview.mock.lastCall![0].batch.choose(1));
  expect(screen.queryByText("Check the lid")).toBeNull();
  expect(screen.getByRole("link", { name: "Download plate 1 .gcode.3mf" })).toHaveAttribute("href", "/api/printing/download?job=job0");
  expect(requests.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  view.rerender(<PrintPanel {...props} multipart onPreview={preview} onDownload={download} reviewKey="changed" />);
  expect(screen.queryByRole("link", { name: /Download all/ })).toBeNull();
  expect(download).toHaveBeenLastCalledWith(null);
});

it("rejects the whole batch if even an unselected plate has different parts", async () => {
  batchFixture(true);
  render(<PrintPanel {...props} multipart />);
  await screen.findByRole("button", { name: "Plate to slice" });
  fireEvent.click(screen.getByRole("button", { name: "Slice settings" }));
  fireEvent.click(screen.getByRole("button", { name: "Slice all" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("layout");
  expect(screen.queryByRole("link", { name: /Download all/ })).toBeNull();
});

it("checks the setup with AI only on Slice, then reuses the reviewed slice and respects manual edits", async () => {
  const requests = nativeFixture();
  const activity = vi.fn();
  render(<PrintPanel {...props} aiReady onActivity={activity} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  expect(requests.some(({ path }) => path.endsWith("/advice"))).toBe(false);
  click("Slice");
  await screen.findByText("2 g");
  expect(activity).toHaveBeenCalledWith(expect.objectContaining({ busy: true, status: expect.stringMatching(/Checking.*bed contact/) }));
  expect(requests.find(({ path }) => path.endsWith("/advice"))?.body).toMatchObject({ number: 4, plate: 1, printer: a1.name });
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ use: "strong", process: { wall_loops: 4, sparse_infill_density: 42 } });
  expect(activity).toHaveBeenLastCalledWith(expect.objectContaining({ busy: false, reason: "For repeated use." }));
  click("Edit slice settings");
  click("Balanced");
  click("Slice");
  await screen.findByText("2 g");
  expect(requests.filter(({ path }) => path.endsWith("/advice"))).toHaveLength(1);
  expect(requests.filter(({ path }) => path.endsWith("/slice"))[1]?.body).toMatchObject({ use: "every_day" });
});

it("stops the slicer when the user leaves, also when its ticket comes only then", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  let reply!: (response: Response) => void;
  let late = false;
  vi.mocked(fetch).mockImplementation((url, options) => {
    if (String(url).endsWith("/status")) return Promise.resolve(Response.json({ ok: true, data: { state: "running" } }));
    if (!String(url).endsWith("/slice")) return fallback(url, options);
    return late ? new Promise((resolve) => { reply = resolve; }) : Promise.resolve(Response.json({ ok: true, data: { ticket: "first" } }));
  });
  const left = () => requests.filter(({ path }) => path.endsWith("/leave")).map(({ body }) => body);
  const press = async (name: string) => { await waitFor(() => expect(screen.getByRole("button", { name })).toBeEnabled()); fireEvent.click(screen.getByRole("button", { name })); };
  render(<PrintPanel {...props} />);
  await press("Slice");
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith("/status"))).toBe(true));
  await press("Back to settings");
  await waitFor(() => expect(left()).toEqual([{ ticket: "first" }]));
  late = true;
  await press("Slice");
  await waitFor(() => expect(reply).toBeDefined());
  await press("Back to settings");
  await act(async () => reply(Response.json({ ok: true, data: { ticket: "second" } })));
  await waitFor(() => expect(left()).toEqual([{ ticket: "first" }, { ticket: "second" }]));
});

it("discards late AI advice when the user leaves before slicing", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  let reply!: (response: Response) => void;
  vi.mocked(fetch).mockImplementation((url, options) => String(url).endsWith("/advice") ? new Promise((resolve) => { reply = resolve; }) : fallback(url, options));
  render(<PrintPanel {...props} aiReady />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Slice" }));
  fireEvent.click(await screen.findByRole("button", { name: "Back to settings" }));
  await act(async () => reply(Response.json({ ok: true, data: { use: "strong", reason: "Too late.", settings: { layer_height: "0.2", wall_loops: "4" } } })));
  expect(requests.some(({ path }) => path.endsWith("/slice"))).toBe(false);
  expect(screen.queryByText("Too late.")).toBeNull();
});

it("marks only the plate being sliced as busy in the viewer and restores editing after review", async () => {
  nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const axes = [1,0,0,0,1,0,0,0,1];
  const arrangement = { size: [256, 256, 256], placements: [{ name: "tray", plate: 1, axes, center: [128,128,3], size: [20,20,6] }] };
  const show = vi.fn();
  let done!: () => void;
  vi.mocked(fetch).mockImplementation(async (url, options) => {
    if (String(url).endsWith("/plates")) return Response.json({ ok: true, data: { arrangement,
      plates: [{ plate: 1, parts: [], brim: false, supports: false }] } });
    if (String(url).endsWith("/slice")) await new Promise<void>((resolve) => { done = resolve; });
    return fallback(url, options);
  });
  render(<PrintPanel {...props} onArrangement={show} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  expect(screen.queryByText("Arrange plates")).toBeNull();
  expect(screen.queryByText("Add plate")).toBeNull();
  expect(show.mock.lastCall?.[0]?.edit).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Slice" }));
  await waitFor(() => expect(show.mock.lastCall?.[0]?.slicing).toBe(1));
  expect(screen.getByRole("progressbar", { name: "Slicing with OrcaSlicer…" })).toBeVisible();
  expect(show.mock.lastCall?.[0].edit).toBeUndefined();
  done();
  await screen.findByText("2 g");
  expect(show).toHaveBeenLastCalledWith(null);
  fireEvent.click(screen.getByRole("button", { name: "Edit slice settings" }));
  expect(show.mock.lastCall?.[0]?.slicing).toBeUndefined();
});

it("offers a local slice if the AI check fails, without sending another request for advice", async () => {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const failed = vi.fn(() => Response.json({ ok: false, error: { message: "AI unavailable." } }));
  vi.mocked(fetch).mockImplementation(async (url, options) =>
    String(url).endsWith("/advice") ? failed() : fallback(url, options));
  render(<PrintPanel {...props} aiReady />);
  const start = () => screen.getByRole("button", { name: "Slice" });
  await waitFor(() => expect(start()).toBeEnabled());
  fireEvent.click(start());
  const local = await screen.findByRole("button", { name: "Slice without AI" });
  expect(requests.some(({ path }) => path.endsWith("/slice"))).toBe(false);
  fireEvent.click(local);
  await screen.findByText("2 g");
  expect(failed).toHaveBeenCalledOnce();
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ use: "every_day" });
});

it("checks suggestions before displaying settings and uses that decision once without auto-slicing", async () => {
  const requests = nativeFixture();
  render(<PrintPanel {...props} aiReady />);
  const settings = await screen.findByRole("button", { name: "Slice settings" });
  await waitFor(() => expect(settings).toBeEnabled());
  fireEvent.click(settings);
  expect(await screen.findByText("AI recommendation")).toBeVisible();
  expect(screen.getByRole("button", { name: "Reinforced" })).toHaveAttribute("aria-pressed", "true");
  expect(requests.some(({ path }) => path.endsWith("/slice"))).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Change setup" }));
  fireEvent.click(screen.getByRole("button", { name: "Slice" }));
  await screen.findByText("2 g");
  expect(requests.filter(({ path }) => path.endsWith("/advice"))).toHaveLength(1);
});

it("shows a visible loading bar while checking the plate layout", async () => {
  nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  let finish!: () => void;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (input === "/api/printing/plates") await new Promise<void>(resolve => { finish = resolve; });
    return fallback(input, options);
  });
  render(<PrintPanel {...props} />);
  // The loading bar can appear before the effect sends the request.
  await waitFor(() => expect(finish).toBeTypeOf("function"));
  expect(await screen.findByRole("progressbar", { name: "Arranging parts on plates…" })).toBeVisible();
  finish();
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  expect(screen.queryByRole("progressbar")).toBeNull();
});

it("keeps manual settings local when the selected AI changes", async () => {
  const requests = nativeFixture();
  const { rerender } = render(<PrintPanel {...props} aiReady provider="codex" />);
  const settings = await screen.findByRole("button", { name: "Slice settings" });
  await waitFor(() => expect(settings).toBeEnabled());
  fireEvent.click(settings);
  const strong = screen.getByRole("button", { name: "Reinforced" });
  fireEvent.click(strong);
  rerender(<PrintPanel {...props} aiReady provider="claude-code" />);
  expect(strong).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(screen.getByRole("button", { name: "Slice" }));
  await screen.findByText("2 g");
  expect(requests.some(({ path }) => path.endsWith("/advice"))).toBe(false);
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ use: "strong" });
});
