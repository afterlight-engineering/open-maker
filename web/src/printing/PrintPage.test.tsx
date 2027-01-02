import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { PrintPage } from "./PrintPage";
import { PrintPanel } from "./PrintPanel";

const a1 = { name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament" as const, nozzles: [0.4, 0.2] };
const page = <PrintPage onClose={() => {}} onPlugins={() => {}} />;
const props = { printerSetup: { workshop: a1, onChoose: async () => {} },
  design: "tray", version: 1, material: "PLA", colour: "#887766", supports: false };
const panel = <PrintPanel {...props} />;
const button = (name: string) => screen.getByRole("button", { name });
async function click(name: string) {
  await waitFor(() => expect(button(name)).toBeEnabled());
  fireEvent.click(button(name));
}
function fixture(installed = ["OrcaSlicer", "Bambu Studio"]) {
  const requests: { path: string; body: unknown }[] = [];
  const petg = { name: "Generic PETG", material: "PETG", plates: ["Smooth", "Textured"] };
  const printers = [{ ...a1 }];
  vi.stubGlobal("fetch", vi.fn(async (path: string, options?: RequestInit) => {
    const body = options?.body && JSON.parse(String(options.body));
    requests.push({ path, body });
    const data = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printing") return data({ slicers: installed.map(id => ({ id, native: true })) });
    if (path.startsWith("/api/printers")) return data({ printers });
    if (path.endsWith("/open")) return data({ input: "3mf", options: [] });
    if (path.endsWith("/filaments")) return data({ filaments: [
      { name: "Basic PLA", material: "PLA", plates: ["Smooth"] },
      petg,
    ] });
    if (path.endsWith("/plates")) return data({ plates: [{ plate: 1, parts: [] }] });
    if (path.endsWith("/slice")) return data({ job: "job", filename: "Tray.gcode", seconds: 30, grams: 1, layers: 12, warnings: [] });
    throw Error(path);
  }));
  return { requests, printers, petg };
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

async function add(name: string, fine = false) {
  await click("Add printer");
  fireEvent.change(screen.getByLabelText("Printer name"), { target: { value: name } });
  if (fine) { await click("Slicer"); await click("Bambu Studio"); }
  await click("Printer"); await click(a1.name);
  if (fine) {
    await click("Nozzle"); await click("0.2 mm");
    await click("Material"); await click("PETG");
    await click("Build plate"); await click("Textured");
  }
  await click("Save profile");
}

it("saves two printers of the same model, applies the exact setup and leaves custom edits local", async () => {
  const { requests } = fixture();
  render(page);
  await add("Maya");
  await add("Blue", true);
  expect(requests.some(({path}) => path === "/api/printer" || path.endsWith("/slice"))).toBe(false);
  expect(requests).toContainEqual({ path: "/api/printing/filaments", body: { slicer: "Bambu Studio", printer: a1.name, nozzle: 0.2 } });
  cleanup();
  render(panel);
  await click("Slice settings");
  await click("Change setup");
  await click("Printer profile"); await click("Blue");
  await waitFor(() => expect(button("Filament profile")).toHaveTextContent("Generic PETG"));
  expect(button("Nozzle")).toHaveTextContent("0.2 mm");
  expect(button("Build plate")).toHaveTextContent("Textured");
  await click("Printer profile"); await click("Custom");
  await click("Material"); await click("PLA");
  await click("Printer profile"); await click("Maya");
  await waitFor(() => expect(button("Nozzle")).toHaveTextContent("0.4 mm"));
  await click("Printer profile"); await click("Blue");
  await click("Slice");
  await waitFor(() => expect(requests.find(({path}) => path.endsWith("/slice"))?.body).toMatchObject({
    printer: a1.name, slicer: "Bambu Studio", material: "PETG", nozzle: 0.2, filament_profile: "Generic PETG",
    plate_type: "Textured", colour: "#887766",
  }));
});

it("edits and removes profiles without silently substituting a missing nozzle", async () => {
  const { printers } = fixture();
  render(page);
  await add("Maya", true);
  await click("Edit Maya");
  fireEvent.change(screen.getByLabelText("Printer name"), { target: { value: "Gray" } });
  await click("Save profile");
  cleanup();
  printers[0]!.nozzles = [0.4];
  render(panel);
  await click("Printer profile"); await click("Gray");
  expect(await screen.findByText(/nozzle.*unavailable/i)).toBeVisible();
  expect(button("Slice")).toBeDisabled();
  cleanup();
  render(page);
  await click("Edit Gray"); await click("Delete profile"); await click("Delete Gray");
  expect(screen.queryByText("Gray")).toBeNull();
});

it("links only to missing slicers and finds a second installation on refresh", async () => {
  const installed = ["Bambu Studio"];
  fixture(installed);
  render(page);
  fireEvent.click(await screen.findByText("Set up OrcaSlicer"));
  expect(await screen.findByRole("link", { name: /Get OrcaSlicer/ })).toHaveAttribute("href", "https://github.com/OrcaSlicer/OrcaSlicer/releases/latest");
  expect(screen.queryByText("Get Bambu Studio")).toBeNull();
  installed.push("OrcaSlicer");
  await click("Refresh slicers");
  await waitFor(() => expect(screen.queryByText("Set up OrcaSlicer")).toBeNull());
  expect(button("Default slicer")).toHaveTextContent("Bambu Studio");
  await click("Default slicer");
  expect(await screen.findByText("OrcaSlicer")).toBeVisible();
});

it("keeps 3MF export and an installation guide in Prepare without an engine", async () => {
  fixture([]);
  render(panel);
  expect(await screen.findByRole("link", { name: /Get OrcaSlicer/ })).toBeVisible();
  expect(screen.getByRole("link", { name: /Get Bambu Studio/ })).toBeVisible();
  expect(screen.getByRole("link", { name: "Download 3MF" })).toBeVisible();
});

it("waits for the first native inspection when changing nozzle during loading", async () => {
  fixture();
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  let release!: () => void;
  let opens = 0;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (input === "/api/printing/open" && ++opens === 1) await new Promise<void>(resolve => { release = resolve; });
    return fallback(input, options);
  });
  render(panel);
  await waitFor(() => expect(opens).toBe(1));
  await click("Nozzle"); await click("0.2 mm");
  expect(opens).toBe(1);
  release();
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Nozzle")).toHaveTextContent("0.2 mm");
});

