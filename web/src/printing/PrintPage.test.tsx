import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PrintPage } from "./PrintPage";
import { PrintPanel } from "./PrintPanel";

const a1 = { name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament" as const, nozzles: [0.4, 0.2] };
const page = <PrintPage onClose={() => {}} onPlugins={() => {}} />;
const panel = <PrintPanel printerSetup={{ workshop: a1, onChoose: async () => {} }}
  design="tray" version={1} material="PLA" colour="#887766" supports={false} />;
const button = (name: string) => screen.getByRole("button", { name });
async function click(name: string) {
  await waitFor(() => expect(button(name)).toBeEnabled());
  fireEvent.click(button(name));
}
function fixture(installed = ["OrcaSlicer", "Bambu Studio"]) {
  const requests: { path: string; body: unknown }[] = [];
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
      { name: "Generic PETG", material: "PETG", plates: ["Smooth", "Textured"] },
    ] });
    if (path.endsWith("/plates")) return data({ plates: [{ plate: 1, parts: [] }] });
    if (path.endsWith("/slice")) return data({ job: "job", filename: "Tray.gcode", seconds: 30, grams: 1, layers: 12, warnings: [] });
    throw Error(path);
  }));
  return { requests, printers };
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

it("links only to missing slicers and explains startup detection", async () => {
  const installed = ["Bambu Studio"];
  fixture(installed);
  render(page);
  fireEvent.click(await screen.findByText("Set up OrcaSlicer"));
  expect(screen.getByRole("link", { name: /Get OrcaSlicer/ })).toHaveAttribute("href", "https://github.com/OrcaSlicer/OrcaSlicer/releases/latest");
  expect(screen.queryByText("Get Bambu Studio")).toBeNull();
  expect(screen.getByText(/restart Open Maker/i)).toBeVisible();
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
