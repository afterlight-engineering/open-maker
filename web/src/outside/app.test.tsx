import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Design, Health, Outside, Version, WholeDesign } from "../api/types";
import { App } from "../App";
import { Program } from "../components/Program";

vi.mock("../viewer/Stage", () => ({ Stage: () => null })); // jsdom has no WebGL

const version = (design: string, number = 1, code = "one = 1"): Version => ({ design, number, size_mm: [1, 1, 1], sizes: {}, schema: {}, notes: [], code, ours: true, why: "First", made_at: "2026-12-26T10:00:00Z", mesh: { vertices: [], indices: [] } });
const design = (id: string): Design => ({ id, title: id, made_at: "2026-12-26T10:00:00Z", shown: 1, versions: [{ number: 1, why: "First", made_at: "2026-12-26T10:00:00Z" }] });
const whole = (id: string, more: Partial<WholeDesign> = {}): WholeDesign => ({ design: design(id), version: version(id), talk: [], busy: false, permission: null, ...more });
const health = {
  facings: {}, version: "", source: "", draws: true, why_not: null, designs_folder: "", designs: { folder: "~/Open Maker", there: true, count: 2, moving: null, note: null }, knows: "", knows_chars: 4000, ais: [], message_chars: 100,
  takes: { files: 10, bytes: {}, kinds: {}, folder: false }, update: { possible: false, on: false, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" }, print_page: null, examples: [], examples_state: "here", examples_on: false, filaments: false,
} as unknown as Health;

/** The whole window, with Hook open in it. `finishes` is an agent outside that is done with a design. */
async function opened(hook: Partial<WholeDesign> = {}) {
  const answers: (boolean | null)[] = [];
  let give!: (news: Outside) => void;
  window.localStorage.setItem("open-maker.design", "Hook");
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => {
    const says = (data: unknown) => new Response(JSON.stringify({ ok: true, data }));
    if (path === "/api/outside") {
      const given = JSON.parse(how!.body as string) as { went?: boolean | null };
      if (given.went === undefined) return new Promise<Response>((done) => (give = (news) => done(says(news))));
      answers.push(given.went);
      return Promise.resolve(says({}));
    }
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
  return { finishes };
}
const title = () => screen.queryByRole<HTMLInputElement>("textbox", { name: "Name of the design" })?.value ?? document.querySelector<HTMLInputElement>(".strip input")?.value;

afterEach(() => {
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
