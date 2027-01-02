import { atPercent, percentOf } from "../byhand/edits";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { App } from "../App";
import { BEFORE } from "../lib/first";
import { forget } from "../live/live";
import { PrintPanel } from "./PrintPanel";
import { PrintSidebar } from "./PrintSidebar";

vi.mock("../viewer/Stage", () => ({ Stage: () => null }));

const a1 = { name: "Bambu Lab A1", kind: "filament" as const, size: [256, 256, 256] };
const mini = { name: "Prusa MINI", kind: "filament", size: [180, 180, 180] };
const printerSetup = { workshop: a1, onChoose: async () => {} };
const props = { design: "tray", version: 4, material: "PLA", colour: "#e8e4d8", supports: false, printerSetup };
const devices = { printers: [], slicers: [{ id: "stand-in" }] };
const take = (name: string) => screen.findByRole("button", { name });
const click = async (name: string) => {
  if (name === "Slice" && !screen.queryByRole("button", { name })) {
    const next = await take("Slice settings");
    await waitFor(() => expect(next).toBeEnabled());
    fireEvent.click(next);
  }
  fireEvent.click(await take(name));
};

function fixture(mode = "") {
  const calls: string[] = [];
  const fetch = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(async (path) => {
    const call = path.replace("/api/printing", "");
    calls.push(call);
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printers") return ok({ printers: [a1, mini] });
    if (!call) return ok(mode === "empty" ? { printers: [], slicers: [] } : devices);
    if (call === "/open") return ok(mode === "missing" ? null : { name: "Stand-in", version: "1", input: "stl", options: [] });
    if (call === "/slice") return ok({ job: "first", filename: "Tray.gcode", seconds: 90, layers: 15, grams: 3.5, warnings: [] });
    throw new Error(call);
  });
  vi.stubGlobal("fetch", fetch);
  return { calls, fetch };
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  localStorage.clear();
  vi.unstubAllGlobals();
});

test.each(["empty", "missing"])("%s offers the saved version as a file", async (mode) => {
  const { calls } = fixture(mode);
  render(<PrintPanel {...props} />);
  if (mode === "missing") await click("Slice");
  expect(await screen.findByRole("link", { name: "Download 3MF" })).toHaveAttribute("href", "/api/designs/tray/4.3mf");
  expect(calls).not.toContain("/slice");
});

test("the selected material goes to the slicer and appears in the summary", async () => {
  const { fetch } = fixture();
  render(<PrintPanel {...props} />);
  await click("Material");
  await click("PETG");
  expect(await screen.findByRole("button", { name: "Material" })).toHaveTextContent("PETG");
  await click("Slice");
  expect(await screen.findByText(/PETG/)).toHaveTextContent("PETG");
  const request = fetch.mock.calls.find(([path]) => path.endsWith("/slice"));
  expect(JSON.parse(String(request?.[1]?.body))).toMatchObject({ material: "PETG" });
  await click("Edit slice settings");
  await click("Change setup");
  expect(await screen.findByRole("button", { name: "Material" })).toHaveTextContent("PETG");
});

