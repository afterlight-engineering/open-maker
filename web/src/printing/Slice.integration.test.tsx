import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { api } from "../api/client";
import { paint } from "../lib/colours";
import { isHosted, setHosted } from "../lib/hosted";
import { forget } from "../live/live";
import { BEFORE } from "../lib/first";
import type { StageProps } from "../viewer/Stage";

vi.mock("../viewer/Stage", () => ({ Stage: ({ colour, plate, sliced, overview }: StageProps) => <>
  <p data-plate={plate?.join(",")} data-colour={colour.hexes.join(",")} data-lid={colour.parts?.Lid?.hexes[0]}>Design preview</p>
  {sliced?.job ? <p>Showing layers</p> : null}
  {sliced && !sliced.job && !overview && <p>Loading on an empty plate</p>}
  {(overview || sliced?.arranged) && <p>Showing arranged parts</p>}
</> })); // jsdom has no WebGL

const printer = { name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament" };
const button = (name: string) => screen.findByRole("button", { name });

afterEach(() => {
  cleanup();
  forget();
  setHosted(false);
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

const press = async (name: string) => {
  if (name === "Slice" && !screen.queryByRole("button", { name })) await press("Slice settings");
  fireEvent.click(await button(name));
};
function openDesign(phone = false, chat = false, preflight = false, native = false, provider = "claude-code") {
  const hosted = isHosted();
  paint("tray", "#7fb8ad");
  const calls: { path: string; body: unknown }[] = [];
  const measured: number[] = [];
  localStorage.setItem("open-maker.design", "tray");
  vi.stubGlobal("innerWidth", phone ? 390 : 1440);
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: phone && query.includes("699px"), addEventListener() {}, removeEventListener() {} }));
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  const tray = { id: "tray", title: "Tray", made_at: "", shown: 4, versions: [{ number: 4, why: "", made_at: "" }] };
  const version = { design: "tray", number: 4, size_mm: [200, 80, 15], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } };
  const ai = { id: provider, name: provider === "open-maker" ? "Open Maker" : provider === "codex" ? "Codex" : "Claude Code", state: "ready", says: "", chosen: true, models: [], tried: true, version: "", model: "", worked_at: null };
  const x2d = { ...printer, name: "Bambu Lab X2D", slicer: "Bambu Studio" };
  let switched = false;
  let finishStoppedReply: (() => void) | undefined;
  vi.stubGlobal("fetch", vi.fn(async (path: string, options?: RequestInit) => {
    const data = (answer: unknown) => Response.json({ ok: true, data: answer });
    if (path.startsWith("/api/printing")) calls.push({ path, body: options?.body ? JSON.parse(String(options.body)) : null });
    if (native) {
      if (path === "/api/printing") return data({ slicers: ["OrcaSlicer", "Bambu Studio"].map(id => ({ id, native: true })) });
      if (path.startsWith("/api/printers?")) return data({ printers: [printer, x2d] });
      if (path === "/api/printing/filaments") return data({ filaments: [{ name: "Basic PLA", material: "PLA" }] });
      if (path === "/api/printing/plates") return data({ plates: [{ plate: 1, parts: [] }] });
      if (path === "/api/printer") calls.push({ path, body: options?.body });
    }
    if (path === "/api/printing") return data({ printers: [], slicers: [{ id: "fixture-slicer", allowed: true }] });
    if (path === "/api/printing/open") return data({ name: "Fixture slicer", version: "1", options: [], input: "3mf" });
    if (path === "/api/printing/slice") return data({ job: "fixture-job", filename: "Tray.gcode", seconds: 75, layers: 20, grams: 4, warnings: [] });
    if (path === "/api/moving") return data({ mesh: version.mesh, size_mm: [220, 88, 16.5] });
    if (path === "/api/health") return data({ ...BEFORE, hosted, printer, ...(chat ? { ais: [ai] } : {}), own_printers: switched ? { tray: x2d } : {} });
    if (path === "/api/ai/look" && chat) return data({ ais: [ai] });
    if (path === "/api/printers") return data({ printers: [printer] });
    if (path === "/api/designs/tray") return data({
      design: tray, version, talk: [], busy: false, permission: null,
    });
    if (path === "/api/stop") finishStoppedReply?.();
    if (path === "/api/say" && chat) {
      const sse = (name: string, body: object) => `event: ${name}\ndata: ${JSON.stringify(body)}\n\n`;
      const message = JSON.parse(String(options?.body)).message;
      if (["slice it", "stop", "trouble"].includes(message)) {
        const slice = sse("prepare", { design: tray.id, number: 4, edit: { slice: "selected" } });
        const start = sse("begun", { design: tray }) + slice;
        const end = sse("over", { design: tray, seconds: 1, next: [] });
        if (message === "stop") return new Response(new ReadableStream<Uint8Array>({ start(controller) {
          controller.enqueue(new TextEncoder().encode(start));
          finishStoppedReply = () => {
            controller.enqueue(new TextEncoder().encode(slice + end));
            controller.close();
          };
        } }));
        return new Response(start + (message === "trouble" ? sse("trouble", { message: "You stopped it." }) + slice : "") + end);
      }
      if (message === "Do it for X2D") {
        switched = true;
        return new Response(sse("begun", { design: tray }) + sse("printer", { design: tray.id, printer: x2d })
          + sse("over", { design: tray, seconds: 1, next: [] }));
      }
      const changed = message === "Make the tray taller" || (preflight && message.includes("Fits the printer") && message.includes("Small footprint"));
      const next = changed ? { ...tray, shown: 5, versions: [...tray.versions, { number: 5, why: "", made_at: "" }] } : tray;
      return new Response(sse("begun", { design: tray })
        + (changed
          ? sse("version", { design: next, version: { ...version, number: 5, size_mm: [200, 80, 40] } }) + sse("text", { piece: "The tray is taller." })
          : sse("text", { piece: "The current layer height is fine." }))
        + sse("over", { design: next, seconds: 1, next: [] }));
    }
    if (path === "/api/check") {
      const { number } = JSON.parse(String(options?.body));
      measured.push(number);
      return data({ rows: [
        { id: "fits", status: preflight && number === 4 ? "look" : "good", label: "Fits the printer", says: preflight && number === 4 ? "The tray is 12 mm too wide." : "The tray fits on the plate." },
        ...(preflight && number === 4 ? [{ id: "stands", status: "look", label: "Small footprint", says: "Only one corner rests on the bed." }] : []),
        ...(preflight ? [{ id: "solid", status: "good", label: "Closed all around", says: "The mesh is closed." }] : []),
      ] });
    }
    return data({ ais: [], designs: [], roots: [], files: [], deleted: [] });
  }));
  render(<App />);
  return { calls, measured };
}

