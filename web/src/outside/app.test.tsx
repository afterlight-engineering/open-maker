import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Design, Health, Outside, Version, WholeDesign } from "../api/types";
import type { SliceSource } from "../printing/SlicePreview";
import { App } from "../App";
import { forget } from "../live/live";
import { Program } from "../components/Program";

// Exercise the real inspection and plate controls without WebGL.
vi.mock("../viewer/Stage", async () => {
  const { useSliceInspection, SlicePreview } = await import("../printing/SlicePreview");
  return { Stage({ sliced }: { sliced?: SliceSource }) {
    const inspection = useSliceInspection(sliced?.job, sliced?.colour, sliced?.batch?.id);
    return sliced ? <SlicePreview inspection={inspection} source={sliced} views={null} compact={false} codeHost={null} /> : null;
  } };
});

const version = (design: string, number = 1, code = "one = 1"): Version => ({ design, number, size_mm: [1, 1, 1], sizes: {}, schema: {}, notes: [], code, ours: true, why: "First", made_at: "2026-12-26T10:00:00Z", mesh: { vertices: [], indices: [] } });
const design = (id: string): Design => ({ id, title: id, made_at: "2026-12-26T10:00:00Z", shown: 1, versions: [{ number: 1, why: "First", made_at: "2026-12-26T10:00:00Z" }] });
const whole = (id: string, more: Partial<WholeDesign> = {}): WholeDesign => ({ design: design(id), version: version(id), talk: [], busy: false, permission: null, ...more });
const health = {
  facings: {}, version: "", source: "", draws: true, why_not: null, designs_folder: "", designs: { folder: "~/Open Maker", there: true, count: 2, moving: null, note: null }, knows: "", knows_chars: 4000, ais: [], message_chars: 100,
  takes: { files: 10, bytes: {}, kinds: {}, folder: false }, update: { possible: false, on: false, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" }, print_page: null, examples: [], examples_state: "here", examples_on: false, filaments: false,
} as unknown as Health;

/** The whole window, with Hook open in it. `finishes` is an agent outside that is done with a design. */
async function opened(hook: Partial<WholeDesign> = {}, printing?: (path: string) => Promise<Response>, claimed = true) {
  const answers: (boolean | null)[] = [];
  let give!: (news: Outside) => void;
  window.localStorage.setItem("open-maker.design", "Hook");
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => {
    const says = (data: unknown) => new Response(JSON.stringify({ ok: true, data }));
    if (path === "/api/outside") {
      const given = JSON.parse(how!.body as string) as { claim?: number; went?: boolean | null };
      if (given.claim) return Promise.resolve(says({ claimed }));
      if (given.went === undefined) return new Promise<Response>((done) => (give = (news) => done(says(news))));
      answers.push(given.went);
      return Promise.resolve(says({}));
    }
    if (printing && path.startsWith("/api/printing")) return printing(path);
    if (path === "/api/moving") return Promise.resolve(says({ mesh: version("Hook").mesh, size_mm: [1.1, 1.1, 1.1] }));
    if (path === "/api/health") return Promise.resolve(says(health));
    if (path === "/api/designs/Hook") return Promise.resolve(says(whole("Hook", hook)));
    if (path === "/api/designs/Tray") return Promise.resolve(says(whole("Tray")));
    const listed = ["Hook", "Tray"].map((id) => ({ id, title: id, versions: 1, shown: 1, busy: false, archived: false, changed_at: "2026-12-26T10:00:00Z", made_at: "2026-12-26T10:00:00Z", root: "", path: "" }));
    return Promise.resolve(says({ ais: [], designs: listed, roots: [], deleted_ones: 0, reading: false, files: [], deleted: [] }));
  }));
  render(<App />);
  await waitFor(() => expect(title()).toBe("Hook"));
  const finishes = async (id: string) => {
    await waitFor(() => expect(give).toBeDefined());
    await act(async () => give({ at: 5, changed: [], wish: { number: 5, design: id, title: id, by: "Claude" } }));
    await waitFor(() => expect(answers).toHaveLength(1));
    return answers[0];
  };
  const review = async (id: string, at = 6, token = "retained") => {
    await waitFor(() => expect(give).toBeDefined());
    await act(async () => give({ at, changed: [], wish: { number: at, design: id, title: id, by: "Claude", review: token } }));
  };
  return { finishes, review, answers };
}
const title = () => screen.queryByRole<HTMLInputElement>("textbox", { name: "Name of the design" })?.value ?? document.querySelector<HTMLInputElement>(".strip input")?.value;