test("shows the chosen colour without passing unsupported options to plugins", async () => {
  const { fetch } = fixture();
  render(<PrintPanel {...props} />);
  fireEvent.click(await screen.findByRole("radio", { name: "Red" }));
  expect(screen.getByRole("group", { name: "Colour" })).toHaveTextContent("Red");
  await click("Slice");
  expect(await screen.findByText(/Red/)).toBeVisible();
  const request = fetch.mock.calls.find(([path]) => path.endsWith("/slice"));
  expect(JSON.parse(String(request?.[1]?.body))).not.toHaveProperty("colour");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("says what to do when a plugin refuses a setup", async () => {
  const { fetch } = fixture();
  const original = fetch.getMockImplementation()!;
  fetch.mockImplementation((path, options) => path.endsWith("/slice")
    ? Promise.resolve(Response.json({ ok: false, error: { code: "printing_plugin_refused", message: "The slicer plugin couldn’t do that." } }, { status: 422 })) : original(path, options));
  render(<PrintPanel {...props} />);
  await click("Slice");
  expect(await screen.findByText(/Choose a matching printer and filament profile in the slicer/)).toBeVisible();
});

test("printer choices allow local slicing for either printer profile", async () => {
  fixture();
  render(<PrintPanel {...props} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await click("Printer");
  await click(mini.name);
  expect(await take("Slice settings")).toBeEnabled();
  await click("Printer");
  await click(a1.name);
  expect(await take("Slice settings")).toBeEnabled();
});

test("choosing a catalogue spool uses its actual material and colour without painting the design", async () => {
  const { fetch } = fixture();
  const spool = { id: "special", name: "Ocean", line: "CF", maker: "Example", material: "PETG-CF", hexes: ["#10527a"], finish: "" };
  const original = fetch.getMockImplementation()!;
  fetch.mockImplementation((path, options) => path === "/api/filaments" ? Promise.resolve(Response.json({ ok: true, data: { on: true, makers: [], mine: [spool], sources: [] } })) : original(path, options));
  render(<PrintPanel {...props} filaments />);
  await screen.findByText("My filaments");
  fireEvent.click(await screen.findByRole("radio", { name: "Ocean" }));
  expect(screen.getByRole("button", { name: "Material" })).toHaveTextContent("PETG-CF");
  expect(screen.getByRole("group", { name: "Colour" })).toHaveTextContent("Ocean");
  await click("Slice");
  expect(await screen.findByText(/PETG/)).toHaveTextContent("PETG-CF");
  const request = fetch.mock.calls.find(([path]) => path.endsWith("/slice"));
  expect(JSON.parse(String(request?.[1]?.body))).toMatchObject({ material: "PETG-CF" });
  expect(fetch.mock.calls.some(([path]) => path.endsWith("/paint"))).toBe(false);
});

test("a custom design material remains available after switching", async () => {
  fixture();
  render(<PrintPanel {...props} material="PLA Matte" />);
  await click("Material");
  await click("ABS");
  await click("Material");
  await click("PLA Matte");
  expect(await screen.findByRole("button", { name: "Material" })).toHaveTextContent("PLA Matte");
});

test("an unsupported profile offers a model download until the slice succeeds", async () => {
  const { calls, fetch } = fixture();
  const original = fetch.getMockImplementation()!;
  fetch.mockImplementation((path, options) => path.endsWith("/slice") && JSON.parse(String(options?.body)).material === "PETG"
    ? Promise.resolve(Response.json({ ok: false, error: { message: "No profile for PETG." } }))
    : original(path, options));
  render(<PrintPanel {...props} />);
  await click("Material");
  await click("PETG");
  await click("Slice");
  expect(await screen.findByRole("alert")).toHaveTextContent("No profile for PETG.");
  expect(screen.queryByRole("button", { name: "Print" })).toBeNull();
  expect(calls).not.toContain("/send");
  expect(await screen.findByRole("link", { name: "Download 3MF" })).toBeVisible();
  await click("Change setup");
  await click("Material");
  await click("PLA");
  await click("Slice");
  expect(await screen.findByRole("link", { name: "Download Tray.gcode" })).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
  expect(calls).not.toContain("/send");
});

test.each(["Width", "Size"])("Returning to Adjust saves the changed %s and only offers the new slice with the latest settings", async (label) => {
  const { fetch } = fixture();
  const original = fetch.getMockImplementation()!;
  localStorage.setItem("open-maker.design", "tray");
  vi.stubGlobal("innerWidth", 1440);
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  const widths = [40];
  let edits = atPercent(100);
  const whole = () => {
    const number = widths.length;
    const wide = widths[number - 1]!;
    return {
      design: { id: "tray", title: "Tray", made_at: "", shown: number, versions: widths.map((_, at) => ({ number: at + 1, made_at: "", why: "" })) },
      version: { design: "tray", number, edits, sizes: { wide: label === "Width" ? wide : 40 }, size_mm: [wide, 30, 10], schema: { wide: { value: 40, min: 20, max: 80, step: 1, label: "Width" } },
        notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [[wide, 0, 0]], indices: [] } },
      talk: [], busy: false, permission: null,
    };
  };
  const ok = (data: unknown) => Response.json({ ok: true, data });
  fetch.mockImplementation(async (path, options) => {
    const body = options?.body ? JSON.parse(String(options.body)) : null;
    if (path === "/api/health") return ok({ ...BEFORE, hosted: false, printer: a1 });
    if (path === "/api/designs/tray") return ok(whole());
    if (path === "/api/resize") {
      edits = body.edits ?? [];
      widths.push(label === "Width" ? body.sizes.wide : 40 * percentOf(edits) / 100);
      return ok(whole());
    }
    if (path === "/api/check") return ok({ rows: [{ id: "fits", status: "good", label: "Fits the printer", says: "Fits" }] });
    if (path === "/api/printing/slice") {
      const grams = widths[body.number - 1]! / 10 + (body.use === "strong" ? 1 : 0);
      return ok({ filename: "Tray.gcode", job: `tray-${body.number}-${body.use}`, seconds: 100, grams, layers: 20, warnings: [] });
    }
    if (path.startsWith("/api/print")) return original(path, options);
    return ok({ ais: [], designs: [], roots: [], files: [], deleted: [], printers: [], mesh: null });
  });
  try {
    render(<App />);
    await click("Print");
    await click("Slice");
    expect(await screen.findByText("4 g")).toBeVisible();
    await click("Adjust");
    const slider = await screen.findByRole("slider", { name: new RegExp(label) });
    fireEvent.pointerDown(slider);
    fireEvent.change(slider, { target: { value: label === "Width" ? "70" : "175" } });
    fireEvent.pointerUp(slider);
    expect(await take("Preview")).toBeDisabled();
    await click("Print");
    await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
    expect(screen.queryByText("4 g")).toBeNull();
    expect(widths).toEqual([40, 70]);
    await click("Slice");
    expect(await screen.findByText("7 g")).toBeVisible();
    await click("Edit slice settings");
    await click("Reinforced");
    await click("Slice");
    expect(await screen.findByText("8 g")).toBeVisible();
    expect(screen.getByRole("link", { name: "Download Tray.gcode" })).toHaveAttribute("href", "/api/printing/download?job=tray-2-strong");
    const bodies = (suffix: string) => fetch.mock.calls.filter(([path]) => path.endsWith(suffix)).map(([, options]) => JSON.parse(String(options?.body)));
    expect(bodies("/slice").map(({ number, use }) => [number, use])).toEqual([[1, "every_day"], [2, "every_day"], [2, "strong"]]);
    expect(bodies("/send")).toEqual([]);
  } finally {
    cleanup();
    forget();
    localStorage.clear();
  }
});

test("a late reply for the previous revision cannot replace the current estimate", async () => {
  const { fetch } = fixture();
  const original = fetch.getMockImplementation()!;
  let resolve!: (response: Response) => void;
  const late = new Promise<Response>((accept) => { resolve = accept; });
  fetch.mockImplementation((path, options) =>
    path.endsWith("/slice") && JSON.parse(String(options?.body)).number === 4 ? late : original(path, options));
  const panel = (number: number) => (
    <PrintSidebar printerSetup={printerSetup} version={{ design: "tray", number, size_mm: [10 * number, 30, 10], sizes: { wide: 10 * number }, schema: {},
      notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } }}
      unsaved={null} onBack={vi.fn()} onFold={vi.fn()}
      checks={{ rows: [{ id: "fits", label: "Fits", status: "good", says: "" }], busy: false, onCheck: vi.fn(), onFix: vi.fn() }} />
  );
  const view = render(panel(4));
  await click("Slice");
  await waitFor(() => expect(fetch.mock.calls.some(([path]) => path.endsWith("/slice"))).toBe(true));
  view.rerender(panel(5));
  await click("Slice");
  expect(await screen.findByText("3.5 g")).toBeVisible();
  await act(async () => resolve(Response.json({ ok: true, data: { job: "old", seconds: 900, layers: 99, grams: 80, warnings: [] } })));
  expect(screen.queryByText("80 g")).toBeNull();
  expect(screen.getByText("3.5 g")).toBeVisible();
});

test("opens the latest slice in the viewer and keeps the download available", async () => {
  const { calls } = fixture();
  const preview = vi.fn();
  render(<PrintPanel {...props} onPreview={preview} />);
  await click("Slice");
  await take("Preview layers");
  expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ job: "first", plate: [256, 256, 256], colour: props.colour }));
  await click("Edit slice settings");
  expect(preview).toHaveBeenLastCalledWith(null);
  expect(calls.filter((call) => call === "/slice")).toHaveLength(1);
  expect(calls).not.toContain("/send");
});