const steps = () => screen.getByRole("navigation", { name: "Print steps" });
const step = (name: string) => within(steps()).getByRole("button", { name });

it("explains desktop slicing on the web and keeps the model downloads available", async () => {
  setHosted(true);
  const { calls } = openDesign();
  const app = await screen.findByRole("link", { name: "Download the desktop app" });
  expect(app).toHaveAttribute("href", "https://open-maker.app/home");
  expect(screen.getByText("Slice on your computer")).toBeVisible();
  expect(app.parentElement).toHaveTextContent("Download the desktop app and install OrcaSlicer or Bambu Studio.");
  expect(screen.getByRole("link", { name: "OrcaSlicer" })).toHaveAttribute("href", "https://github.com/OrcaSlicer/OrcaSlicer/releases/latest");
  expect(screen.getByRole("link", { name: "Bambu Studio" })).toHaveAttribute("href", "https://bambulab.com/en/download/studio");
  await press("Will it print?");
  expect(await screen.findByText("The tray fits on the plate.")).toBeVisible();
  await press("Download");
  const menu = within(screen.getByRole("group", { name: "Download" }));
  expect(menu.getByRole("link", { name: /3MF/ })).toHaveAttribute("href", "/api/designs/tray/4.3mf");
  expect(menu.getByRole("link", { name: /Download Open Maker/ })).toHaveAttribute("href", app.getAttribute("href"));
  expect(calls).toEqual([]);
});