afterEach(() => {
  act(() => forget());
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

it("a design that lies under another page comes up again", async () => {
  const { finishes } = await opened();
  fireEvent.keyDown(document.body, { key: "Shift" });
  act(() => void window.dispatchEvent(new CustomEvent("open-maker", { detail: "designs" }))); // My projects, by the app's menu
  expect(title()).toBeUndefined();
  expect(await finishes("Hook")).toBe(true);
  await waitFor(() => expect(title()).toBe("Hook"));
});

it.each([["an agent from outside", true, true, "Tray"], ["one's own AI", false, false, "Hook"]])("while %s works on the open design", async (_, visitor, went, shows) => {
  const { finishes } = await opened({ busy: true, visitor });
  fireEvent.keyDown(document.body, { key: "Shift" });
  expect(await finishes("Tray")).toBe(went);
  await waitFor(() => expect(title()).toBe(shows));
});

it("the code that somebody reads stays that of its version, whatever comes meanwhile", () => {
  const those = { busy: false, trouble: null, onDraw: async () => true, onClose: () => undefined };
  const { rerender } = render(<Program version={version("Hook", 2, "two = 2")} {...those} />);
  rerender(<Program version={version("Hook", 3, "three = 3")} {...those} />);
  expect(screen.getByText("Code of version 2")).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Code" })).toHaveValue("two = 2");
  expect(screen.getByRole("button", { name: "Draw it" })).toBeDisabled();
});

const says = (data: unknown) => new Response(JSON.stringify({ ok: true, data }));
const layer = { height: 0.2, paths: {}, moves: [] };
function reviewed(design: string, batch = true) {
  const plates = [{ plate: 1, parts: ["Box"] }, { plate: 2, parts: ["Lid"] }];
  return {
    design, number: 1, arrangement: { size: [256, 256, 256] }, nozzle: 0.4, plates,
    files: plates.slice(batch ? 0 : 1).map(({ plate }) => ({
      plate, job: "plate-" + plate, filename: plate + ".gcode.3mf", printer: "A1", slicer: "OrcaSlicer",
      material: "PLA", supports: false, brim: false, seconds: 30, grams: 10, layers: 2, warnings: [],
      bundle: batch ? { id: "both", filename: "both.gcode.3mf" } : undefined,
    })),
  };
}

it("opens exactly the retained files and answers only when the requested preview loads", async () => {
  let load!: (response: Response) => void;
  const printing = vi.fn(async (path: string) => {
    if (path === "/api/printing/review") return says(reviewed("Hook"));
    if (path === "/api/printing?preview=plate-1" && !load) return new Promise<Response>(done => { load = done; });
    return says({ layers: [layer, layer] });
  });
  const { review, answers } = await opened({}, printing);
  await review("Hook");
  await screen.findByLabelText("Loading layers");
  expect(answers).toEqual([]);
  await act(async () => load(says({ layers: [layer, layer] })));
  await waitFor(() => expect(answers).toEqual([true]));
  fireEvent.change(screen.getByRole("slider", { name: "Layer" }), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: "Plate 2" }));
  await screen.findByText("Version 1 · Plate 2 of 2");
  expect(screen.getByRole("link", { name: "Download plate 2 .gcode" })).toHaveAttribute("href", "/api/printing/download?job=plate-2&format=gcode");
  expect(screen.getByRole("link", { name: "Download all plates .gcode.3mf" })).toHaveAttribute("href", "/api/printing/download?batch=both");
  fireEvent.click(screen.getByRole("button", { name: "Plate 1" }));
  expect(await screen.findByRole("slider", { name: "Layer" })).toHaveValue("1");
  expect(answers).toEqual([true]);
  expect(printing.mock.calls.flat()).toEqual(["/api/printing/review", "/api/printing?preview=plate-1", "/api/printing?preview=plate-2", "/api/printing?preview=plate-1"]);
});

it.each(["Undo", "Redo"])("closes an outside slice when %s restores a size edit on the same version", async action => {
  vi.stubGlobal("innerWidth", 1440);
  const { review, answers } = await opened({}, async path => says(path === "/api/printing/review" ? reviewed("Hook") : { layers: [layer] }));
  const size = await screen.findByRole("slider", { name: "Size, slider" });
  fireEvent.change(size, { target: { value: "110" } });
  fireEvent.blur(size);
  fireEvent.click(await screen.findByRole("button", { name: action === "Undo" ? "Reset" : "Undo" }));
  expect(size).toHaveValue("100");

  await review("Hook");
  await waitFor(() => expect(answers).toEqual([true]));
  expect(screen.getByLabelText("Review a sliced file")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: action }));
  expect(screen.queryByLabelText("Review a sliced file")).toBeNull();
  expect(screen.queryByRole("link", { name: "Download plate 1 .gcode" })).toBeNull();
  expect(screen.getByRole("slider", { name: "Size, slider" })).toHaveValue("110");
});