test.each(["", "Bambu Studio"])("defaults to OrcaSlicer only without a slicer choice (%s)", async (initialSlicer) => {
  const { fetch } = fixture();
  fetch.mockResolvedValueOnce(Response.json({ ok: true, data: {
    printers: devices.printers, slicers: [{ id: "OrcaSlicer" }, { id: "Bambu Studio" }],
  } }));
  render(<PrintPanel {...props} initialSlicer={initialSlicer} />);
  expect(await take("Slicer")).toHaveTextContent(initialSlicer || "OrcaSlicer");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  expect(fetch.mock.calls.map(([path]) => path)).toEqual(["/api/printing", "/api/printers"]);
});

test("waits for valid design checks before allowing a download and invalidates a changed colour", async () => {
  fixture();
  const { rerender } = render(<PrintPanel {...props} />);
  await click("Slice");
  expect(await screen.findByRole("link", { name: "Download Tray.gcode" })).toBeVisible();
  rerender(<PrintPanel {...props} sliceBlocked />);
  expect(screen.queryByRole("link")).toBeNull();
  rerender(<PrintPanel {...props} />);
  expect(await screen.findByRole("link", { name: "Download Tray.gcode" })).toBeVisible();
  rerender(<PrintPanel {...props} colour="#ff0000" />);
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByText("3.5 g")).toBeNull();
});