it.each([false, true])("keeps the print steps and edited slice when the panel closes (phone %s)", async (phone) => {
  const fake = openDesign(phone);
  await screen.findByRole("navigation", { name: "Print steps" });
  expect(screen.queryByRole("link", { name: "Download the desktop app" })).toBeNull();
  expect(step("Adjust")).toHaveAttribute("aria-current", "step");
  expect(step("Preview")).toBeDisabled();
  fireEvent.click(step("Prepare"));
  const setup = await button("Slice settings");
  await waitFor(() => expect(setup).toBeEnabled());
  expect(step("Prepare")).toHaveAttribute("aria-current", "step");
  fireEvent.click(setup);
  await press("Reinforced");
  await press("Slice");
  await screen.findByText("Showing layers");
  expect(step("Preview")).toHaveAttribute("aria-current", "step");
  expect(screen.queryByRole("button", { name: "Preview layers" })).toBeNull();
  expect(within(steps()).getAllByRole("button").map((one) => one.textContent)).toEqual(["Adjust", "Prepare", "Preview"]);
  if (phone) {
    await press("Print");
    expect(screen.queryByText("Showing layers")).toBeNull();
  } else {
    await press("Fold Print away");
    expect(screen.queryByRole("region", { name: "Print" })).toBeNull();
    await press("Print");
    expect(screen.getByText("Showing layers")).toBeVisible();
  }
  expect(await screen.findByText("4 g")).toBeVisible();
  if (phone) expect(await button("Preview layers")).toBeVisible();
  expect(screen.getByRole("link", { name: "Download Tray.gcode" })).toHaveAttribute("href", "/api/printing/download?job=fixture-job");
  if (phone) await press("Preview layers");
  expect(await screen.findByText("Showing layers")).toBeVisible();
  expect(fake.calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  fireEvent.click(step("Prepare"));
  expect(await button("Reinforced")).toHaveAttribute("aria-pressed", "true");
  expect(step("Preview")).toBeEnabled();
  fireEvent.click(step("Adjust"));
  expect(step("Adjust")).toHaveAttribute("aria-current", "step");
  fireEvent.click(step("Prepare"));
  await press("Slice settings");
  expect(await button("Reinforced")).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(step("Preview"));
  await screen.findByText("Showing layers");
  fireEvent.click(step("Adjust"));
  fireEvent.click(step("Preview"));
  expect(await screen.findByText("Showing layers")).toBeVisible();
  expect(fake.calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  fireEvent.click(step("Prepare"));
  fireEvent.click(screen.getByRole("checkbox", { name: "Brim" }));
  expect(step("Preview")).toBeDisabled();
  await press("Slice");
  await screen.findByText("Showing layers");
  if (phone) await press("Print");
  expect(await screen.findByRole("link", { name: "Download Tray.gcode" })).toBeVisible();
  expect(fake.calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(2);
  expect(fake.calls.filter(({ path }) => path.endsWith("/send"))).toHaveLength(0);
});

it.each(["Undo", "Redo"])("leaves sliced layers when %s restores a manual edit on the same version", async (action) => {
  const { calls } = openDesign();
  const size = await screen.findByRole("slider", { name: "Size, slider" });
  fireEvent.change(size, { target: { value: "110" } });
  fireEvent.blur(size);
  await press(action === "Undo" ? "Reset" : "Undo");
  expect(size).toHaveValue("100");
  fireEvent.click(step("Prepare"));
  await waitFor(() => expect(step("Prepare")).toHaveAttribute("aria-current", "step"));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice");
  await screen.findByText("Showing layers");
  await press(action);
  expect(screen.queryByText("Showing layers")).toBeNull();
  expect(step("Adjust")).toHaveAttribute("aria-current", "step");
  expect(step("Preview")).toBeDisabled();
  expect(screen.getByRole("slider", { name: "Size, slider" })).toHaveValue("110");
  expect(screen.queryByRole("link", { name: "Download Tray.gcode" })).toBeNull();
  expect(calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
});

it("keeps Adjust independent of printers and saves only a design colour", async () => {
  const { calls } = openDesign();
  const viewer = await screen.findByText("Design preview");
  await press("More colours");
  const picker = screen.getByRole("dialog", { name: "Design colour" });
  expect(screen.queryByText(/SpoolmanDB|Filament brand|Material/)).toBeNull();
  const field = within(picker).getByRole("textbox", { name: "Number of the colour" });
  fireEvent.change(field, { target: { value: "#042f56" } });
  expect(viewer).toHaveAttribute("data-colour", "#042f56");
  expect(picker).toBeVisible();
  fireEvent.click(within(picker).getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(calls).toEqual([]);
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith("/paint"))).toBe(true));
  const request = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith("/paint"));
  expect(JSON.parse(String(request![1]!.body))).toEqual({ design: "tray", name: "#042F56", hex: "#042f56" });
});

it("keeps RGB fields, hex and the design in sync without saving invalid channels", async () => {
  openDesign();
  const viewer = await screen.findByText("Design preview");
  await press("More colours");
  const picker = within(screen.getByRole("dialog", { name: "Design colour" }));
  const hex = picker.getByRole("textbox", { name: "Number of the colour" });
  fireEvent.change(hex, { target: { value: "#042f56" } });
  const red = picker.getByRole("spinbutton", { name: "Red channel" });
  expect(red).toHaveValue(4);
  expect(picker.getByRole("spinbutton", { name: "Green channel" })).toHaveValue(47);
  expect(picker.getByRole("spinbutton", { name: "Blue channel" })).toHaveValue(86);
  for (const value of ["", "-1", "256", "1.5"]) {
    fireEvent.change(red, { target: { value } });
    fireEvent.blur(red);
    expect(red).toHaveValue(4);
    expect(viewer).toHaveAttribute("data-colour", "#042f56");
  }
  red.focus();
  fireEvent.change(red, { target: { value: "255" } });
  fireEvent.keyDown(red, { key: "Enter" });
  expect(hex).toHaveValue("#ff2f56");
  expect(viewer).toHaveAttribute("data-colour", "#ff2f56");
});

it("previews filament only in Print and keeps the design and unchanged layers when navigating back", async () => {
  openDesign();
  const viewer = await screen.findByText("Design preview");
  const original = viewer.getAttribute("data-colour");

  await press("Prepare");
  fireEvent.click(await within(await screen.findByRole("region", { name: "Print" })).findByRole("radio", { name: "Red" }));
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice");
  await screen.findByText("Showing layers");
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  fireEvent.click(step("Adjust"));
  expect(viewer.getAttribute("data-colour")).toBe(original);
  expect(screen.getByRole("radio", { name: "Teal" })).toBeChecked();
  await press("Prepare");
  await button("Slice settings");
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  expect(step("Preview")).toBeEnabled();
  fireEvent.click(screen.getByRole("radio", { name: "Orange" }));
  expect(step("Preview")).toBeDisabled();
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/paint"))).toHaveLength(0);
});

it("updates the print colour and drops stale layers if the design is repainted in Adjust", async () => {
  openDesign();
  const viewer = await screen.findByText("Design preview");
  await press("Prepare");
  fireEvent.click(await within(await screen.findByRole("region", { name: "Print" })).findByRole("radio", { name: "Red" }));
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice");
  await screen.findByText("Showing layers");
  fireEvent.click(step("Adjust"));
  expect(step("Preview")).toBeEnabled();
  fireEvent.click(screen.getByRole("radio", { name: "Orange" }));
  expect(step("Preview")).toBeDisabled();
  await press("Prepare");
  await button("Slice settings");
  expect(viewer).toHaveAttribute("data-colour", "#e98b2d");
  expect(screen.getByRole("radio", { name: "Orange" })).toBeChecked();
});

it("leaves a part’s own colour in place when previewing a print filament", async () => {
  const open = api.open;
  const request = vi.spyOn(api, "open").mockImplementationOnce(async (id) => {
    const whole = await open(id);
    whole.design.dressed = { Lid: { id: "", name: "Black", maker: "", material: "", line: "", finish: "", hexes: ["#3a3b3d"] } };
    whole.version!.mesh.parts = [{ name: "Lid", size_mm: [30, 20, 2], triangles: 0, lies_on: "", opens: null }];
    return whole;
  });
  try {
    openDesign();
    await press("Prepare");
    fireEvent.click(await within(await screen.findByRole("region", { name: "Print" })).findByRole("radio", { name: "Red" }));
    const viewer = screen.getByText("Design preview");
    expect(viewer).toHaveAttribute("data-colour", "#c0392b");
    expect(viewer).toHaveAttribute("data-lid", "#3a3b3d");
  } finally {
    request.mockRestore();
  }
});

it("shows a labelled build plate in Print and keeps it out of Adjust", async () => {
  openDesign();
  const adjust = await screen.findByRole("region", { name: "Adjust" });
  const viewer = screen.getByText("Design preview");
  expect(viewer).not.toHaveAttribute("data-plate");
  expect(screen.queryByText(/Build plate ·/)).toBeNull();
  fireEvent.click(within(adjust).getByRole("button", { name: "Print" }));
  expect(await screen.findByText("Build plate · Bambu Lab A1 · 256 × 256 mm")).toBeVisible();
  expect(viewer).toHaveAttribute("data-plate", "256,256,256");
  fireEvent.click(step("Adjust"));
  expect(viewer).not.toHaveAttribute("data-plate");
});

it.each([["desktop", false], ["phone", true]])("replaces Adjust with Print on %s without replacing the design preview", async (_, phone) => {
  openDesign(phone);
  if (phone) await press("Sizes and colour");
  const adjust = await screen.findByRole("region", { name: "Adjust" });
  const preview = screen.getByText("Design preview");
  await act(async () => { fireEvent.click(within(adjust).getByRole("button", { name: "Print" })); });
  const print = await screen.findByRole("region", { name: "Print" });

  expect(within(print).getByRole("heading", { name: "Print" })).toBeVisible();
  expect(await within(print).findByText("1 passed")).toBeVisible();
  const preflight = within(print).getByText("1 passed").closest("summary")!;
  expect(within(preflight).getByText("Print checks")).toBeVisible();
  expect(preflight.closest(".print-checks")).toHaveAttribute("data-passed", "true");
  expect(preflight.closest(".print-checks")?.nextElementSibling).toHaveClass("slice-buttons");
  expect(within(print).getByText("Fits the printer")).not.toBeVisible();
  fireEvent.click(preflight);
  expect(within(print).getByText("Fits the printer")).toBeVisible();
  expect(await within(print).findByRole("button", { name: "Printer" })).toBeVisible();
  expect(screen.queryByRole("region", { name: "Adjust" })).toBeNull();
  expect(screen.queryByRole("button", { name: "View code" })).toBeNull();
  expect(screen.getByText("Design preview")).toBe(preview);

  expect(screen.queryByRole("button", { name: "Back to Adjust" })).toBeNull();
  fireEvent.click(step("Adjust"));
  expect(screen.queryByRole("region", { name: "Print" })).toBeNull();
  expect(within(screen.getByRole("region", { name: "Adjust" })).getByRole("button", { name: "View code" })).toBeVisible();
  expect(screen.getByText("Design preview")).toBe(preview);
});

it.each([false, true])("shows the printer selected in chat and rechecks the same design (from settings %s)", async (fromSettings) => {
  const { calls, measured } = openDesign(false, true, false, true);
  await screen.findByRole("region", { name: "Adjust" });
  if (fromSettings) {
    await press("Print");
    await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
    expect(await button("Slicer")).toHaveTextContent("OrcaSlicer");
    await press("Slice settings");
  }
  const box = screen.getByRole("textbox", { name: "Your message" });
  fireEvent.change(box, { target: { value: "Do it for X2D" } });
  await act(async () => { fireEvent.keyDown(box, { key: "Enter" }); });
  await waitFor(() => expect(screen.getByRole("button", { name: "Printer" })).toHaveTextContent("Bambu Lab X2D"));
  expect(await button("Slicer")).toHaveTextContent("Bambu Studio");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  expect(measured).toEqual(fromSettings ? [4, 4] : [4]);
  expect(calls.filter(r => r.path.endsWith("/plates")).at(-1)?.body).toMatchObject({
    design: "tray", number: 4, printer: "Bambu Lab X2D", slicer: "Bambu Studio",
  });
  expect(calls.some(r => r.path === "/api/printer" || r.path.endsWith("/slice"))).toBe(false);
});

it("keeps Print open for chat advice and returns to Adjust when chat edits the design", async () => {
  openDesign(false, true);
  await screen.findByRole("region", { name: "Adjust" });
  await press("Print");
  await screen.findByRole("region", { name: "Print" });

  const say = async (text: string) => {
    const box = screen.getByRole("textbox", { name: "Your message" });
    fireEvent.change(box, { target: { value: text } });
    expect(box).toHaveValue(text);
    await act(async () => { fireEvent.keyDown(box, { key: "Enter" }); });
  };
  await say("What layer height should I use?");
  await screen.findByText("The current layer height is fine.");
  expect(screen.getByRole("region", { name: "Print" })).toBeVisible();

  await say("Make the tray taller");
  await screen.findByText("The tray is taller.");
  expect(await screen.findByRole("region", { name: "Adjust" })).toBeVisible();
  expect(screen.queryByRole("region", { name: "Print" })).toBeNull();
});

it.each([["desktop", false], ["phone", true]])("fixes a failed check in Print and slices the rechecked revision on %s", async (_, phone) => {
  const fake = openDesign(phone, true, true);
  if (phone) await press("Sizes and colour");
  await screen.findByRole("region", { name: "Adjust" });
  await press("Print");
  const print = await screen.findByRole("region", { name: "Print" });
  expect(await within(print).findByText("The tray is 12 mm too wide.")).toBeVisible();
  expect(within(print).getByText("The tray is 12 mm too wide.").closest("details")).toBeNull();
  expect(within(print).getByText("Closed all around")).not.toBeVisible();
  expect(within(print).getByText("Only one corner rests on the bed.")).toBeVisible();
  expect(within(print).getByText("2 to review").closest(".print-checks")).not.toHaveAttribute("data-passed", "true");
  fireEvent.click(within(print).getByText("1 passed").closest("summary")!);
  expect(within(print).getByText("Closed all around")).toBeVisible();
  const printerChoice = await within(print).findByRole("button", { name: /^Printer$/ });
  expect(printerChoice.compareDocumentPosition(within(print).getByRole("heading", { name: "Print checks" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(within(print).queryByRole("button", { name: "Change printer for this design" })).toBeNull();
  fireEvent.click(printerChoice);
  fireEvent.click(within(screen.getByRole("dialog", { name: "Choose a printer" })).getByRole("button", { name: printer.name }));
  expect(within(print).getByRole("button", { name: "Slice settings" })).toBeDisabled();

  fireEvent.click(within(print).getByRole("button", { name: "Ask to fix" }));
  expect(await within(print).findByText("2 passed")).toBeVisible();
  expect(screen.queryByRole("region", { name: "Adjust" })).toBeNull();
  expect(screen.queryByText("The tray is 12 mm too wide.")).toBeNull();
  expect(await within(print).findByRole("button", { name: "Slice settings" })).toBeEnabled();
  expect(fake.measured).toEqual([4, 5]);
  await press("Slice");
  await waitFor(() => expect(fake.calls.find(({ path }) => path === "/api/printing/slice")?.body).toMatchObject({ design: "tray", number: 5 }));
});

it.each([false, true])("puts the active sliced file before model downloads in Preview (phone %s)", async (phone) => {
  openDesign(phone);
  await screen.findByRole("navigation", { name: "Print steps" });
  fireEvent.click(step("Prepare"));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice settings");
  const original = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation((path, options) => path === "/api/printing/slice"
    ? Promise.resolve(Response.json({ ok: true, data: { job: "plate/2", filename: "Tray-plate-2.gcode.3mf", seconds: 75, layers: 20, grams: 4, warnings: [] } }))
    : original(path, options));
  await press("Slice");
  await screen.findByText("Showing layers");
  const downloads = () => within(screen.getByRole("group", { name: "Download" }));
  await press("Download");
  const links = downloads().getAllByRole("link");
  expect(links[0]).toHaveFocus();
  expect(links[0]).toHaveAttribute("download", "Tray-plate-2.gcode.3mf");
  expect(links[0]).toHaveAttribute("href", "/api/printing/download?job=plate%2F2");
  expect(links[1]).toHaveAttribute("download", "Tray-plate-2.gcode");
  expect(links[1]).toHaveAttribute("href", "/api/printing/download?job=plate%2F2&format=gcode");
  expect(links[2]).toHaveAttribute("href", "/api/designs/tray/4.3mf");
  expect(downloads().getByText("Model files")).toBeVisible();
  await press("Download");
  fireEvent.click(step("Prepare"));
  fireEvent.click(screen.getByRole("checkbox", { name: "Brim" }));
  if (phone) await press("Fold Print away");
  await press("Download");
  expect(downloads().getAllByRole("link")[0]).toHaveAttribute("href", "/api/designs/tray/4.3mf");
  expect(downloads().queryByText(/gcode/)).toBeNull();
});

it.each([[0.6, false], [0.8, false], [0.6, true]] as const)("checks the %s mm nozzle and queued edits before slicing (missing part %s)", async (nozzle, missing) => {
  const { calls } = openDesign(false, true, false, true);
  await screen.findByRole("region", { name: "Adjust" });
  const original = vi.mocked(fetch).getMockImplementation()!;
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    const data = (answer: unknown) => Response.json({ ok: true, data: answer });
    const path = String(input);
    if (path.startsWith("/api/printers?")) return data({ printers: [{ ...printer, nozzles: [0.4, 0.6] }] });
    if (path === "/api/printing/open") return data({ input: "3mf", options: [
      { key: "wall_loops", label: "Walls", group: "Walls", min: 1, max: 8, step: 1, unit: "" },
    ] });
    if (path === "/api/printing/plates") {
      const body = JSON.parse(String(options?.body));
      calls.push({ path, body });
      const layout = body.layout ?? [{ name: "Tray", x: 128, y: 128, plate: 1 }];
      const plates = Array.from({ length: layout.length }, (_, i) => ({ plate: i + 1, parts: ["Tray"], supports: false, brim: false }));
      const placements = layout.map(({ name, plate, x, y }: { name: string; plate: number; x: number; y: number }) =>
        ({ name, plate, center: [x, y, 7.5], size: [200, 80, 15], axes: [1, 2, 3] }));
      return data({ plates, arrangement: { size: printer.size, placements } });
    }
    if (path === "/api/say") {
      const event = (edit: object, number = 4) => `event: prepare\ndata: ${JSON.stringify({ design: "tray", number, edit })}\n\n`;
      const design = { id: "tray", title: "Tray", made_at: "", shown: 4, versions: [{ number: 4, why: "", made_at: "" }] };
      return new Response(`event: begun\ndata: ${JSON.stringify({ design })}\n\n`
        + event({ nozzle }) + event({ layout: { action: "add" } }) + event({ layout: { action: "duplicate" } })
        + event({ layout: { action: "move", object: missing ? "Lid" : "Tray", copy: 2, x: 110, y: 120 } })
        + (missing ? event({ slice: "all" }) : "")
        + event({ process: { wall_loops: 5 } }) + event({ process: { wall_loops: 6 } }, 3)
        + `event: over\ndata: ${JSON.stringify({ design, next: [], seconds: 1 })}\n\n`);
    }
    return original(input, options);
  });
  const box = screen.getByRole("textbox", { name: "Your message" });
  fireEvent.change(box, { target: { value: `Use a ${nozzle} mm nozzle, put a copy at 110,120 on another plate, use five walls` } });
  await act(async () => { fireEvent.keyDown(box, { key: "Enter" }); });
  if (missing) {
    expect(await screen.findByText(/Choose an object that’s on a plate/)).toBeVisible();
    expect(calls.some(({ path }) => path.endsWith("/slice"))).toBe(false);
    return;
  }
  if (nozzle === 0.8) {
    expect(await screen.findByText(/nozzle isn’t available/)).toBeVisible();
    expect(await button("Nozzle")).toHaveTextContent("0.4 mm");
    await press("Nozzle");
    await press("0.6 mm");
    expect(screen.queryByText(/nozzle isn’t available/)).toBeNull();
    expect(calls.some(({ path, body }) => path.endsWith("/plates") && Object.hasOwn(body as object, "layout"))).toBe(false);
    return;
  }
  expect(await screen.findByRole("slider", { name: "Walls, slider" })).toHaveValue("5");
  expect(calls.filter(({ path }) => path.endsWith("/plates")).at(-1)?.body).toMatchObject({
    nozzle: 0.6,
    layout: [{ name: "Tray", plate: 1, x: 128, y: 128 }, { name: "Tray", plate: 2, x: 110, y: 120 }],
  });
  expect(calls.some(({ path }) => path.endsWith("/slice"))).toBe(false);
});

it.each([false, true])("shows actual checks and the slice result in Chat without cancelling on a sheet switch (phone %s)", async (phone) => {
  const { calls } = openDesign(phone, true, false, true);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  let answer!: () => void;
  vi.mocked(fetch).mockImplementation(async (path, init) => {
    const data = (value: unknown) => Response.json({ ok: true, data: value });
    if (path === "/api/printing/open") return data({ input: "3mf", options: [
      { key: "layer_height", min: 0.08, max: 0.28 }, { key: "wall_loops" }, { key: "sparse_infill_density" },
    ] });
    if (path === "/api/printing/advice") {
      await new Promise<void>((resolve) => { answer = resolve; });
      return data({ use: "strong", reason: "Extra walls for the rim.",
        settings: { layer_height: "0.2", wall_loops: "4", sparse_infill_density: "40%" },
        checks: { plates: [{ contact_mm2: 122, steep_overhang_mm2: 12 }] } });
    }
    return fallback(path, init);
  });
  await screen.findByRole("navigation", { name: "Print steps" });
  fireEvent.click(step("Prepare"));
  const start = await button("Slice with Claude Code");
  await waitFor(() => expect(start).toBeEnabled());
  fireEvent.click(start);
  expect(await screen.findByRole("progressbar", { name: "Checking slice settings…" })).toBeVisible();
  if (phone) await press("Chat");
  const chat = within(await screen.findByRole("region", { name: "Chat" }));
  expect(await chat.findByText(/Checking.*bed contact.*overhangs/)).toBeVisible();
  expect(document.querySelector(".print-plate-caption")).not.toHaveTextContent(/AI/);
  await act(async () => answer());
  expect(await chat.findByText("Extra walls for the rim.")).toBeVisible();
  expect(chat.getByText(/4 walls.*40% infill/)).toBeVisible();
  expect(chat.getByText(/20 layers/)).toBeVisible();
  fireEvent.click(chat.getByText("Design checks"));
  expect(chat.getByText(/122 mm².*12 mm²/)).toBeVisible();
  expect(calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  fireEvent.click(step("Adjust"));
  expect(screen.queryByText("Extra walls for the rim.")).toBeNull();
});

it("closes a pending slice review on a size edit and requires a fresh request after Undo", async () => {
  openDesign(false, true, false, true);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const advice = vi.fn(() => Response.json({ ok: true, data: { use: "looks", reason: "Small details.",
    settings: { layer_height: "0.12", wall_loops: "2" } } }));
  let finish!: () => void;
  const pending = new Promise<void>(resolve => { finish = resolve; });
  vi.mocked(fetch).mockImplementation(async (url, options) => {
    if (url === "/api/printing/open") return Response.json({ ok: true, data: { input: "3mf", options: [{ key: "wall_loops" }] } });
    if (url !== "/api/printing/advice") return fallback(url, options);
    const response = advice();
    await pending;
    return response;
  });
  const request = "Check slice settings with Claude Code";
  await press(request);
  await waitFor(() => expect(advice).toHaveBeenCalledOnce());
  const size = screen.getByRole("slider", { name: "Size, slider" });
  fireEvent.change(size, { target: { value: "110" } });
  fireEvent.blur(size);
  await act(async () => finish());
  await press("Undo");
  const retry = await button(request);
  expect(advice).toHaveBeenCalledOnce();
  fireEvent.click(retry);
  expect(await within(screen.getByRole("region", { name: "Adjust" })).findByText(/0.12 mm layers/)).toBeVisible();
  expect(advice).toHaveBeenCalledTimes(2);
});

it("reviews slice settings inside Adjust and reuses the checked setup in Prepare", async () => {
  const { calls } = openDesign(false, true, false, true);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const advice = vi.fn(() => Response.json({ ok: true, data: { use: "looks", reason: "Small details.",
    settings: { layer_height: "0.12", wall_loops: "2" } } }));
  vi.mocked(fetch).mockImplementation(async (url, options) => {
    if (url === "/api/printing/open") return Response.json({ ok: true, data: { input: "3mf", options: [
      { key: "layer_height", min: 0.08, max: 0.28 }, { key: "wall_loops" }, { key: "sparse_infill_density" },
    ] } });
    return url === "/api/printing/advice" ? advice() : fallback(url, options);
  });
  const adjust = within(await screen.findByRole("region", { name: "Adjust" }));
  expect(advice).not.toHaveBeenCalled();
  fireEvent.click(await adjust.findByText("Check slice settings with Claude Code"));
  expect(await adjust.findByText(/0.12 mm layers/)).toBeVisible();
  expect(step("Adjust")).toHaveAttribute("aria-current", "step");
  expect(screen.getByText("Design preview")).not.toHaveAttribute("data-plate");
  expect(calls.some(({ path }) => path.endsWith("/slice") || path === "/api/printer")).toBe(false);
  fireEvent.click(step("Prepare"));
  const start = await button("Slice");
  await waitFor(() => expect(start).toBeEnabled());
  fireEvent.click(start);
  await screen.findByText("Showing layers");
  expect(advice).toHaveBeenCalledOnce();
  expect(calls.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ use: "looks" });
});

it.each(["accept", "decline", "expired", "switched"])("uses one deliberate click for the named CLI and never accepts another challenge (%s)", async (choice) => {
  const { calls } = openDesign(false, true, false, true, "codex");
  const confirm = vi.fn();
  vi.stubGlobal("confirm", confirm);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const requests: object[] = [];
  vi.mocked(fetch).mockImplementation(async (url, options) => {
    if (url === "/api/printing/open") return Response.json({ ok: true, data: { input: "3mf", options: [{ key: "wall_loops" }] } });
    if (url !== "/api/printing/advice") return fallback(url, options);
    requests.push(JSON.parse(String(options?.body)));
    if (requests.length === 1 || choice === "expired") return Response.json({ ok: false,
      error: { code: "confirm_advice", message: "Check your account.", fields: { provider: choice === "switched" ? "claude-code" : "codex", confirm_cli: "once" } } }, { status: 409 });
    return Response.json({ ok: true, data: { use: "looks", reason: "Fine detail.", settings: { layer_height: "0.12", wall_loops: "2" } } });
  });
  await screen.findByRole("navigation", { name: "Print steps" });
  fireEvent.click(step("Prepare"));
  const start = await button(choice === "decline" ? "Slice without AI" : "Slice with Codex");
  await waitFor(() => expect(start).toBeEnabled());
  expect(screen.getByText(/signed.in Codex account/)).toHaveTextContent(/measurements/);
  expect(requests).toHaveLength(0);
  fireEvent.click(start);
  if (choice === "expired" || choice === "switched") {
    await button("Retry with Codex");
    expect(calls.some(({ path }) => path.endsWith("/slice"))).toBe(false);
    fireEvent.click(await button("Slice without AI"));
  }
  await screen.findByText("Showing layers");
  expect(confirm).not.toHaveBeenCalled();
  expect(requests).toHaveLength(choice === "decline" ? 0 : choice === "switched" ? 1 : 2);
  if (requests.length) {
    expect(requests[0]).toMatchObject({ advice_provider: "codex" });
    expect(requests[0]).not.toHaveProperty("confirm_cli");
  }
  if (requests.length === 2) expect(requests[1]).toEqual({ ...requests[0], confirm_cli: "once" });
  expect(calls.find(({ path }) => path.endsWith("/slice"))?.body).toMatchObject({ use: choice === "accept" ? "looks" : "every_day" });
});

it.each([
  ["codex", "Slice with Codex"], ["codex", "Slice without AI"],
  ["open-maker", "Slice with Open Maker"], ["open-maker", "Slice without AI"],
])("shows local G-code differences and only reviews when chosen (%s, %s)", async (provider, action) => {
  openDesign(false, true, false, true, provider);
  const fallback = vi.mocked(fetch).getMockImplementation()!;
  const initial: object[] = [];
  const final: object[] = [];
  vi.mocked(fetch).mockImplementation(async (url, options) => {
    const data = (data: unknown) => Response.json({ ok: true, data });
    if (url === "/api/printing/open") return data({ input: "3mf", options: [{ key: "wall_loops" }] });
    if (url === "/api/printing/advice") {
      const request = JSON.parse(String(options?.body));
      if (!request.job) {
        initial.push(request);
        return data({ use: "looks", reason: "Fine detail.", settings: { layer_height: "0.12", wall_loops: "2" } });
      }
      final.push(request);
      return data({ note: "Review the extra wall." });
    }
    if (url === "/api/printing/slice") return data({
      job: "retained", filename: "Tray.gcode.3mf", seconds: 75, layers: 20, grams: 4, warnings: [],
      process: { wall_loops: 2 },
      readback: { status: "mismatch", issues: ["wall_loops"], layers: 20, settings: { wall_loops: 3 } },
    });
    return fallback(url, options);
  });
  await screen.findByRole("navigation", { name: "Print steps" });
  fireEvent.click(step("Prepare"));
  const start = await button(action);
  await waitFor(() => expect(start).toBeEnabled());
  expect(initial).toHaveLength(0);
  fireEvent.click(start);
  expect(await screen.findByText("Walls · requested 2, file 3")).toBeVisible();
  const withAI = action !== "Slice without AI";
  if (withAI) expect(await screen.findByText(/Review the extra wall\./)).toBeVisible();
  expect(initial).toMatchObject(withAI ? [{ advice_provider: provider }] : []);
  expect(final).toEqual(withAI ? [{ job: "retained", advice_provider: provider }] : []);
});

it("keeps the AI button out of Adjust when only a plugin is available", async () => {
  const { calls } = openDesign(false, true);
  const adjust = within(await screen.findByRole("region", { name: "Adjust" }));
  expect(await adjust.findByText(/AI settings need OrcaSlicer or Bambu Studio/)).toBeVisible();
  expect(adjust.queryByText(/Check slice settings with/)).toBeNull();
  expect(calls.every(one => one.path === "/api/printing")).toBe(true);
});


it("waits for a busy slicer without offering the unsliced design or starting a job", async () => {
  const { calls } = openDesign(false, false, false, true);
  const original = fetch;
  let attempts = 0;
  vi.stubGlobal("fetch", async (path: string, options?: RequestInit) => {
    if (path === "/api/printing/open" && ++attempts === 1) {
      return Response.json({ ok: false, error: { code: "slicer_busy", message: "This slicer is busy." } }, { status: 409 });
    }
    return original(path, options);
  });
  await press("Prepare");
  expect(await screen.findByText(/Waiting for the slicer/)).toBeVisible();
  expect(screen.queryByRole("link", { name: "Download 3MF" })).toBeNull();
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled(), { timeout: 3000 });
  expect(attempts).toBe(2);
  expect(calls.map(({ path }) => path)).not.toContain("/api/printing/slice");
});

it("opens a saved 3MF on the empty plate without replaying the design or slicing animation", async () => {
  openDesign(false, false, false, true);
  const original = fetch;
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  vi.stubGlobal("fetch", async (path: string, options?: RequestInit) => {
    const data = (answer: unknown) => Response.json({ ok: true, data: answer });
    if (path === "/api/printing/plates") return data({
      plates: [{ plate: 1, parts: [] }],
      arrangement: { size: printer.size, placements: [{ name: "Tray", plate: 1, center: [128, 128, 3], axes: [] }] },
    });
    if (path === "/api/printing/slice") return data({ ticket: "local" });
    if (path === "/api/printing/status") {
      if (JSON.parse(String(options?.body)).saved) await pending;
      return data({ state: "done", result: {
        saved: "file", job: "slice", filename: "Tray.gcode.3mf", seconds: 75, layers: 20, grams: 4, warnings: [],
      } });
    }
    return original(path, options);
  });
  await press("Prepare");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  await press("Slice");
  await screen.findByText("Showing layers", {}, { timeout: 3000 });
  cleanup();
  render(<App />);
  await screen.findByRole("progressbar", { name: "Opening saved slice…" });
  expect(screen.getByText("Loading on an empty plate")).toBeVisible();
  release();
  await screen.findByText("Showing layers");
  expect(screen.queryByText("Showing arranged parts")).toBeNull();
});

it.each(["saved_slice_changed", "temporary"])("only forgets a permanently rejected saved slice (%s)", async (code) => {
  openDesign(false, false, false, true);
  const original = fetch;
  const attempts: string[] = [];
  vi.stubGlobal("fetch", async (path: string, options?: RequestInit) => {
    const data = (data: unknown) => Response.json({ ok: true, data });
    if (path === "/api/printing/slice") return data({ ticket: "local" });
    if (path === "/api/printing/status") {
      const request = JSON.parse(String(options?.body));
      if (request.saved) {
        attempts.push(request.saved);
        if (attempts.length === 1) return Response.json({ ok: false, error: { code, message: "Cannot open this slice." } }, { status: 409 });
      }
      return data({ state: "done", result: {
        saved: "file", job: "slice", filename: "Tray.gcode.3mf", seconds: 75, layers: 20, grams: 4, warnings: [],
      } });
    }
    return original(path, options);
  });
  await press("Prepare");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  await press("Slice");
  await screen.findByText("Showing layers", {}, { timeout: 3000 });
  cleanup();
  render(<App />);
  await screen.findByText(/Cannot open this slice/);
  const saved = localStorage.getItem("open-maker.slicing.v1/tray/4");
  if (code === "temporary") expect(saved).toContain("file");
  else expect(saved).toBeNull();
  cleanup();
  render(<App />);
  if (code === "temporary") await waitFor(() => expect(attempts).toHaveLength(2));
  else await waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());
  expect(attempts).toEqual(code === "temporary" ? ["file", "file"] : ["file"]);
});

it("returns to the local Print page when the tab reloads", async () => {
  openDesign(false, false, false, true);
  await screen.findByRole("region", { name: "Adjust" });
  if (!screen.queryByRole("navigation", { name: "Open Maker" })) await press("Show the list");
  fireEvent.click(within(screen.getByRole("navigation", { name: "Open Maker" })).getByRole("button", { name: "Print" }));
  await screen.findByText("Slice on this computer");
  window.dispatchEvent(new Event("pagehide"));
  cleanup();
  render(<App />);
  expect(await screen.findByText("Slice on this computer")).toBeVisible();
});

it("reloads Prepare before slicing and remembers the settings page", async () => {
  openDesign(false, false, false, true);
  await press("Prepare");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  cleanup();
  render(<App />);
  await waitFor(() => expect(step("Prepare")).toHaveAttribute("aria-current", "step"));
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice settings");
  await button("Reinforced");
  cleanup();
  render(<App />);
  expect(await button("Reinforced")).toBeVisible();
  expect(step("Prepare")).toHaveAttribute("aria-current", "step");
});

it.each(["done", "expired", "stale"])("rejoins a running slice after page reload without sending a second job (%s)", async (outcome) => {
  openDesign(false, false, false, true);
  const original = fetch;
  let ready = false;
  const submit = vi.fn();
  const status = vi.fn();
  vi.stubGlobal("fetch", async (path: string, options?: RequestInit) => {
    const data = (answer: unknown) => Response.json({ ok: true, data: answer });
    if (path === "/api/printing/slice") {
      submit();
      return data({ ticket: "still-running" });
    }
    if (path === "/api/printing/status") {
      const request = JSON.parse(String(options?.body));
      status(request);
      if (request.saved) expect(request).toEqual({ design: "tray", number: 4, saved: "saved-output" });
      if (ready && outcome === "expired") return Response.json({ ok: false, error: { code: "unknown_slice", message: "This slicing job is no longer available." } }, { status: 404 });
      return data(ready ? { state: "done", result: {
        saved: "saved-output", job: "resumed", filename: "Tray.gcode", seconds: 75, layers: 20, grams: 4, warnings: [],
      } } : { state: "running" });
    }
    if (ready && outcome === "stale" && path === "/api/printing/filaments") return data({ filaments: [{ name: "Changed PLA", material: "PLA" }] });
    return original(path, options);
  });
  await press("Prepare");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice settings");
  await press("Reinforced");
  await press("Slice");
  await waitFor(() => expect(status).toHaveBeenCalledWith({ ticket: "still-running" }));
  cleanup();
  render(<App />);
  await waitFor(() => expect(step("Preview")).toHaveAttribute("aria-current", "step"));
  ready = true;
  if (outcome !== "done") {
    const message = outcome === "expired" ? /no longer available/ : /print setup changed/;
    expect(await screen.findByText(message, {}, { timeout: 3000 })).toBeVisible();
    expect(screen.queryByText("Showing layers")).toBeNull();
    expect(screen.queryByRole("link", { name: "Download Tray.gcode" })).toBeNull();
    expect(submit).toHaveBeenCalledTimes(1);
    return;
  }
  expect(await screen.findByText("Showing layers", {}, { timeout: 3000 })).toBeVisible();
  expect(screen.getByRole("link", { name: "Download Tray.gcode" })).toHaveAttribute("href", "/api/printing/download?job=resumed");
  expect(screen.getByText(/A1 · Reinforced/)).toBeVisible();
  expect(submit).toHaveBeenCalledTimes(1);
  expect(status).toHaveBeenLastCalledWith({ ticket: "still-running" });
  cleanup();
  sessionStorage.clear();
  expect(localStorage.getItem("open-maker.slicing.v1/tray/4")).toContain("saved-output");
  render(<App />);
  await waitFor(() => expect(status).toHaveBeenLastCalledWith({ design: "tray", number: 4, saved: "saved-output" }));
  expect(await screen.findByText("Showing layers", {}, { timeout: 2000 })).toBeVisible();
  expect(status).toHaveBeenLastCalledWith({ design: "tray", number: 4, saved: "saved-output" });
  fireEvent.click(step("Prepare"));
  await button("Reinforced");
  cleanup();
  render(<App />);
  await waitFor(() => expect(step("Prepare")).toHaveAttribute("aria-current", "step"));
  expect(await button("Reinforced")).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByText("Showing layers")).toBeNull();
  await waitFor(() => expect(step("Preview")).toBeEnabled());
  fireEvent.click(step("Adjust"));
  cleanup();
  status.mockClear();
  render(<App />);
  await waitFor(() => expect(step("Adjust")).toHaveAttribute("aria-current", "step"));
  expect(status).not.toHaveBeenCalled();
  expect(screen.queryByText("Showing layers")).toBeNull();
  fireEvent.click(step("Preview"));
  expect(await screen.findByText("Showing layers")).toBeVisible();
  expect(submit).toHaveBeenCalledTimes(1);
});


