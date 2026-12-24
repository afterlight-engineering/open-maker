import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Version } from "../api/types";
import { bring, forget } from "../live/live";
import { film } from "./film";
import { useInUse } from "./useInUse";

const drawn = vi.hoisted(() => ({ did: [] as string[], stages: [] as { says: { light: string; effects?: unknown[]; speed: unknown }; solids: number }[], asked: [] as [string, object][], trouble: false, waits: false }));
vi.mock("./theatre", () => ({
  Theatre: class {
    moved = false;
    moves: boolean;
    by = { round: 0, high: 0, near: 1 };
    renderer = { dispose() {}, forceContextLoss() { drawn.did.push("given back"); } };
    constructor(_canvas: unknown, played: { solids: unknown[] }, says: { speed: unknown; effects?: unknown[] }) {
      if (drawn.trouble) throw new Error("no 3D");
      this.moves = says.speed !== 0;
      drawn.stages.push({ says: says as never, solids: played.solids.length });
    }
    async ready() {}
    size() { drawn.did.push("size"); }
    draw(second: number) { drawn.did.push(`draw ${second.toFixed(2)}`); }
    turn() {}
    nearer() {}
    dispose() {}
  },
}));
vi.mock("./film", async (real) => ({ ...(await real<object>()), canFilm: () => true, film: vi.fn() }));

const triangle = { vertices: [0, 0, 0, 1, 0, 0, 0, 1, 0], indices: [0, 1, 2, 0, 2, 1] };
const version = { design: "dragon-1", number: 3, why: "", ours: true, size_mm: [90, 60, 120], schema: { crank: { label: "Crank" }, lid: { label: "Lid" } }, mesh: { ...triangle, parts: [{ name: "Body", triangles: 1 }, { name: "Jaw", triangles: 1 }] } } as unknown as Version;
const still = { part: "Body", k: 0, first: 0, triangles: 1, middle: [0, 0, 0], changes: false, way: null };
const room = { left: 0, right: 0, top: 0, bottom: 0 };

let answers: Record<string, unknown[]>;
beforeEach(() => {
  drawn.stages.length = drawn.asked.length = drawn.did.length = 0;
  drawn.trouble = drawn.waits = false;
  answers = {
    "/api/in-use/scene": [{ scene: null }],
    "/api/in-use": [
      { by: ["crank", "lid"], size: "crank", done: 2, of: 13, over: false, trouble: "", ways: null },
      { by: ["crank", "lid"], size: "crank", done: 13, of: 13, over: true, trouble: "", ways: { size: "crank", round: true, stands: 0, steps: 12, solids: [still, { ...still, part: "Jaw", first: 1, changes: true }] } },
    ],
  };
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  vi.stubGlobal("fetch", vi.fn(async (path: string, { body }: { body: string }) => {
    drawn.asked.push([path, JSON.parse(body) as object]);
    const left = answers[path]!;
    return { json: async () => ({ ok: true, data: left.length > 1 && !drawn.waits ? left.shift() : left[0] }) };
  }));
});
afterEach(() => vi.unstubAllGlobals());

function Page({ of = version, scenes = 0 }: { of?: Version; scenes?: number }) {
  const { button, scene } = useInUse("The dragon", of, { hexes: ["#2f8f6f"], finish: "" }, room, async () => true, scenes);
  return <>{button}{scene}</>;
}

it("shows how far it is, then what moves, and says what changes its shape", async () => {
  drawn.waits = true; // the first answer comes until somebody has read it
  render(<Page />);
  expect(drawn.asked).toEqual([]); // nothing is drawn before somebody wants to see it
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  await screen.findByRole("toolbar", { name: "In use" });
  expect(await screen.findByText("Finding out how it moves, 2 of 13", {}, { timeout: 5000 })).toBeVisible();
  drawn.waits = false;
  expect(await screen.findByText("Jaw: changes its shape as it moves, so it stands still here", {}, { timeout: 5000 })).toBeVisible();
  await waitFor(() => expect(drawn.stages.at(-1)).toMatchObject({ solids: 2, says: { light: "day", speed: 0.15, place: "desk" } }));
  await userEvent.click(screen.getByRole("button", { name: "What moves it" }));
  await userEvent.click(screen.getByRole("button", { name: "Lid" }));
  await waitFor(() => expect(drawn.asked.at(-1)).toEqual(["/api/in-use", { design: "dragon-1", number: 3, size: "lid" }]));
  await userEvent.click(await screen.findByRole("button", { name: "Done" }));
  await waitFor(() => expect(screen.queryByRole("toolbar", { name: "In use" })).toBeNull());
});

it("opens by itself when the AI has made a scene, and plays that", async () => {
  answers["/api/in-use/scene"] = [{ scene: { says: "Fire", light: "day", seconds: 8, moved_by: "crank", speed: [[0, 1]], camera: {}, effects: [{ kind: "snow", strength: 1 }] } }];
  const { rerender } = render(<Page />);
  rerender(<Page scenes={1} />);
  await waitFor(() => expect(drawn.stages.at(-1)?.says).toMatchObject({ light: "day", long: 8, speed: 1, effects: [{ kind: "snow", strength: 1 }] }), { timeout: 3000 });
  await userEvent.click(await screen.findByRole("button", { name: "Where it stands" }));
  await userEvent.click(screen.getByRole("button", { name: "Window sill" }));
  await waitFor(() => expect(drawn.stages.at(-1)?.says).toMatchObject({ place: "sill", effects: [{ kind: "snow", strength: 1 }] }));
  await userEvent.click(screen.getByRole("button", { name: "At night" }));
  await waitFor(() => expect(drawn.stages.at(-1)?.says.light).toBe("night"));
});