test("the main action reuses an unchanged slice after reviewing setup, until a setting changes", async () => {
  const { calls } = fixture();
  render(<PrintPanel {...props} />);
  await click("Slice");
  await click("Edit slice settings");
  await click("Change setup");
  await click("Download sliced file");
  expect(await screen.findByRole("link", { name: "Download Tray.gcode" })).toBeVisible();
  expect(calls.filter((call) => call === "/slice")).toHaveLength(1);
  await click("Edit slice settings");
  fireEvent.click(screen.getByRole("checkbox", { name: "Brim" }));
  await click("Slice");
  await take("Edit slice settings");
  expect(calls.filter((call) => call === "/slice")).toHaveLength(2);
  expect(calls).not.toContain("/send");
});

test("returning from Plugins replaces a disabled slicer without a manual refresh", async () => {
  const { fetch } = fixture();
  const page = render(<PrintPanel {...props} />);
  expect(await take("Slicer")).toHaveTextContent("stand-in");
  page.rerender(<PrintPanel {...props} active={false} />);
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, options) => path === "/api/printing"
    ? Response.json({ ok: true, data: { slicers: [{ id: "stand-in", allowed: false }, { id: "replacement" }] } })
    : base(path, options));
  page.rerender(<PrintPanel {...props} />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Slicer" })).toHaveTextContent("replacement"));
});

test("changing AI cancels the review and waits for another click", async () => {
  const { fetch } = fixture();
  const base = fetch.getMockImplementation()!;
  const reviews: string[] = [];
  let aborted = false;
  fetch.mockImplementation(async (path, options) => {
    if (path === "/api/printing/slice") return Response.json({ ok: true, data: {
      job: "first", filename: "Tray.gcode", seconds: 90, layers: 15, grams: 3.5, warnings: [],
      readback: { status: "match", issues: [], settings: {}, layers: 15 },
    } });
    if (path === "/api/printing/advice") {
      reviews.push(JSON.parse(String(options?.body)).advice_provider);
      if (reviews.length === 1) return new Promise<Response>((_, reject) => options?.signal?.addEventListener("abort", () => {
        aborted = true;
        reject(new DOMException("Cancelled", "AbortError"));
      }));
      return Response.json({ ok: true, data: { note: "Review finished." } });
    }
    return base(path, options);
  });
  const page = render(<PrintPanel {...props} aiReady provider="codex" />);
  await click("Slice");
  await click("Review G-code summary with Codex");
  await screen.findByText(/Checking the G-code summary with Codex/);
  page.rerender(<PrintPanel {...props} aiReady provider="claude-code" />);
  expect(aborted).toBe(true);
  expect(screen.queryByText(/Checking the G-code summary/)).toBeNull();
  expect(reviews).toEqual(["codex"]);
  await click("Review G-code summary with Claude Code");
  expect(await screen.findByText(/Review finished/)).toBeVisible();
  expect(reviews).toEqual(["codex", "claude-code"]);
});