it("slices from chat once after Prepare checks the shown version", async () => {
  const { calls, measured } = openDesign(false, true, false, true);
  await screen.findByRole("region", { name: "Adjust" });
  const box = screen.getByRole("textbox", { name: "Your message" });
  fireEvent.change(box, { target: { value: "slice it" } });
  await act(async () => { fireEvent.keyDown(box, { key: "Enter" }); });
  expect(await screen.findByText("Showing layers")).toBeVisible();
  expect(measured).toEqual([4]);
  const submitted = calls.filter(r => r.path.endsWith("/slice"));
  expect(submitted).toHaveLength(1);
  expect(submitted[0]?.body).toMatchObject({ design: "tray", number: 4, printer: "Bambu Lab A1", slicer: "OrcaSlicer" });
  expect(calls.some(r => r.path.endsWith("/advice"))).toBe(false);
});

it.each(["stop", "trouble"])("discards pending and late slice requests after %s, then accepts a fresh request", async reason => {
  const { calls } = openDesign(false, true, false, true);
  await screen.findByRole("region", { name: "Adjust" });
  async function send(message: string) {
    const box = screen.getByRole("textbox", { name: "Your message" });
    fireEvent.change(box, { target: { value: message } });
    await act(async () => { fireEvent.keyDown(box, { key: "Enter" }); });
  }
  await send(reason);
  if (reason === "stop") {
    await act(() => new Promise((later) => setTimeout(later, 400))); // Stop ignores a double tap on Send.
    expect(calls.some(r => r.path.endsWith("/slice"))).toBe(false);
    await press("Stop");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Stop" })).toBeNull());
  }
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  expect(calls.filter(r => r.path.endsWith("/slice"))).toHaveLength(0);
  await send("slice it");
  expect(await screen.findByText("Showing layers")).toBeVisible();
  expect(calls.filter(r => r.path.endsWith("/slice"))).toHaveLength(1);
});
