import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { AboutAI, Health, Program } from "../api/types";
import { YourAI } from "../components/YourAI";
import { SlicerGuide } from "../printing/SlicerGuide";
import { Needs } from "./Needs";
import { Programs } from "./Programs";

const orca: Program = { id: "orcaslicer", name: "OrcaSlicer", kind: "slicer", page: "https://example.com/orca", version: "2.5.4", size: 202_134_508, here: false, ours: null, job: null };
const claude: Program = { ...orca, id: "claude-code", name: "Claude Code", kind: "ai", page: "https://example.com/claude", version: null, size: null };
const working = (program: Program, job: Partial<NonNullable<Program["job"]>>): Program => ({ ...program, job: { kind: "install", state: "fetching", done: 0, of: 0, says: "", ...job } });

/** Each answer once, and the last one from then on. */
function server(...answers: Program[][]) {
  const asked: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, sent?: RequestInit) => {
    asked.push([path, JSON.parse(String(sent?.body ?? "null"))]);
    return Response.json({ ok: true, data: { installs: answers.length > 1 ? answers.shift() : answers[0] } });
  }));
  return asked;
}

afterEach(() => vi.unstubAllGlobals());

it("installs a slicer where one needs it, shows how far it is, and looks for it when it is done", async () => {
  const halfway = [working(orca, { done: 101_000_000, of: 202_134_508 })];
  const asked = server([orca], halfway, halfway, [working(orca, { state: "starting", done: 1, of: 1 })], [{ ...orca, here: true, ours: "2.5.4" }]);
  const onInstalled = vi.fn();
  render(<SlicerGuide installed={[]} onInstalled={onInstalled} />);
  expect(await screen.findByText("202 MB, from its makers’ page on GitHub")).toBeVisible();
  expect(screen.getByRole("link", { name: /Get Bambu Studio/ })).toBeVisible(); // not in the list for this computer
  fireEvent.click(screen.getByRole("button", { name: "Install OrcaSlicer" }));
  expect(await screen.findByText("Downloading 101 of 202 MB")).toBeVisible();
  expect(screen.getByRole("progressbar", { name: "OrcaSlicer" })).toBeVisible();
  expect(asked[1]).toEqual(["/api/installs/start", { id: "orcaslicer" }]);
  expect(await screen.findByText("Trying whether it starts")).toBeVisible();
  expect(onInstalled).not.toHaveBeenCalled();
  await waitFor(() => expect(onInstalled).toHaveBeenCalledOnce(), { timeout: 3000 });
});

it("tells Print what was installed in the settings", async () => {
  let now = orca;
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path.endsWith("/start")) now = working(orca, { state: "starting" });
    return Response.json({ ok: true, data: { installs: [now] } });
  }));
  const onInstalled = vi.fn();
  render(<><section aria-label="Print"><SlicerGuide installed={[]} onInstalled={onInstalled} /></section><section aria-label="Settings"><Programs onChanged={vi.fn()} /></section></>);
  fireEvent.click(await within(screen.getByRole("region", { name: "Settings" })).findByRole("button", { name: "Install OrcaSlicer" }));
  expect(await within(screen.getByRole("region", { name: "Print" })).findByText("Trying whether it starts")).toBeVisible();
  now = { ...orca, here: true, ours: "2.5.4" };
  await waitFor(() => expect(onInstalled).toHaveBeenCalledOnce(), { timeout: 3000 });
});

it("offers what a plugin runs on, until it is here", async () => {
  const node: Program = { ...orca, id: "node", name: "Node.js", kind: "runtime", version: "26.15.1", size: 41_382_715 };
  const uv: Program = { ...node, id: "uv", name: "uv", here: true };
  const asked = server([node, uv]);
  render(<Needs runsOn={["node", "uv"]} />);
  expect(await screen.findByText("Needs Node.js")).toBeVisible();
  expect(screen.getByText("41 MB, only for Open Maker’s plugins")).toBeVisible();
  expect(screen.queryByText("Needs uv")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Install Node.js" }));
  await waitFor(() => expect(asked).toContainEqual(["/api/installs/start", { id: "node" }]));
});

it("gives the links when the server has no list", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({ ok: false, error: { message: "No." } }, { status: 404 })));
  render(<SlicerGuide installed={[]} onInstalled={vi.fn()} />);
  expect(await screen.findByRole("link", { name: /Get OrcaSlicer/ })).toHaveAttribute("href", "https://github.com/OrcaSlicer/OrcaSlicer/releases/latest");
});

it("shows in the settings what is here, and removes only what Open Maker put there", async () => {
  const theirs: Program = { ...orca, id: "bambu-studio", name: "Bambu Studio", here: true };
  const asked = server([{ ...orca, here: true, ours: "2.5.3" }, theirs, working(claude, { state: "failed", says: "It didn’t finish." })]);
  render(<Programs onChanged={vi.fn()} />);
  const slicers = within(await screen.findByRole("region", { name: "Slicers" }));
  expect(slicers.getByText("You have version 2.5.3. Version 2.5.4 is here")).toBeVisible();
  expect(slicers.getByText("On this computer")).toBeVisible();
  expect(slicers.queryByRole("button", { name: /Bambu Studio/ })).toBeNull();
  expect(screen.getByRole("alert")).toHaveTextContent("It didn’t finish.");
  fireEvent.click(slicers.getByRole("button", { name: "Update OrcaSlicer" }));
  fireEvent.click(slicers.getByRole("button", { name: "Remove OrcaSlicer" }));
  fireEvent.click(screen.getByRole("button", { name: "Try again: Claude Code" }));
  await waitFor(() => expect(asked.slice(1).map(([path, given]) => [path, (given as { id: string }).id])).toEqual([
    ["/api/installs/start", "orcaslicer"], ["/api/installs/remove", "orcaslicer"], ["/api/installs/start", "claude-code"],
  ]));
});

it("installs an AI, and signs in to one without the Terminal", async () => {
  const away: AboutAI = { id: "claude-code", name: "Claude Code", chosen: false, tried: true, state: "missing", says: "", signs_in: true, get: "https://example.com/claude" };
  const codex: AboutAI = { ...away, id: "codex", name: "Codex", state: "signed_out", says: "Open the Terminal." };
  const asked = server([claude, { ...claude, id: "codex", name: "Codex", here: true }]);
  const does = { change: vi.fn(async () => undefined), test: vi.fn(async () => undefined), look: vi.fn(async () => undefined) };
  const shows = (ais: AboutAI[]) => <YourAI health={{ ais } as Health} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />;
  const { rerender } = render(shows([away, codex]));
  fireEvent.click(await screen.findByText("You can add 1 more"));
  expect(screen.getByText(/runs Claude Code’s own installer/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Install Claude Code" }));
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await waitFor(() => expect(asked.slice(1)).toEqual([["/api/installs/start", { id: "claude-code" }], ["/api/installs/sign-in", { id: "codex" }]]));
  rerender(shows([{ ...codex, chosen: true }])); // the only one is the chosen one
  expect(within(screen.getByRole("region", { name: "In use" })).getByRole("button", { name: "Sign in" })).toBeVisible();
});
