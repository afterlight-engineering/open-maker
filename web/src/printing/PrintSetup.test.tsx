import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { PrintPanel } from "./PrintPanel";

const a1 = { maker: "Bambu Lab", cover: true, name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament", from: "https://example.test/a1" } as const;
const mini = { maker: "Prusa", name: "Original Prusa MINI+", size: [180, 180, 180], kind: "filament", from: "https://example.test/mini" } as const;
const green = { id: "green", maker: "Bambu Lab", material: "PLA", line: "PLA Basic", name: "Green", finish: "", hexes: ["#008000"] };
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

function nativeFixture(available: { name: string; material: string; vendor?: string; plates?: string[]; colours?: (typeof green)[] }[] = profiles) {
  const requests = fixture([{ id: "OrcaSlicer" }]);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    const path = String(input);
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printing") return ok({ printers: [], slicers: [{ id: "OrcaSlicer", native: true }] });
    if (path === "/api/printers?slicer=OrcaSlicer") return ok({ printers: [a1, mini] });
    if (path.startsWith("/api/printing/filaments")) {
      requests.push({ path, body: null });
      return ok({ filaments: available });
    }
    return fallback(input, options);
  });
  return requests;
}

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
  expect(button("Return to layers")).toBeVisible();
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

it("sends the selected plate and flat adapter controls, and only asks for advice on request", async () => {
  const requests = nativeFixture();
  render(<PrintPanel {...props} />);
  const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  click("Slice settings");
  expect(screen.getAllByRole("slider", { name: "Walls, slider" })).toHaveLength(1);
  expect(requests.some(({ path }) => path.endsWith("/advice"))).toBe(false);
  fireEvent.change(screen.getByRole("textbox", { name: "Print goal" }), { target: { value: "For repeated use" } });
  click("Recommend a preset");
  await screen.findByText("For repeated use.");
  expect(requests.find(({ path }) => path.endsWith("/advice"))?.body).toMatchObject({ number: 4, intent: "For repeated use" });
  fireEvent.click(screen.getByText("More settings"));
  click("Fuzzy skin"); click("Outer walls"); click("Slice");
  await screen.findByText("2 g");
  expect(requests.find(({ path }) => path.endsWith("/slice"))?.body).toEqual({
    design: "tray", number: 4, plate: 1, slicer: "OrcaSlicer", printer: a1.name,
    filament_profile: profiles[0]!.name, material: "PLA", colour: "#ffffff", use: "strong", supports: false, brim: false,
    background: true, process: { layer_height: 0.2, wall_loops: 4, sparse_infill_density: 42, fuzzy_skin: "external" },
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
  fireEvent.change(screen.getByRole("textbox", { name: "Print goal" }), { target: { value: "Protect the lid" } });
  fireEvent.click(screen.getByRole("button", { name: "Recommend a preset" }));
  await screen.findByText("For repeated use.");
  expect(requests.find(({ path }) => path.endsWith("/advice"))?.body).toMatchObject({ plate: 2, brim: true });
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

function batchFixture(wrongPlate = false) {
  const requests = nativeFixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const plates = ["Base", "Lid"].map((part, i) => ({ plate: i + 1, parts: [part], supports: i === 1, brim: false }));
  const files = plates.map((plate, i) => ({ ...plate, plates: 2, filename: `Tray-plate-${i + 1}.gcode.3mf`, job: "job" + i,
    seconds: 60 * (i + 1), grams: i + 3, layers: i + 6, warnings: i ? ["Check the lid"] : [] }));
  if (wrongPlate) files[1]!.parts = ["Base"];
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (input === "/api/printing/plates") return Response.json({ ok: true, data: { nozzle: 0.4, plates } });
    if (input === "/api/printing/slice") {
      requests.push({ path: input, body: JSON.parse(String(options?.body)) });
      return Response.json({ ok: true, data: { batch: "a/b", filename: "Tray.zip", files } });
    }
    return fallback(input, options);
  });
  return requests;
}

it("reviews each plate of one batch, retaining custom settings, estimates and both ZIP options", async () => {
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
  expect(request).toMatchObject({ all_plates: true, supports: true, use: "strong", background: true });
  expect(request).not.toHaveProperty("plate");
  expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job0" }));
  expect(screen.getByRole("link", { name: "Download all sliced 3MFs" })).toHaveAttribute("href", "/api/printing/download?batch=a%2Fb");
  expect(screen.getByRole("link", { name: "Download all G-code files" })).toHaveAttribute("href", "/api/printing/download?batch=a%2Fb&format=gcode");
  act(() => preview.mock.lastCall![0].batch.choose(2));
  expect(await screen.findByText("4 g")).toBeVisible();
  expect(screen.getByText("Check the lid")).toBeVisible();
  expect(screen.getByRole("link", { name: "Download plate 2 G-code" })).toHaveAttribute("href", "/api/printing/download?job=job1&format=gcode");
  expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job1" }));
  expect(download).toHaveBeenLastCalledWith(expect.objectContaining({ job: "job1" }));
  click("Edit slice settings");
  expect(screen.getByRole("button", { name: "Reinforced" })).toHaveAttribute("aria-pressed", "true");
  click("Return to layers");
  act(() => preview.mock.lastCall![0].batch.choose(1));
  expect(screen.queryByText("Check the lid")).toBeNull();
  expect(screen.getByRole("link", { name: "Download plate 1 sliced 3MF" })).toHaveAttribute("href", "/api/printing/download?job=job0");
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