it("starts Prepare with the first saved setup and remembers a different A1 or Custom across sessions", async () => {
  fixture();
  render(page);
  await add("Maya");
  await add("Blue", true);
  cleanup();
  render(panel);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Printer profile")).toHaveTextContent("Maya");
  await click("Printer profile");
  const menu = within(screen.getByRole("group", { name: "Printer profile" }));
  expect(menu.getAllByRole("button").map(row => row.getAttribute("aria-label"))).toEqual(["Maya", "Blue", "Custom"]);
  expect(menu.getByRole("separator").nextElementSibling).toBe(button("Custom"));
  expect(button("Custom")).toHaveAccessibleDescription(/manually/);
  await click("Blue");
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  cleanup();
  render(panel);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Printer profile")).toHaveTextContent("Blue");
  expect(button("Slicer")).toHaveTextContent("Bambu Studio");
  expect(button("Nozzle")).toHaveTextContent("0.2 mm");
  expect(button("Filament profile")).toHaveTextContent("Generic PETG");
  expect(button("Build plate")).toHaveTextContent("Textured");
  await click("Printer profile"); await click("Custom");
  cleanup();
  render(panel);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Printer profile")).toHaveTextContent("Custom");
});

it("loads the saved setup on a new version but never overrides a different design printer", async () => {
  const { printers } = fixture();
  render(page);
  await add("Blue", true);
  cleanup();
  render(<PrintPanel {...props} initialPrinter={"model:" + a1.name} initialSlicer="Bambu Studio" />);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Printer profile")).toHaveTextContent("Blue");
  expect(button("Nozzle")).toHaveTextContent("0.2 mm");
  cleanup();
  const model = { ...a1, name: "Bambu Lab X2D" };
  printers.push(model);
  const onChoose = vi.fn(async () => {});
  render(<PrintPanel {...props} printerSetup={{ workshop: a1, model, onChoose }} />);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Printer profile")).toHaveTextContent("Custom");
  expect(button("Printer")).toHaveTextContent(model.name);
  expect(onChoose).not.toHaveBeenCalled();
});

