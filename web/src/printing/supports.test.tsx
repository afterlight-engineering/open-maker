import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { CheckRow, Version } from "../api/types";
import { PrintSidebar } from "./PrintSidebar";

const a1 = { name: "Bambu Lab A1", kind: "filament" as const, size: [256, 256, 256] };
const rows: CheckRow[] = [
  { id: "solid", label: "Closed all around", status: "good", says: "None of its edges is open." },
  { id: "hangs", label: "Supports recommended", status: "look", says: "9.0 cm² of steep overhangs as it is drawn." },
];
const version = (number: number) => ({ design: "tray", number, size_mm: [30, 30, 10], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } }) as unknown as Version;
type Answer = { supports: { seconds: number; grams: number; part: string } | null; later?: boolean } | "failed";

/** `answers`: what the comparisons bring, one after the other. */
function fixture(answers: Answer[], { native = true, plate = true } = {}) {
  const asked: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, options?: RequestInit) => {
    const ok = (data: unknown) => Response.json({ ok: true, data });
    const body = JSON.parse(String(options?.body ?? "null")) as Record<string, unknown>;
    if (path === "/api/printing") return ok({ slicers: native ? [{ id: "OrcaSlicer", native: true }] : [] });
    if (path.startsWith("/api/printers")) return ok({ printers: [a1] });
    if (path === "/api/printing/open") return ok({ name: "OrcaSlicer", version: "1", options: [], input: "3mf" });
    if (path === "/api/printing/filaments") return ok({ filaments: [{ name: "Basic PLA", material: "PLA" }] });
    if (path === "/api/printing/plates") return ok({ plates: [{ plate: 1, parts: [], supports: plate, brim: false }] });
    if (path === "/api/installs") return ok({ installs: [] });
    if (path === "/api/check/supports") { asked.push(body); return ok({ ticket: `t${asked.length}` }); }
    if (path === "/api/printing/status") {
      const answer = answers[Number(String(body.ticket).slice(1)) - 1];
      return ok(answer === "failed" ? { state: "failed", error: { message: "No.", code: "slice_failed" } } : answer ? { state: "done", result: answer } : { state: "running" });
    }
    return ok({});
  }));
  const onFix = vi.fn();
  const sidebar = (number: number) => <PrintSidebar printerSetup={{ workshop: a1, onChoose: vi.fn() }} version={version(number)} unsaved={null} onBack={vi.fn()} onFold={vi.fn()}
    checks={{ rows, old: false, busy: false, printer: null, onFix, onCheck: vi.fn() }} />;
  return { asked, onFix, sidebar };
}
const cost = (seconds: number, grams: number): Answer => ({ supports: { seconds, grams, part: "Lid" } });
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => void vi.useFakeTimers({ shouldAdvanceTime: true }));
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});
const ready = () => waitFor(() => expect(screen.getByRole("button", { name: "Slice" })).toBeEnabled());

it("counts a few seconds of supports among what is fine", async () => {
  const { asked, sidebar } = fixture([cost(12, 0.42)]);
  render(sidebar(4));
  await ready();
  expect(screen.getByText("1 passed")).toBeVisible(); // the other checks don't wait for it
  await pass(3000);
  expect(screen.getByText("2 passed")).toBeVisible();
  expect(screen.getByText("Supports: 12 seconds and 0.4 g")).toBeInTheDocument();
  expect(screen.queryByText(/to review/)).toBeNull();
  expect(asked).toEqual([expect.objectContaining({ design: "tray", number: 4, plate: 1, slicer: "OrcaSlicer", printer: a1.name, filament_profile: "Basic PLA", background: true })]);
  expect(asked[0]).not.toHaveProperty("supports");
  await pass(20_000);
  expect(asked).toHaveLength(1);
});

it("shows some minutes, and with many a way to ask for less", async () => {
  const some = fixture([cost(240, 1.26)]);
  const { unmount } = render(some.sidebar(4));
  await ready();
  await pass(3000);
  expect(screen.getByText("Supports: 4 minutes and 1.3 g")).toBeVisible();
  expect(screen.getByText("1 to review")).toBeVisible();
  expect(screen.queryByRole("button", { name: /needs less/ })).toBeNull();
  unmount();
  const many = fixture([cost(3120, 18.4)]);
  render(many.sidebar(4));
  await ready();
  await pass(3000);
  expect(screen.getByText("Supports: 52 minutes and 18.4 g")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Ask for a design that needs less" }));
  expect(many.onFix).toHaveBeenCalledExactlyOnceWith("Can you change it so that it needs less support? The supports of Lid add 52 minutes and 18.4 g to the print.");
});

it.each<[string, Answer]>([["it could not be measured", { supports: null }], ["slicing failed", "failed"], ["the numbers make no sense", cost(-30, 0.1)]])("stays as it was when %s", async (_, answer) => {
  const { asked, sidebar } = fixture([answer]);
  render(sidebar(4));
  await ready();
  await pass(10_000);
  expect(asked).toHaveLength(1);
  expect(screen.getByText("1 passed")).toBeVisible();
  expect(screen.queryByText(/^Supports:/)).toBeNull();
});

it("counts long ones in hours", async () => {
  const { sidebar } = fixture([cost(21_672, 88.77)]);
  render(sidebar(4));
  await ready();
  await pass(3000);
  expect(screen.getByText("Supports: 6 h 1 min and 88.8 g")).toBeVisible();
});

it("asks for nothing without a slicer, or where no supports are needed", async () => {
  const none = fixture([], { native: false });
  const { unmount } = render(none.sidebar(4));
  await screen.findByText("1 passed");
  await pass(5000);
  expect(none.asked).toEqual([]);
  unmount();
  const flat = fixture([], { plate: false });
  render(flat.sidebar(4));
  await ready();
  await pass(5000);
  expect(flat.asked).toEqual([]);
});

it("asks again after somebody else had the slicer", async () => {
  const { asked, sidebar } = fixture([{ supports: null, later: true }, cost(12, 0.4)]);
  render(sidebar(4));
  await ready();
  await pass(6000);
  expect(asked).toHaveLength(2);
  expect(screen.getByText("Supports: 12 seconds and 0.4 g")).toBeInTheDocument();
});

it("never shows the answer for an older shape", async () => {
  const answers: Answer[] = [];
  const { asked, sidebar } = fixture(answers);
  const { rerender } = render(sidebar(4));
  await ready();
  await pass(2500);
  expect(asked).toHaveLength(1);
  rerender(sidebar(5));
  answers.push(cost(3120, 18));
  await ready();
  await pass(3000);
  expect(asked.map((one) => one.number)).toEqual([4, 5]);
  expect(screen.queryByText(/^Supports:/)).toBeNull();
  answers.push(cost(12, 0.4));
  await pass(1000);
  expect(screen.getByText("Supports: 12 seconds and 0.4 g")).toBeInTheDocument();
});