test("offers only the finished file, after waiting for the local slicer", async () => {
  const { fetch } = fixture();
  const base = fetch.getMockImplementation()!;
  let polls = 0;
  fetch.mockImplementation(async (path, options) => {
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printing/slice") return ok({ ticket: "local" });
    if (path === "/api/printing/status") return ok(++polls === 1 ? { state: "running" } : { state: "done", result: {
      job: "tray/4+test", filename: "Tray.gcode.3mf", seconds: 75, layers: 14, grams: 2, warnings: [],
    } });
    return base(path, options);
  });
  render(<PrintPanel {...props} />);
  await click("Slice");
  expect(await screen.findByRole("progressbar")).toBeVisible();
  expect(screen.queryByRole("link", { name: /Download/ })).toBeNull();
  const link = await screen.findByRole("link", { name: "Download Tray.gcode.3mf" }, { timeout: 3000 });
  expect(link).toHaveAttribute("href", "/api/printing/download?job=tray%2F4%2Btest");
  expect(link).toHaveAttribute("download", "Tray.gcode.3mf");
  expect(screen.getByRole("link", { name: "Download G-code" })).toHaveAttribute("href", "/api/printing/download?job=tray%2F4%2Btest&format=gcode");
  expect(polls).toBe(2);
  const bodies = (path: string) => fetch.mock.calls.filter(([url]) => url === path).map(([, options]) => JSON.parse(String(options?.body)));
  expect(bodies("/api/printing/slice")).toEqual([expect.objectContaining({ background: true, printer: "Bambu Lab A1" })]);
  expect(bodies("/api/printing/status")).toEqual([{ ticket: "local" }, { ticket: "local" }]);
});

test("a failed background slice keeps the settings and never offers a toolpath", async () => {
  const { fetch } = fixture();
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, options) => {
    const ok = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printing/slice") return ok({ ticket: "local" });
    if (path === "/api/printing/status") return ok({ state: "failed", error: { code: "failed", message: "No paths found." } });
    return base(path, options);
  });
  render(<PrintPanel {...props} />);
  await click("Slice");
  expect(await screen.findByRole("alert")).toHaveTextContent("No paths found.");
  expect(await take("Slice")).toBeEnabled();
  expect(screen.queryByRole("link", { name: /gcode/ })).toBeNull();
});

test("stops waiting when the design closes", async () => {
  const { fetch } = fixture();
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, options) => path.endsWith("/slice")
    ? Response.json({ ok: true, data: { ticket: "local" } }) : base(path, options));
  const view = render(<PrintPanel {...props} />);
  await click("Slice");
  await screen.findByRole("progressbar");
  view.unmount();
  await new Promise((done) => setTimeout(done, 600));
  expect(fetch.mock.calls.some(([path]) => path.endsWith("/status"))).toBe(false);
  expect(sessionStorage.getItem("open-maker.slicing.v1/tray/4")).toContain('"ticket":"local"');
});

test("changing the workshop printer discards layers and estimates made for the previous bed", async () => {
  fixture();
  const view = render(<PrintPanel {...props} />);
  await click("Slice");
  await screen.findByRole("link", { name: "Download Tray.gcode" });
  view.rerender(<PrintPanel {...props} printerSetup={{ ...printerSetup, workshop: { ...mini, kind: "filament" } }} />);
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByText("3.5 g")).toBeNull();
  await waitFor(() => expect(screen.getByRole("button", { name: "Printer" })).toHaveTextContent(mini.name));
});