it("picks up a profile made in Print while Prepare is open, and honours a manual slicer switch", async () => {
  fixture();
  const view = render(panel);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  view.rerender(<PrintPanel {...props} active={false} layout={() => null} />);
  const workshop = render(page);
  await add("Maya");
  workshop.unmount();
  view.rerender(panel);
  await waitFor(() => expect(button("Printer profile")).toHaveTextContent("Maya"));
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  view.rerender(<PrintPanel {...props} active={false} layout={() => null} />);
  const edit = render(page);
  await click("Edit Maya");
  fireEvent.change(screen.getByLabelText("Printer name"), { target: { value: "Gray" } });
  await click("Save profile");
  edit.unmount();
  view.rerender(panel);
  await waitFor(() => expect(button("Printer profile")).toHaveTextContent("Gray"));
  await click("Slicer"); await click("Bambu Studio");
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Slicer")).toHaveTextContent("Bambu Studio");
  expect(button("Printer profile")).toHaveTextContent("Custom");
});

it("keeps the setup across a slicer change, including the new slicer’s exact filament name", async () => {
  const { printers, petg } = fixture();
  render(page);
  await add("Maya", true);
  await click("Edit Maya");
  await waitFor(() => expect(button("Save profile")).toBeEnabled());
  printers[0]!.nozzles = [0.4];
  await click("Slicer"); await click("OrcaSlicer");
  expect(await screen.findByRole("alert")).toHaveTextContent(/nozzle/);
  expect(button("Save profile")).toBeDisabled();
  expect(button("Printer")).toHaveTextContent(a1.name);
  printers[0]!.nozzles = [0.4, 0.2];
  await click("Slicer"); await click("Bambu Studio");
  await waitFor(() => expect(button("Save profile")).toBeEnabled());
  petg.name = "Generic PETG @BBL A1";
  await click("Slicer"); await click("OrcaSlicer");
  await waitFor(() => expect(button("Save profile")).toBeEnabled());
  expect(button("Nozzle")).toHaveTextContent("0.2 mm");
  expect(button("Material")).toHaveTextContent("PETG");
  expect(button("Build plate")).toHaveTextContent("Textured");
  await click("Save profile");
  expect(button("Edit Maya")).toHaveTextContent("OrcaSlicer");
  expect(localStorage.getItem("open-maker.printer-profiles")).toContain(petg.name);
});

it("follows the Print default until pinned and supports unpinning without resetting fields", async () => {
  const { requests } = fixture();
  render(page);
  await add("Maya");
  await add("Blue", true);
  await click("Edit Maya");
  expect(button("Slicer")).toHaveTextContent("Use default");
  await click("Cancel");
  await click("Default slicer"); await click("Bambu Studio");
  cleanup();
  const view = render(<PrintPanel {...props} initialSlicer="OrcaSlicer" />);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(button("Printer profile")).toHaveTextContent("Maya");
  expect(button("Slicer")).toHaveTextContent("Bambu Studio");
  view.rerender(<PrintPanel {...props} active={false} layout={() => null} />);
  const workshop = render(page);
  await click("Default slicer"); await click("OrcaSlicer");
  await click("Edit Blue");
  expect(button("Slicer")).toHaveTextContent("Bambu Studio");
  await click("Slicer"); await click("Use default");
  await click("Save profile");
  workshop.unmount();
  view.rerender(panel);
  await waitFor(() => expect(button("Slicer")).toHaveTextContent("OrcaSlicer"));
  await click("Printer profile"); await click("Blue");
  await click("Slice");
  await waitFor(() => expect(requests.find(({path}) => path.endsWith("/slice"))?.body).toMatchObject({
    slicer: "OrcaSlicer", nozzle: 0.2, filament_profile: "Generic PETG", plate_type: "Textured",
  }));
});

