import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Design, Version, WholeDesign } from "./api/types";
import { useMaker } from "./state";

// Everything here is slow or fails, as it is on a busy computer. What comes too late must not touch what somebody sees by then.
const graphics = { work: true };
vi.mock("./viewer/View", () => ({ View: () => { if (!graphics.work) throw new Error("Error creating WebGL context."); return <p>In 3D</p>; } }));

const design = (id: string, title = id): Design => ({ id, title, made_at: "", shown: 1, versions: [{ number: 1, why: "", made_at: "" }] });
const version = (id: string): Version => ({ design: id, number: 1, size_mm: [1, 1, 1], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } });
const whole = (id: string): WholeDesign => ({ design: design(id), version: version(id), talk: [], busy: false, permission: null });
const answer = (data: object) => new Response(JSON.stringify({ ok: true, data }));

/** A server that keeps some answers back until the test lets them go. */
function server(slow: (path: string) => boolean) {
  const waits = new Map<string, () => void>();
  const asked: [string, unknown][] = [];
  const says = (path: string) => {
    const opens = /^\/api\/designs\/(\w+)$/.exec(path);
    if (opens) return whole(opens[1]!);
    if (path === "/api/rename") return { design: design("first", "New name") };
    if (path === "/api/check") return { rows: [{ says: "It holds" }] };
    return { ais: [], update: {} };
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string, given?: RequestInit) => {
    asked.push([path, given?.body ? JSON.parse(given.body as string) : null]);
    if (slow(path)) await new Promise<void>((done) => waits.set(path, done));
    return answer(says(path));
  }));
  return { asked, lets: (path: string) => act(async () => { await waitFor(() => expect(waits.has(path)).toBe(true)); waits.get(path)!(); await new Promise((done) => setTimeout(done, 20)); }) };
}
afterEach(() => { vi.unstubAllGlobals(); window.localStorage.clear(); });

it("shows the design that was pressed last, whichever comes first", async () => {
  const { lets } = server((path) => path === "/api/designs/first");
  const { result } = renderHook(useMaker);
  act(() => void result.current.open("first"));
  await act(() => result.current.open("second"));
  expect(result.current.now.design?.id).toBe("second");
  await lets("/api/designs/first");
  expect(result.current.now.design?.id).toBe("second");
  expect(result.current.now.version?.design).toBe("second");
});

it("stays with the new design that somebody began while another one was opened", async () => {
  const { lets } = server((path) => path === "/api/designs/first");
  const { result } = renderHook(useMaker);
  act(() => void result.current.open("first"));
  act(() => result.current.begin());
  await lets("/api/designs/first");
  expect(result.current.now.design).toBeNull();
  expect(result.current.now.drawing).toBe(false);
});

it("sends the next message to the design on the screen, also when another one was renamed just before", async () => {
  const { asked, lets } = server((path) => path === "/api/rename");
  const { result } = renderHook(useMaker);
  await act(() => result.current.open("first"));
  act(() => void result.current.rename("New name"));
  await act(() => result.current.open("second"));
  await lets("/api/rename");
  expect(result.current.now.design?.id).toBe("second");
  await act(() => result.current.send("Make it wider", null, []));
  expect(asked.find(([path]) => path === "/api/say")?.[1]).toMatchObject({ design: "second", shown: 1 });
});

it("says of a design only what was found out about it", async () => {
  const { lets } = server((path) => path === "/api/check");
  const { result } = renderHook(useMaker);
  await act(() => result.current.open("first"));
  act(() => void result.current.check());
  await act(() => result.current.open("second"));
  await lets("/api/check");
  expect(result.current.now.checks).toBeNull();
});

describe("the page as a whole", () => {
  /** With a server that takes what is said, or has ended. */
  async function page(says: () => Response) {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    const health = {
      version: "1", api: 1, message_chars: 4000, takes: null, examples: [], examples_state: "here", why_not: null, plugins_busy: false, print_page: null, knows: "", commands: [], designs_folder: "x",
      designs: { folder: "x", there: true, count: 0, moving: null, note: null }, update: { possible: false, on: false, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" },
      ais: [{ id: "claude-code", name: "Claude Code", state: "ready", says: "", chosen: true, models: [], tried: true, version: "", model: "", thinking: "", worked_at: null }],
    };
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      if (path === "/api/say") { await new Promise((done) => setTimeout(done, 400)); return says(); }
      if (path === "/api/health") return answer(health);
      if (path === "/api/ai/look") return answer({ ais: health.ais });
      return answer({ designs: [], folders: [], roots: [], deleted: [], plugins: [], files: [], filaments: [] });
    }));
    const { App } = await import("./App");
    render(<App />);
    await screen.findByText("Claude Code");
    await userEvent.type(screen.getByRole("textbox", { name: "Your message" }), "A stand for my phone");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "A new design" })).toBeNull()); // the start page has gone
  }
  const field = () => screen.getByRole("textbox", { name: "Your message" });

  it("gives a first message back that could not be sent", async () => {
    await page(() => { throw new TypeError("Failed to fetch"); });
    await screen.findByRole("region", { name: "A new design" });
    await screen.findByText(/does not answer/);
    // The error can appear before the restored box fills in the unsent message.
    await waitFor(() => expect(field()).toHaveValue("A stand for my phone"));
  }, 30_000);

  it("goes on without the 3D view on a computer that can't show it", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined); // React tells the console as well
    graphics.work = false;
    window.localStorage.setItem("open-maker.design", "stand");
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    vi.stubGlobal("fetch", vi.fn(async (path: string) => answer(path === "/api/designs/stand" ? whole("stand") : { ais: [], update: {}, designs: [], folders: [], roots: [], deleted: [], plugins: [], files: [] })));
    const { App } = await import("./App");
    render(<App />);
    expect(await screen.findByText(/3D view can’t be shown/)).toBeVisible();
    expect(field()).toBeVisible();
    expect(screen.getByRole("button", { name: /Download/ })).toBeVisible();
    graphics.work = true;
    await userEvent.click(screen.getByRole("button", { name: "Try it again" }));
    expect(await screen.findByText("In 3D")).toBeVisible();
    vi.restoreAllMocks();
  }, 30_000);

  it("doesn't bring back what was sent", async () => {
    const event = (kind: string, data: object) => `event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`;
    await page(() => new Response(event("begun", { design: design("stand") }) + event("text", { piece: "Here it is." }) + event("over", { design: design("stand"), seconds: 1, next: [] })));
    await screen.findByText("Here it is.");
    expect(field()).toHaveValue("");
    await userEvent.click(screen.getByRole("button", { name: "Show the list" })).catch(() => undefined);
    await userEvent.click(screen.getAllByRole("button", { name: /New design/ })[0]!);
    await screen.findByRole("region", { name: "A new design" });
    expect(field()).toHaveValue("");
  }, 30_000);
});