test("a slicer result without a file cannot open Preview", async () => {
  const { fetch } = fixture();
  const base = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, options) => path.endsWith("/slice")
    ? Response.json({ ok: true, data: { job: "old", seconds: 75, layers: 14, grams: 2, warnings: [] } }) : base(path, options));
  render(<PrintPanel {...props} />);
  await click("Slice");
  expect(await screen.findByRole("alert")).toHaveTextContent("usable file");
  expect(screen.queryByRole("link", { name: /gcode/ })).toBeNull();
});

test("without a slicer, offers the design download and leaves out unusable controls", async () => {
  fixture("empty");
  render(<PrintPanel {...props} />);
  expect(await screen.findByRole("link", { name: "Download 3MF" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Slice settings" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Material" })).toBeNull();
});

test("offers the arranged model when a plugin can only slice one STL", async () => {
  fixture();
  render(<PrintPanel {...props} multipart />);
  await waitFor(() => expect(screen.getByRole("button", { name: "Printer" })).toHaveTextContent(a1.name));
  await click("Slice settings");
  expect(await screen.findByText(/separate parts/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Slice" })).toBeDisabled();
  expect(screen.getByRole("link", { name: "Download 3MF" })).toHaveAttribute("href", "/api/designs/tray/4.3mf");
});

test("keeps the slicer’s bed note expandable next to the plate and other warnings visible", async () => {
  const { fetch } = fixture();
  const original = fetch.getMockImplementation()!;
  fetch.mockImplementation(async (path, options) => {
    const response = await original(path, options);
    if (!path.endsWith("/slice")) return response;
    const body = await response.json();
    body.data.warnings = ["High bed temperature. OrcaSlicer set the Textured PEI Plate to 65 °C for PLA.", "Check the supports"];
    return Response.json(body);
  });
  render(<PrintPanel {...props} />);
  await click("Slice");
  const note = await screen.findByText(/Bed temperature · 65 °C/);
  expect(note.closest("details")).not.toHaveAttribute("open");
  expect(screen.getByRole("alert")).toHaveTextContent("Check the supports");
  fireEvent.click(note);
  expect(screen.getByText(/OrcaSlicer set the Textured/)).toBeVisible();
  await click("Review plate and filament");
  expect(await take("Download sliced file")).toBeEnabled();
});

test.each(["empty", "plugin"])("explains missing desktop slicers before asking AI (%s)", async mode => {
  const { calls } = fixture(mode);
  const activity = vi.fn();
  render(<PrintPanel {...props} reviewing aiReady onActivity={activity} />);
  await waitFor(() => expect(activity).toHaveBeenCalledWith(expect.objectContaining({
    status: expect.stringContaining("AI settings need OrcaSlicer or Bambu Studio"),
  })));
  expect(calls).not.toContain("/advice");
});

test("uses the estimated volume only as guidance until a printer is selected", async () => {
  fixture("empty");
  render(<PrintSidebar printerSetup={{ workshop: null, onChoose: vi.fn() }}
    version={{ design: "tray", number: 1, size_mm: [30, 20, 10], sizes: {}, schema: {},
      notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } }}
    unsaved={null} onBack={vi.fn()} onFold={vi.fn()}
    checks={{ rows: [{ id: "fits", label: "Fits", status: "good", says: "" },
      { id: "solid", label: "Closed", status: "good", says: "" }], busy: false, onCheck: vi.fn(), onFix: vi.fn() }} />);
  expect(await screen.findByText(/Fit is estimated using a 256 × 256 × 256 mm/)).toBeVisible();
  expect(screen.getByText("1 passed")).toBeVisible();
  expect(screen.queryByText("Fits")).toBeNull();
});

test("returning from Plugins picks up only approved slicers without opening one", async () => {
  const { fetch, calls } = fixture("empty");
  const view = render(<PrintPanel {...props} onPlugins={vi.fn()} />);
  await click("Open Plugins");
  view.rerender(<PrintPanel {...props} active={false} />);
  fetch.mockResolvedValueOnce(Response.json({ ok: true, data: { slicers: [
    { id: "off", allowed: false }, { id: "enabled", allowed: true },
  ] } }));
  view.rerender(<PrintPanel {...props} />);
  expect(await take("Slicer")).toHaveTextContent("enabled");
  expect(calls).not.toContain("/open");
});