it("keeps fields visible while checking a new slicer and never guesses a replacement filament", async () => {
  const { petg } = fixture();
  render(page);
  await add("Maya", true);
  await click("Edit Maya");
  await waitFor(() => expect(button("Save profile")).toBeEnabled());
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  vi.mocked(fetch).mockImplementation(async (input, init) => {
    if (String(input).startsWith("/api/printers")) await pending;
    return fallback(input, init);
  });
  await click("Slicer"); await click("OrcaSlicer");
  expect(button("Save profile")).toBeDisabled();
  expect(button("Printer")).toHaveTextContent(a1.name);
  expect(button("Nozzle")).toHaveTextContent("0.2 mm");
  expect(button("Filament profile")).toHaveTextContent("Generic PETG");
  expect(button("Filament profile")).toBeDisabled();
  expect(button("Build plate")).toHaveTextContent("Textured");
  petg.name = "Another PETG";
  release();
  expect(await screen.findByRole("alert")).toHaveTextContent("Generic PETG");
  expect(button("Save profile")).toBeDisabled();
  expect(button("Material")).toHaveTextContent("PETG");
  await click("Filament profile"); await click("Another PETG");
  expect(button("Build plate")).toHaveTextContent("Textured");
  expect(button("Save profile")).toBeEnabled();
});

it("recovers from no slicer, waits for the user's first printer and notices removal", async () => {
  const installed: string[] = [];
  const { requests } = fixture(installed);
  const onPlugins = vi.fn();
  const onChoose = vi.fn(async () => {});
  render(<PrintPanel {...props} printerSetup={{ workshop: null, onChoose }} onPlugins={onPlugins} />);
  await click("Open Plugins");
  expect(onPlugins).toHaveBeenCalledOnce();
  installed.push("OrcaSlicer");
  await click("Refresh slicers");
  expect(await screen.findByText("Choose one")).toBeVisible();
  expect(button("Slice")).toBeDisabled();
  expect(onChoose).not.toHaveBeenCalled();
  expect(requests.some(one => one.path.endsWith("/open"))).toBe(false);
  await click("Printer");
  await click(a1.name);
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(onChoose).toHaveBeenCalledOnce();
  expect(screen.queryByRole("button", { name: "Refresh slicers" })).toBeNull();
  await click("Slicer");
  const menu = screen.getByRole("group", { name: "Slicer" });
  const refresh = within(menu).getByRole("button", { name: "Refresh slicers" });
  expect(refresh).toHaveAccessibleDescription("Find installed slicers and reload their profiles.");
  installed.pop();
  await click("Refresh slicers");
  expect(await screen.findByRole("button", { name: "Open Plugins" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Slice" })).toBeNull();
  expect(screen.getByRole("link", { name: "Download 3MF" })).toBeVisible();
  expect(requests.some(one => one.path.endsWith("/slice"))).toBe(false);
});

it("retries failed discovery and reloads the same slicer's profiles", async () => {
  const { requests } = fixture(["Bambu Studio"]);
  vi.mocked(fetch).mockRejectedValueOnce(new Error("Offline"));
  render(panel);
  expect(await screen.findByRole("alert")).toBeVisible();
  await click("Refresh slicers");
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  await click("Slicer");
  await click("Refresh slicers");
  await waitFor(() => expect(button("Slice")).toBeEnabled());
  expect(requests.filter(one => one.path.endsWith("/open"))).toHaveLength(2);
  expect(requests.filter(one => one.path.endsWith("/filaments"))).toHaveLength(2);
});