it("gives back what it had of the graphics card, each time it is closed", async () => {
  // a browser has sixteen of them for a page. After the fifteenth time the design itself was gone, and the view was white
  render(<Page />);
  for (const times of [1, 2, 3]) {
    await userEvent.click(screen.getByRole("button", { name: "In use" }));
    await userEvent.click(await screen.findByRole("button", { name: "Done" }));
    await waitFor(() => expect(drawn.did.filter((one) => one === "given back")).toHaveLength(times));
  }
});

it("has no bar for the time, says for three seconds that it is no test, and goes on or back with the arrow keys", async () => {
  Object.defineProperties(HTMLCanvasElement.prototype, { clientWidth: { configurable: true, value: 800 }, clientHeight: { configurable: true, value: 500 } });
  answers["/api/in-use"] = [answers["/api/in-use"]![1]!];
  (answers["/api/in-use"]![0] as { ways: { solids: object[] } }).ways.solids = [still];
  render(<Page />);
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  expect(await screen.findByText("A scene, not a test")).not.toHaveAttribute("data-gone");
  expect(screen.queryByRole("slider")).toBeNull();
  await userEvent.click(await screen.findByRole("button", { name: "Pause" }));
  const at = () => Number(drawn.did.findLast((one) => one.startsWith("draw"))!.slice(5));
  await waitFor(() => expect(drawn.did.at(-1)).toMatch(/^draw/));
  const before = at();
  await userEvent.keyboard("{ArrowRight}{ArrowRight}");
  await waitFor(() => expect(at()).toBeCloseTo(before + 0.5, 1));
  await userEvent.keyboard("{ArrowLeft}");
  await waitFor(() => expect(at()).toBeCloseTo(before + 0.25, 1));
  await waitFor(() => expect(screen.getByText("A scene, not a test")).toHaveAttribute("data-gone"), { timeout: 4000 });
  // whenever it gets another size it is empty, so it is drawn in the same go
  expect(drawn.did.filter((one, k) => one === "size" && !drawn.did[k + 1]?.startsWith("draw"))).toEqual([]);
  for (const one of ["clientWidth", "clientHeight"]) Reflect.deleteProperty(HTMLCanvasElement.prototype, one);
});

it("doesn't run a program from elsewhere, and says when there is no 3D", async () => {
  drawn.trouble = true;
  render(<Page of={{ ...version, ours: false }} />);
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  expect(await screen.findByText("This browser can’t draw it.")).toBeVisible();
  expect(drawn.asked.map(([path]) => path)).toEqual(["/api/in-use/scene"]);
});

it("says that a size has to be saved first, and asks nothing while nobody sees the page", async () => {
  const cup = { ...version, design: "cup-1", code: "cup", sizes: { wide: 60 }, schema: { wide: { label: "Width", min: 40, max: 90, step: 1 } } } as unknown as Version;
  answers["/api/in-use"] = [{ by: [], size: null, done: 0, of: 0, over: true, trouble: "", ways: null }];
  answers["/api/moving"] = [{ mesh: null }];
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
  const { rerender } = render(<Page of={cup} />);
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  await waitFor(() => expect(drawn.asked.map(([path]) => path)).toEqual(["/api/in-use/scene"]));
  hidden.mockReturnValue(false);
  await waitFor(() => expect(drawn.asked.map(([path]) => path)).toContain("/api/in-use"), { timeout: 3000 });
  bring(cup, { sizes: { wide: 70 }, bent: {} });
  rerender(<Page of={{ ...cup }} />);
  await screen.findByRole("toolbar", { name: "In use" });
  expect(await screen.findByText("Press Save to see your change here")).toBeVisible();
  act(forget);
  hidden.mockRestore();
});

it("keeps the rest of the window when a scene is broken", async () => {
  const quiet = vi.spyOn(console, "error").mockImplementation(() => undefined); // React says it there, too
  answers["/api/in-use/scene"] = [{ scene: { says: "Broken", seconds: 8, moved_by: "crank", speed: "fast", camera: null, effects: 3 } }];
  render(<><p>The rest</p><Page /></>);
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  expect(await screen.findByText(/This scene can’t be shown/, {}, { timeout: 3000 })).toBeVisible();
  expect(screen.getByText("The rest")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("alert")).toBeNull();
  quiet.mockRestore();
});

it("saves the scene as a film, and says why when it can't", async () => {
  const saved: string[] = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { saved.push(this.download); });
  Object.assign(URL, { createObjectURL: () => "blob:film", revokeObjectURL: () => undefined });
  vi.mocked(film).mockImplementationOnce(async (_played, _says, _shape, far) => { far(0.5); await new Promise((go) => setTimeout(go, 60)); return new Blob(); }).mockRejectedValueOnce(new Error("This browser can’t save a film."));
  render(<Page />);
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  const save = async (shape: RegExp) => {
    await userEvent.click(await screen.findByRole("button", { name: "Save as a film" }));
    await userEvent.click(screen.getByRole("button", { name: shape }));
  };
  await save(/9:16/);
  expect(await screen.findByText("Saving the film, 50 %")).toBeVisible();
  await waitFor(() => expect(saved).toEqual(["The dragon, in use, 9x16.mp4"]));
  await save(/4:5/);
  expect(await screen.findByText("This browser can’t save a film.")).toBeVisible();
});