it("offers a waiting review while typing and never slices a missing plate", async () => {
  const printing = vi.fn(async (path: string) => says(path === "/api/printing/review" ? reviewed("Tray", false) : { layers: [layer] }));
  const { review, answers } = await opened({}, printing);
  const field = document.querySelector<HTMLInputElement>(".strip input")!;
  act(() => field.focus());
  fireEvent.input(field, { target: { value: "In progress" } });
  await review("Tray");
  const button = await screen.findByRole("button", { name: "Review slice" });
  expect(answers).toEqual([false]);
  expect(printing).not.toHaveBeenCalled();
  fireEvent.click(button);
  await screen.findByText("Version 1 · Plate 2 of 2");
  expect(screen.getByRole("button", { name: "Plate 1" })).toBeDisabled();
  expect(printing.mock.calls.flat()).toEqual(["/api/printing/review", "/api/printing?preview=plate-2"]);
});

it("leaves the page alone after another tab claims a review", async () => {
  const printing = vi.fn(async () => says(reviewed("Tray")));
  const { review, answers } = await opened({}, printing, false);
  await review("Tray");
  expect(answers).toEqual([]);
  expect(printing).not.toHaveBeenCalled();
  expect(title()).toBe("Hook");
});

it("refuses a review whose preview expired without starting a new slice", async () => {
  const printing = vi.fn(async (path: string) => path === "/api/printing/review" ? says(reviewed("Tray"))
    : new Response(JSON.stringify({ ok: false, error: { code: "unknown_slice", message: "Expired" } })));
  const { review, answers } = await opened({}, printing);
  await review("Tray");
  await waitFor(() => expect(answers).toEqual([null]));
  expect(screen.queryByLabelText("Review a sliced file")).toBeNull();
  expect(printing).toHaveBeenCalledTimes(2);
});

it("keeps the download when only the layer preview failed", async () => {
  const printing = vi.fn(async (path: string) => says(path === "/api/printing/review" ? reviewed("Tray") : { layers: [] }));
  const { review, answers } = await opened({}, printing);
  await review("Tray");
  await screen.findByText("No layers are available to preview.");
  expect(answers).toEqual([null]);
  expect(screen.getByRole("link", { name: "Download plate 1 .gcode" })).toHaveAttribute("href", "/api/printing/download?job=plate-1&format=gcode");
  expect(printing).toHaveBeenCalledTimes(2);
});

it.each(["opened", "dismissed", "expired"])("keeps a second waiting slice after the first is %s", async action => {
  const printing = vi.fn(async (path: string) => {
    if (path !== "/api/printing/review") return says({ layers: [layer, layer] });
    if (action === "expired" && reviews().length === 1) throw new Error("Expired");
    return says(reviewed(reviews().at(-1)?.design ?? ""));
  });
  const { review, answers } = await opened({}, printing);
  const reviews = () => vi.mocked(fetch).mock.calls.flatMap(([path, init]) =>
    path === "/api/printing/review" ? [JSON.parse(String(init?.body)) as { design: string; review: string }] : []);
  const field = document.querySelector<HTMLInputElement>(".strip input")!;
  act(() => field.focus());
  fireEvent.input(field, { target: { value: "In progress" } });
  await review("Tray", 6, "first");
  await waitFor(() => expect(answers).toEqual([false]));
  await review("Hook", 7, "second");
  await waitFor(() => expect(answers).toEqual([false, false]));
  expect(screen.getByText(/sliced “Tray”/)).toBeVisible();
  expect(screen.getByText("1 more")).toBeVisible();
  expect(reviews()).toEqual([]);
  const next = () => screen.getByRole("button", { name: "Review slice" });
  const dismiss = () => fireEvent.click(document.querySelector<HTMLButtonElement>(".outside [aria-label='Close']")!);
  if (action === "dismissed") dismiss();
  else {
    fireEvent.click(next());
    if (action === "expired") {
      await screen.findByText(/Couldn’t open this slice/);
      dismiss();
    } else await waitFor(() => expect(title()).toBe("Tray"));
  }
  expect(await screen.findByText(/sliced “Hook”/)).toBeVisible();
  fireEvent.click(next());
  await waitFor(() => expect(title()).toBe("Hook"));
  await waitFor(() => expect(screen.queryByText("Review slice")).toBeNull());
  expect(reviews()).toEqual([
    ...(action === "dismissed" ? [] : [{ design: "Tray", review: "first" }]),
    { design: "Hook", review: "second" },
  ]);
  expect(answers).toEqual([false, false]);
});
