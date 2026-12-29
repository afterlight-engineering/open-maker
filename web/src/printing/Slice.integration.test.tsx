import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App } from "../App";
import { api } from "../api/client";
import { BEFORE } from "../lib/first";
import type { StageProps } from "../viewer/Stage";

vi.mock("../viewer/Stage", () => ({ Stage: ({ colour, plate, sliced, onCloseSlice }: StageProps) => <>
  <p data-plate={plate?.join(",")} data-colour={colour.hexes.join(",")} data-lid={colour.parts?.Lid?.hexes[0]}>Design preview</p>
  {sliced ? <button onClick={onCloseSlice}>Close layers</button> : null}
</> })); // jsdom has no WebGL

const printer = { name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament" };
const button = (name: string) => screen.findByRole("button", { name });

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

const press = async (name: string) => {
  if (name === "Slice" && !screen.queryByRole("button", { name })) await press("Slice settings");
  fireEvent.click(await button(name));
};
function openDesign(phone = false, chat = false, preflight = false) {
  const calls: { path: string; body: unknown }[] = [];
  const measured: number[] = [];
  localStorage.setItem("open-maker.design", "tray");
  vi.stubGlobal("innerWidth", phone ? 390 : 1440);
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: phone && query.includes("699px"), addEventListener() {}, removeEventListener() {} }));
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  const tray = { id: "tray", title: "Tray", made_at: "", shown: 4, versions: [{ number: 4, why: "", made_at: "" }] };
  const version = { design: "tray", number: 4, size_mm: [200, 80, 15], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } };
  const ai = { id: "claude-code", name: "Claude Code", state: "ready", says: "", chosen: true, models: [], tried: true, version: "", model: "", worked_at: null };
  vi.stubGlobal("fetch", vi.fn(async (path: string, options?: RequestInit) => {
    const data = (answer: unknown) => Response.json({ ok: true, data: answer });
    if (path.startsWith("/api/printing")) calls.push({ path, body: options?.body ? JSON.parse(String(options.body)) : null });
    if (path === "/api/printing") return data({ printers: [], slicers: [{ id: "fixture-slicer", allowed: true }] });
    if (path === "/api/printing/open") return data({ name: "Fixture slicer", version: "1", options: [], input: "3mf" });
    if (path === "/api/printing/slice") return data({ job: "fixture-job", filename: "Tray.gcode", seconds: 75, layers: 20, grams: 4, warnings: [] });
    if (path === "/api/health") return data({ ...BEFORE, hosted: false, printer, ...(chat ? { ais: [ai] } : {}) });
    if (path === "/api/ai/look" && chat) return data({ ais: [ai] });
    if (path === "/api/printers") return data({ printers: [printer] });
    if (path === "/api/designs/tray") return data({
      design: tray, version, talk: [], busy: false, permission: null,
    });
    if (path === "/api/say" && chat) {
      const sse = (name: string, body: object) => `event: ${name}\ndata: ${JSON.stringify(body)}\n\n`;
      const message = JSON.parse(String(options?.body)).message;
      const changed = message === "Make the tray taller" || (preflight && message.includes("Fits the printer"));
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

it.each([false, true])("keeps the print steps and edited slice when the panel closes (phone %s)", async (phone) => {
  const fake = openDesign(phone);
  await screen.findByRole("navigation", { name: "Print steps" });
  expect(step("Adjust")).toHaveAttribute("aria-current", "step");
  expect(step("Layers")).toBeDisabled();
  fireEvent.click(step("Prepare"));
  const setup = await button("Slice settings");
  await waitFor(() => expect(setup).toBeEnabled());
  expect(step("Prepare")).toHaveAttribute("aria-current", "step");
  fireEvent.click(setup);
  await press("Reinforced");
  await press("Slice");
  await button("Close layers");
  expect(step("Layers")).toHaveAttribute("aria-current", "step");
  expect(screen.queryByRole("button", { name: "Preview layers" })).toBeNull();
  expect(within(steps()).getAllByRole("button").map((one) => one.textContent)).toEqual(["Adjust", "Prepare", "Layers"]);
  if (phone) {
    await press("Print");
    expect(screen.queryByRole("button", { name: "Close layers" })).toBeNull();
  } else {
    await press("Fold Print away");
    expect(screen.queryByRole("region", { name: "Print" })).toBeNull();
    await press("Print");
    await press("Close layers");
  }
  expect(await screen.findByText("4 g")).toBeVisible();
  expect(await button("Preview layers")).toBeVisible();
  expect(screen.getByRole("link", { name: "Download Tray.gcode" })).toHaveAttribute("href", "/api/printing/download?job=fixture-job");
  await press("Preview layers");
  expect(await button("Close layers")).toBeVisible();
  expect(fake.calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  fireEvent.click(step("Prepare"));
  expect(await button("Reinforced")).toHaveAttribute("aria-pressed", "true");
  expect(step("Layers")).toBeEnabled();
  fireEvent.click(step("Adjust"));
  expect(step("Adjust")).toHaveAttribute("aria-current", "step");
  fireEvent.click(step("Prepare"));
  await press("Slice settings");
  expect(await button("Reinforced")).toHaveAttribute("aria-pressed", "true");
  fireEvent.click(step("Layers"));
  await button("Close layers");
  fireEvent.click(step("Adjust"));
  fireEvent.click(step("Layers"));
  expect(await button("Close layers")).toBeVisible();
  expect(fake.calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(1);
  fireEvent.click(step("Prepare"));
  fireEvent.click(screen.getByRole("checkbox", { name: "Brim" }));
  expect(step("Layers")).toBeDisabled();
  await press("Slice");
  await press("Close layers");
  expect(await screen.findByRole("link", { name: "Download Tray.gcode" })).toBeVisible();
  expect(fake.calls.filter(({ path }) => path.endsWith("/slice"))).toHaveLength(2);
  expect(fake.calls.filter(({ path }) => path.endsWith("/send"))).toHaveLength(0);
});

it("saves a print colour and keeps it selected in Adjust without invalidating unchanged layers", async () => {
  openDesign();
  const viewer = await screen.findByText("Design preview");

  await press("Prepare");
  fireEvent.click(await within(await screen.findByRole("region", { name: "Print" })).findByRole("radio", { name: "Red" }));
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice");
  await button("Close layers");
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  await press("Close layers");
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  fireEvent.click(step("Adjust"));
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  expect(screen.getByRole("radio", { name: "Red" })).toBeChecked();
  await press("Prepare");
  await button("Slice settings");
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  expect(step("Layers")).toBeEnabled();
  fireEvent.click(screen.getByRole("radio", { name: "Orange" }));
  expect(step("Layers")).toBeDisabled();
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/paint"))).toHaveLength(2));
});

it("updates the print colour and drops stale layers if the design is repainted in Adjust", async () => {
  openDesign();
  const viewer = await screen.findByText("Design preview");
  await press("Prepare");
  fireEvent.click(await within(await screen.findByRole("region", { name: "Print" })).findByRole("radio", { name: "Red" }));
  expect(viewer).toHaveAttribute("data-colour", "#c0392b");
  await waitFor(() => expect(screen.getByRole("button", { name: "Slice settings" })).toBeEnabled());
  await press("Slice");
  await button("Close layers");
  fireEvent.click(step("Adjust"));
  expect(step("Layers")).toBeEnabled();
  fireEvent.click(screen.getByRole("radio", { name: "Orange" }));
  expect(step("Layers")).toBeDisabled();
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

it.each([false, true])("puts the active sliced file before model downloads in Layers (phone %s)", async (phone) => {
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
  await button("Close layers");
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
