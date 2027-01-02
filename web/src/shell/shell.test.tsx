import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import tab from "../../index.html?raw";
import type { AboutAI, Design, Health, Update } from "../api/types";
import { App } from "../App";
import { CommunityPage } from "./CommunityPage";
import { DesignsPage } from "./DesignsPage";
import { cornersOf, pictureOf } from "./picture";
import { WALL, type Section } from "./places";
import { useRelaunch } from "./Relaunch";
import { Settings } from "./Settings";
import { Sidebar } from "./Sidebar";
import type { Actions } from "./useActions";
import { useDesigns, useShell, type Listed } from "./useShell";
import { Window } from "./Window";
import { FOLDERS, NOTHING } from "../test/folders";

const update: Update = { possible: true, on: true, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" };
const ai: AboutAI = { id: "claude-code", name: "Your Claude Code", chosen: true, state: "ready", says: "" };
const health = { facings: {}, version: "0.1.0", source: "https://example.com/code/0.1.0", draws: true, why_not: null, designs_folder: "~/Open Maker", designs: { folder: "~/Open Maker", there: true, count: 0, moving: null, note: null }, knows: "", knows_chars: 4000, ais: [ai], message_chars: 100, takes: { files: 10, bytes: {}, kinds: {}, folder: true }, print_page: null, update, examples: [], examples_state: "here", examples_on: true, looks_up: true } satisfies Health;
const designs: Listed[] = Array.from({ length: 7 }, (_, at) => ({ id: `tray-${at}`, title: `Tray ${at}`, versions: at, shown: at, busy: false, changed_at: "2026-12-23T10:00:00Z", root: "first", path: "", archived: false, size_mm: null, news: false }));
const onClose = vi.fn();
const does = { open: vi.fn(), rename: vi.fn(), duplicate: vi.fn(), put: vi.fn(), putNew: vi.fn(), show: vi.fn(), save: vi.fn(), archive: vi.fn(), delete: vi.fn() } satisfies Actions;

/** Answers what the server would, and keeps what was asked. */
function server(answers: Record<string, unknown>) {
  const asked: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn((path: string, more?: { body: string }) => {
    asked.push([path, more ? JSON.parse(more.body) : null]);
    const data = answers[path];
    return Promise.resolve(new Response(JSON.stringify(data ? { ok: true, data } : { ok: false, error: { message: `Nothing at ${path}` } }), { status: data ? 200 : 404 }));
  }));
  return asked;
}
function across(width: number) {
  act(() => {
    vi.stubGlobal("innerWidth", width);
    window.dispatchEvent(new Event("resize"));
  });
}
beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); // jsdom has none
  server({});
});
afterEach(() => vi.unstubAllGlobals());

describe("the list at the left", () => {
  const shell = { folded: false, over: false, onFold: vi.fn() };
  const list = { shell, place: "make" as const, health, designs, folders: FOLDERS, does, open: "tray-2", onNew: vi.fn(), onOpen: vi.fn(), onGo: vi.fn(), onSettings: vi.fn(), relaunches: { ready: null, needsApp: null, says: null, go: vi.fn() } };

  it("leads everywhere, and says where one is", async () => {
    render(<Sidebar {...list} />);
    const last = within(screen.getByRole("list", { name: "Recent" })).getAllByRole("button", { name: /^Tray/ });
    expect(last).toHaveLength(7);
    expect(last[2]).toHaveAttribute("aria-current", "page");
    await userEvent.click(last[1]!);
    await userEvent.click(screen.getByRole("button", { name: "Plugins" }));
    await userEvent.click(screen.getByRole("button", { name: "Community Soon" }));
    await userEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(list.onOpen).toHaveBeenCalledWith("tray-1");
    expect(list.onGo.mock.calls).toEqual([["plugins"], ["community"]]);
    expect(list.onSettings).toHaveBeenCalledWith();
    expect(shell.onFold).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "Shop" })).toHaveAttribute("target", "_blank");
  });

  it("leaves after one choice where it stands over the page", async () => {
    render(<Sidebar {...list} shell={{ ...shell, over: true }} />);
    await userEvent.click(screen.getByRole("button", { name: "New design" }));
    expect(list.onNew).toHaveBeenCalledOnce();
    expect(shell.onFold).toHaveBeenCalledOnce();
    await userEvent.click(document.body);
    expect(shell.onFold).toHaveBeenCalledTimes(2);
  });

  it("says which design is being worked on, and which one has something new", () => {
    render(<Sidebar {...list} designs={[{ ...designs[1]!, busy: true }, { ...designs[2]!, news: true }]} />);
    expect(screen.getByRole("button", { name: "Tray 1 Drawing" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Tray 2 New" })).toBeVisible();
  });

  it("is away while a design is open, and else stays as one left it", () => {
    across(1400);
    const { result, rerender, unmount } = renderHook(useShell, { initialProps: false });
    expect(result.current).toMatchObject({ folded: false, over: false });
    rerender(true);
    expect(result.current).toMatchObject({ folded: true, over: true });
    act(() => result.current.onFold());
    expect(result.current).toMatchObject({ folded: false, over: true });
    rerender(false);
    rerender(true);
    expect(result.current.folded).toBe(true); // it isn't called back by itself
    rerender(false);
    across(900);
    expect(result.current).toMatchObject({ folded: true, over: true });
    across(1400);
    act(() => result.current.onFold());
    unmount();
    expect(renderHook(useShell, { initialProps: false }).result.current).toMatchObject({ folded: true, over: false });
  });

  it("folds with the keyboard too, and leaves a button behind", async () => {
    const onSettings = vi.fn();
    const window = { shell, list: <Sidebar {...list} />, designOpen: false, onNew: vi.fn(), onDesigns: vi.fn(), onSettings };
    const { rerender } = render(<Window {...window}>The page</Window>);
    expect(screen.getByRole("button", { name: "Fold the list away" })).toHaveAttribute("aria-expanded", "true");
    await userEvent.keyboard("{Meta>}b{/Meta}{Control>},{/Control}");
    expect(shell.onFold).toHaveBeenCalledOnce();
    expect(onSettings).toHaveBeenCalledOnce();
    act(() => void globalThis.dispatchEvent(new CustomEvent("open-maker", { detail: "designs" }))); // the app's menu
    expect(window.onDesigns).toHaveBeenCalledOnce();
    rerender(<Window {...window} shell={{ ...shell, folded: true }}>The page</Window>);
    expect(screen.getByRole("button", { name: "Show the list" })).toHaveAttribute("aria-expanded", "false");
    rerender(<Window {...window} shell={{ ...shell, folded: true }} news="An update is ready">The page</Window>);
    expect(screen.getByRole("button", { name: "Show the list. An update is ready" })).toHaveAttribute("data-news");
    rerender(<Window {...window} news="An update is ready">The page</Window>); // in the open list it stands by itself
    expect(screen.getByRole("button", { name: "Fold the list away" })).not.toHaveAttribute("data-news");
    await userEvent.click(screen.getByRole("button", { name: "Open Maker" }));
    expect(window.onNew).toHaveBeenCalledOnce(); // the name leads home from every page
  });

  it("comes beside the page when a narrow window gets wide", () => {
    function Page() {
      return <Window shell={useShell(false)} list={<p>The list</p>} designOpen={false} onNew={vi.fn()} onDesigns={vi.fn()} onSettings={vi.fn()}>The page</Window>;
    }
    across(1060);
    render(<Page />);
    expect(screen.getByRole("button", { name: "Show the list" })).toBeVisible();
    across(1400); // full screen, for example
    expect(screen.getByRole("button", { name: "Fold the list away" })).toBeVisible();
    expect(screen.getByRole("separator", { name: "Width of the list" })).toBeInTheDocument();
  });

  it("has Open Maker's icon beside the name, the same as in the tab", () => {
    render(<Window shell={shell} list={null} designOpen={false} onNew={vi.fn()} onDesigns={vi.fn()} onSettings={vi.fn()}>The page</Window>);
    const drawn = [...screen.getByRole("button", { name: "Open Maker" }).querySelectorAll("path")].map((path) => path.getAttribute("d"));
    expect(drawn).toHaveLength(2);
    for (const line of drawn) expect(tab).toContain(line);
  });

  it("goes with its own button too, when it lies over a design", async () => {
    const over = { ...shell, over: true };
    render(<Window shell={over} list={<Sidebar {...list} shell={over} />} designOpen onNew={vi.fn()} onDesigns={vi.fn()} onSettings={vi.fn()}>A design</Window>);
    await userEvent.click(screen.getByRole("button", { name: "Fold the list away" }));
    expect(shell.onFold).toHaveBeenCalledOnce(); // a press beside the list closes it, and this one may not count twice
  });

  it("reads the designs again when the open one got a version", async () => {
    const asked = server({ "/api/designs": { ...NOTHING, designs } });
    const open: Design = { id: "tray-1", title: "Tray", made_at: "", shown: 1, versions: [{ number: 1, why: "", made_at: "" }] };
    const { result, rerender } = renderHook((one: Design | null) => useDesigns(one, false), { initialProps: open as Design | null });
    await waitFor(() => expect(result.current.designs).toHaveLength(7));
    rerender({ ...open });
    expect(asked).toHaveLength(1);
    rerender({ ...open, shown: 2, versions: [...open.versions, { number: 2, why: "", made_at: "" }] });
    await waitFor(() => expect(asked).toHaveLength(2));
  });

  it("marks what became new while one was elsewhere, until one opens it", async () => {
    const list = (versions: number, busy = false) => ({ "/api/designs": { designs: [{ ...designs[1]!, versions, busy }], roots: NOTHING.roots, deleted_ones: 0, reading: false } });
    const open: Design = { id: "tray-1", title: "Tray", made_at: "", shown: 1, versions: [{ number: 1, why: "", made_at: "" }] };
    server(list(1));
    const { result, rerender } = renderHook((one: Design | null) => useDesigns(one, false), { initialProps: null as Design | null });
    await waitFor(() => expect(result.current.designs?.[0]?.news).toBe(false)); // the first look ever
    server(list(2, true));
    act(() => void window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(result.current.designs?.[0]).toMatchObject({ busy: true, news: false }));
    server(list(2));
    act(() => void window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(result.current.designs?.[0]).toMatchObject({ busy: false, news: true }));
    rerender({ ...open, versions: [...open.versions, { number: 2, why: "", made_at: "" }] });
    rerender(null);
    await waitFor(() => expect(result.current.designs?.[0]?.news).toBe(false));
  });
});

describe("the pages", () => {
  it("show every design, and one that has no picture too", async () => {
    const onOpen = vi.fn();
    render(<DesignsPage folders={FOLDERS} deleted={0} does={{ ...does, open: ({ id }) => onOpen(id) }} onAll={vi.fn()} onGone={vi.fn()} onClose={onClose} designs={designs} wrong="" open={null} onNew={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: /Tray 0 Nothing drawn yet/ }));
    expect(onOpen).toHaveBeenCalledWith("tray-0");
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });

  it("hang our designs on the wall, and each opens", async () => {
    const onExample = vi.fn();
    render(<CommunityPage examples={[{ name: "pen-cup", title: "Pen cup", colour: "Orange", pictures: { day: "/d", night: "/n", shade: "/s" } }]} onExample={onExample} onClose={onClose} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Pen cup" }));
    expect(onExample).toHaveBeenCalledWith("pen-cup");
    expect(new Set(WALL).size).toBe(WALL.length);
  });
});

describe("the settings", () => {
  const settings = { health, section: "ai" as Section, onSection: vi.fn(), ai: <p>Choose one</p>, onChanged: vi.fn(), onFolder: vi.fn(), onClose: vi.fn() };

  it("are a sheet with a list of its own, and show one part at a time", async () => {
    const { rerender } = render(<Settings {...settings} />);
    const sheet = screen.getByRole("dialog", { name: "Settings" });
    expect(sheet).toHaveFocus();
    expect(within(sheet).getAllByRole("listitem").map((one) => one.textContent?.trim())).toEqual(["Your AI", "My workshop", "Programs", "Folder", "Themes", "Notifications", "Keyboard", "Updates", "What leaves this computer", "About"]);
    expect(screen.getByText("Choose one")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Folder" }));
    expect(settings.onSection).toHaveBeenCalledWith("designs");
    rerender(<Settings {...settings} section="designs" />);
    expect(document.querySelector("[data-hint='~/Open Maker']")).toBeVisible();
    expect(screen.queryByText("Choose one")).toBeNull();
    expect(screen.getByRole("button", { name: "Folder" })).toHaveAttribute("aria-current", "page");
  });

  it("close with Escape, the cross and a press outside, once, and give the focus back", async () => {
    render(<button type="button">Before</button>);
    const before = screen.getByRole("button", { name: "Before" });
    const ways: ((sheet: HTMLElement) => Promise<unknown>)[] = [
      () => userEvent.keyboard("{Escape}{Escape}"),
      () => userEvent.click(screen.getByRole("button", { name: "Close" })),
      (sheet) => userEvent.pointer({ keys: "[MouseLeft]", target: sheet.querySelector(".behind")! }),
    ];
    for (const way of ways) {
      settings.onClose.mockClear();
      before.focus();
      const { container, unmount } = render(<Settings {...settings} />);
      await userEvent.click(screen.getByText("Choose one")); // a press inside is none of these
      await way(container);
      await waitFor(() => expect(settings.onClose).toHaveBeenCalledOnce());
      unmount();
      expect(before).toHaveFocus();
    }
  });

  it("keep what every AI should know, also when they are closed while one is typing", async () => {
    const asked = server({ "/api/knows": { knows: "PETG" } });
    const { unmount } = render(<Settings {...settings} section="workshop" printer={<p>Bambu Lab A1</p>} />);
    expect(screen.getByText("Bambu Lab A1")).toBeVisible();
    const field = screen.getByRole("textbox", { name: "What my AI should always know" });
    await userEvent.type(field, "PETG");
    await userEvent.tab();
    expect(await screen.findByText(/Your AI knows it from your next message on/)).toBeVisible();
    await userEvent.type(field, "!");
    unmount();
    expect(asked).toEqual([["/api/knows", { text: "PETG" }], ["/api/knows", { text: "PETG!" }]]);
  });

  it("say it when that could not be saved, and keep the words", async () => {
    render(<Settings {...settings} section="workshop" />);
    const field = screen.getByRole("textbox", { name: "What my AI should always know" });
    await userEvent.type(field, "PLA");
    await userEvent.tab();
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing at /api/knows");
    expect(field).toHaveValue("PLA");
  });

  it("choose the look", async () => {
    render(<Settings {...settings} section="look" />);
    await userEvent.click(screen.getByRole("button", { name: "Dark" }));
    expect(document.documentElement.dataset.look).toBe("dark");
    expect(screen.getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Light" }));
  });

  it("say what leaves this computer as it is now", () => {
    const { rerender } = render(<Settings {...settings} section="leaves" />);
    expect(screen.getByText(/At the moment that is/)).toHaveTextContent("At the moment that is Your Claude Code."); // it may also have been found by itself
    expect(screen.getByText(/every six hours while it is open, our list/)).toBeVisible();
    rerender(<Settings {...settings} section="leaves" health={{ ...health, ais: [], update: { ...update, on: false } }} />);
    expect(screen.getByText(/There is none yet/)).toBeVisible();
    expect(screen.getByText(/you switched that off/)).toBeVisible();
    const own = { name: "", size: [200, 200, 200], kind: "filament" as const };
    expect(screen.queryByText(/which printer you chose/)).toBeNull();
    for (const printers of [{ printer: own }, { printer: null, own_printers: { "tray-1": own } }]) {
      rerender(<Settings {...settings} section="leaves" health={{ ...health, ...printers }} />);
      expect(screen.getByText(/which printer you chose, and how large it prints/)).toBeVisible();
      rerender(<Settings {...settings} section="leaves" health={health} />);
    }
    rerender(<Settings {...settings} section="leaves" health={{ ...health, ais: [{ ...ai, looks_up: true }] }} />);
    expect(screen.getByText(/searches for goes to Anthropic/)).toBeVisible();
    rerender(<Settings {...settings} section="leaves" health={{ ...health, ais: [{ ...ai, looks_up: true }], looks_up: false }} />);
    expect(screen.getByText(/Nothing. It’s switched off. The switch is here/)).toBeVisible();
    rerender(<Settings {...settings} section="leaves" health={{ ...health, ais: [{ ...ai, id: "opencode", name: "OpenCode" }], looks_up: false }} />);
    expect(screen.getByText(/OpenCode can have web tools of its own. It asks you/)).toBeVisible(); // the switch doesn't change that
    rerender(<Settings {...settings} section="leaves" health={{ ...health, knows: "I print in PETG." }} />);
    expect(screen.getByText(/Also what it should always know/)).toBeVisible();
  });

  it("say who makes Open Maker, and where to find us", () => {
    render(<Settings {...settings} section="about" />);
    expect(screen.getByText(/Afterlight Engineering in Bengaluru, India/)).toBeVisible();
    for (const [name, to] of [["afterlight.engineering", "https://afterlight.engineering"], ["Open Maker on GitHub", "https://github.com/afterlight-engineering/open-maker"], ["Source code of this version", "https://example.com/code/0.1.0"], ["GNU AGPL, version 3", "https://github.com/afterlight-engineering/open-maker/blob/main/LICENSE"], ["you may sell it", "https://github.com/afterlight-engineering/open-maker/blob/main/PERMISSIONS.md"], ["@openmakerapp on X", "https://x.com/openmakerapp"]] as const) {
      expect(screen.getByRole("link", { name })).toHaveAttribute("href", to);
      expect(screen.getByRole("link", { name })).toHaveAttribute("rel", "noopener noreferrer");
    }
  });

  it("bring an update, and say why it isn't here yet", async () => {
    const asked = server({ "/api/update": update });
    const looks = (more: Partial<Update>) => <Settings {...settings} section="updates" health={{ ...health, update: { ...update, version: "0.2.0", what: ["More designs"], ...more } }} />;
    const { rerender } = render(looks({ state: "failed", says: "The disk is full." }));
    expect(screen.getByText("The disk is full. Open Maker tries it again by itself.")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull(); // the version that runs is fine, so nobody has to worry
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(settings.onChanged).toHaveBeenCalled());
    rerender(looks({ state: "working" }));
    expect(screen.getByText(/being downloaded and tried. You can go on designing/)).toBeVisible();
    rerender(looks({ state: "ready" }));
    await userEvent.click(screen.getByRole("button", { name: "Relaunch to update" }));
    expect(asked).toEqual([["/api/update", {}], ["/api/update", { relaunch: true }]]);
  });

  it("say what to do when a version needs a new app, and lead there", () => {
    const { container } = render(<Settings {...settings} section="updates" health={{ ...health, update: { ...update, version: "0.2.0", what: ["More designs"], state: "new-app" } }} />);
    const tile = within(screen.getByRole("region", { name: "Version 0.2.0" }));
    expect(tile.getByRole("heading")).toHaveTextContent("Version 0.2.0 needs a new app");
    expect(tile.getByText("More designs")).toBeVisible();
    expect(tile.getByText(/It installs itself over this one, and your designs and settings stay. Windows may show its blue warning once more/)).toBeVisible();
    expect(tile.getByRole("link", { name: "Get the new app" })).toHaveAttribute("href", "https://github.com/afterlight-engineering/open-maker/releases/latest");
    expect(tile.getByRole("link", { name: "Get the new app" })).toHaveAttribute("target", "_blank"); // the app gives it to the browser
    expect(tile.queryByRole("button")).toBeNull(); // no try helps
    expect(container).not.toHaveTextContent(/tries it again/);
  });

  it("let one switch off the daily look for our designs, and say so", async () => {
    const asked = server({ "/api/ours": { on: false } });
    const { rerender } = render(<Settings {...settings} section="updates" />);
    await userEvent.click(screen.getByRole("checkbox", { name: /Check for new designs from us once a day/ }));
    expect(asked).toEqual([["/api/ours", { on: false }]]);
    await waitFor(() => expect(settings.onChanged).toHaveBeenCalled());
    rerender(<Settings {...settings} section="updates" health={{ ...health, examples_on: false }} />);
    expect(screen.getByRole("checkbox", { name: /Check for new designs from us once a day/ })).not.toBeChecked();
    rerender(<Settings {...settings} section="leaves" health={{ ...health, examples_on: false }} />);
    expect(screen.getByText(/It isn’t asked for new ones: you switched that off/)).toBeVisible();
  });

  it("say when it looked for a new version, and whether it could", async () => {
    const asked = server({ "/api/updates/look": update });
    const at = Date.now() / 1000 - 5 * 60;
    const looks = (more: Partial<Update>) => <Settings {...settings} section="updates" health={{ ...health, update: { ...update, ...more } }} />;
    const { rerender } = render(looks({}));
    expect(screen.getByText(/hasn’t checked for updates yet/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Check now" }));
    expect(asked).toEqual([["/api/updates/look", { now: true }]]);
    rerender(looks({ looking: true }));
    expect(screen.getByRole("button", { name: "Check now" })).toBeDisabled();
    rerender(looks({ looked: { at, trouble: "" } }));
    expect(screen.getByText("You have the newest version")).toBeVisible();
    expect(screen.getByText("Checked 5 minutes ago")).toBeVisible();
    rerender(looks({ looked: { at, trouble: "This computer is offline." } }));
    expect(screen.getByText("It tried 5 minutes ago. This computer is offline. It tries again in about ten minutes. The version that you have works as before.")).toBeVisible();
    rerender(looks({ on: false, looked: { at, trouble: "GitHub doesn't answer at the moment." } }));
    expect(screen.getByText(/at the moment. Press “Check now” to try again./)).toBeVisible();
    rerender(looks({ on: false })); // what it knew was forgotten when somebody switched it off
    expect(screen.getByRole("status")).toHaveTextContent(/^It only checks when you press “Check now”.$/);
    rerender(looks({ looked: { at, trouble: "" }, passed: "0.2.0" }));
    expect(screen.getByText("You went back from version 0.2.0")).toBeVisible();
  });
});

describe("the card for a new version", () => {
  const list = { shell: { folded: false, over: false, onFold: vi.fn() }, place: "make" as const, health, designs: [], folders: FOLDERS, does, open: null, onNew: vi.fn(), onOpen: vi.fn(), onGo: vi.fn(), onSettings: vi.fn() };
  const Card = ({ health: seen, busy = false, slicing = false, onChanged = vi.fn() }: { health: Health; busy?: boolean; slicing?: boolean; onChanged?: () => void }) => <Sidebar {...list} relaunches={useRelaunch(seen, busy, onChanged, slicing)} />;
  const has = (state: Update["state"]): Health => ({ ...health, update: { ...update, version: "0.2.0", what: ["More designs"], state } });
  const card = () => screen.queryByRole("button", { name: /Relaunch to update/ });

  it("is only there when the new version is in place", () => {
    const { rerender } = render(<Card health={has("")} />);
    for (const state of ["", "working", "failed"] as const) {
      rerender(<Card health={has(state)} />);
      expect(card()).toBeNull();
    }
    rerender(<Card health={has("ready")} />);
    expect(card()).toHaveTextContent("Version 0.2.0 is ready");
    expect(card()).toHaveAttribute("data-hint", "More designs");
  });

  it("waits for a slice, and says so", () => {
    const { rerender } = render(<Card health={has("relaunching")} slicing />);
    expect(card()).toHaveTextContent("As soon as the slice is done");
    expect(card()).toBeDisabled();
    rerender(<Card health={has("relaunching")} />);
    expect(card()).toHaveTextContent("Starting again");
  });

  it("leads to the new app when the new version needs one, and starts nothing", async () => {
    const asked = server({});
    render(<Card health={has("new-app")} />);
    expect(card()).toBeNull();
    const link = screen.getByRole("link", { name: /Get the new app/ });
    expect(link).toHaveTextContent("Version 0.2.0 needs it once");
    expect(link).toHaveAttribute("data-hint", "More designs");
    expect(link).toHaveAttribute("href", "https://github.com/afterlight-engineering/open-maker/releases/latest");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    link.addEventListener("click", (event) => event.preventDefault()); // jsdom goes nowhere
    await userEvent.click(link);
    expect(asked).toEqual([]);
  });

  it("leaves a mark on the button of the list while that is folded away", async () => {
    for (const [state, says] of [["new-app", "There is a new app"], ["ready", "An update is ready"]] as const) {
      server({ "/api/health": { ...has(state), ais: [] }, "/api/designs": { designs: [], roots: [], deleted_ones: 0, reading: false } });
      const { unmount } = render(<App />);
      expect(await screen.findByRole("button", { name: `Show the list. ${says}` })).toHaveAttribute("data-news");
      unmount();
    }
  });

  it("starts again with one click, and says that it waits for the AI", async () => {
    const asked = server({ "/api/update": { ...update, state: "relaunching" } });
    const onChanged = vi.fn();
    const { rerender } = render(<Card health={has("ready")} busy onChanged={onChanged} />);
    await userEvent.click(card()!);
    expect(asked).toEqual([["/api/update", { relaunch: true }]]);
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    rerender(<Card health={has("relaunching")} busy />);
    expect(card()).toHaveTextContent("As soon as your AI is done");
    expect(card()).toBeDisabled();
    rerender(<Card health={has("relaunching")} />);
    expect(card()).toHaveTextContent("Starting again");
  });

  it("serves the app as well, and tells it only when nothing is being drawn", async () => {
    const opened = vi.spyOn(window, "open").mockReturnValue(null);
    const { rerender } = render(<Card health={health} busy />);
    expect(card()).toBeNull();
    act(() => void window.dispatchEvent(new CustomEvent("open-maker-update", { detail: { version: "0.3.0", what: [] } })));
    await userEvent.click(card()!);
    expect(opened).not.toHaveBeenCalled();
    rerender(<Card health={health} />);
    expect(opened).toHaveBeenCalledExactlyOnceWith("open-maker:relaunch");
    opened.mockRestore();
  });
});

it("reads a binary STL file, and leaves anything else alone", () => {
  const file = new ArrayBuffer(84 + 50);
  const view = new DataView(file);
  view.setUint32(80, 1, true);
  [1, 2, 3, 4, 5, 6, 7, 8, 9].forEach((value, at) => view.setFloat32(84 + 12 + at * 4, value, true));
  expect([...cornersOf(file)!]).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9]);
  expect(cornersOf(file.slice(0, 100))).toBeNull();
  expect(cornersOf(new TextEncoder().encode("solid a\nendsolid a\n".repeat(9)).buffer as ArrayBuffer)).toBeNull();
});

it("draws the small pictures of the tree after all the others, as they are less to look at", async () => {
  const asked: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => { asked.push(path.split("/")[3]!); return new Response(null, { status: 404 }); }));
  await Promise.all([pictureOf("first", 1, "", true), pictureOf("in-the-tree", 1, "", true), pictureOf("tile", 1, ""), pictureOf("another-tile", 1, "")]);
  expect(asked).toEqual(["first", "tile", "another-tile", "in-the-tree"]); // the first one was begun when nobody else was there
  vi.unstubAllGlobals();
});

it("opens the copy after Duplicate from the bar, the list at the left and My projects, and stays where it is on failure", async () => {
  across(1400);
  const listed = (id: string, title: string): Listed => ({ id, title, versions: 1, shown: 1, busy: false, changed_at: "2026-12-23T10:00:00Z", root: "first", path: "", archived: false, size_mm: null, news: false });
  const whole = (id: string, title: string) => ({
    design: { id, title, made_at: "", shown: 1, versions: [{ number: 1, why: "First", made_at: "" }] },
    version: { design: id, number: 1, size_mm: [40, 20, 10], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "First", made_at: "", mesh: { vertices: [], indices: [] } },
    talk: [],
    busy: false,
    permission: null,
  });
  let all = [listed("tray-1", "Tray 1")];
  let nextCopy: { id: string; title: string } | { error: string } = { id: "tray-2", title: "Tray 2" };
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path.endsWith(".stands")) return new Response(null, { status: 404 });
    if (path === "/api/health") return new Response(JSON.stringify({ ok: true, data: { ...health, ais: [] } }), { status: 200 });
    if (path === "/api/ai/look") return new Response(JSON.stringify({ ok: true, data: { ais: [] } }), { status: 200 });
    if (path === "/api/designs") return new Response(JSON.stringify({ ok: true, data: { ...NOTHING, designs: all } }), { status: 200 });
    if (path === "/api/settle") return new Response(JSON.stringify({ ok: true, data: { number: 1 } }), { status: 200 });
    if (path === "/api/designs/duplicate") {
      if ("error" in nextCopy) return new Response(JSON.stringify({ ok: false, error: { message: nextCopy.error } }), { status: 507 });
      all = [listed(nextCopy.id, nextCopy.title), ...all];
      return new Response(JSON.stringify({ ok: true, data: { ...NOTHING, designs: all, design: nextCopy.id } }), { status: 200 });
    }
    const found = all.find((one) => `/api/designs/${one.id}` === path);
    if (found) return new Response(JSON.stringify({ ok: true, data: whole(found.id, found.title) }), { status: 200 });
    return new Response(JSON.stringify({ ok: false, error: { message: `Nothing at ${path}` } }), { status: 404 });
  }));

  window.localStorage.setItem("open-maker.design", "tray-1");
  render(<App />);
  expect(await screen.findByRole("textbox", { name: "Name of the design" })).toHaveValue("Tray 1");

  // 1. From the open project's menu in the top bar: failure keeps Tray 1 open and shows the error, success opens Tray 2.
  nextCopy = { error: "“Tray 1” could not be duplicated. Is the disk full?" };
  fireEvent.click(await screen.findByRole("button", { name: "More for Tray 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Duplicate" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("could not be duplicated");
  expect(screen.getByRole("textbox", { name: "Name of the design" })).toHaveValue("Tray 1");

  nextCopy = { id: "tray-2", title: "Tray 2" };
  fireEvent.click(screen.getByRole("button", { name: "More for Tray 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Duplicate" }));
  await waitFor(() => expect(screen.getByRole("textbox", { name: "Name of the design" })).toHaveValue("Tray 2"));

  // 2. From the sidebar over the open design: Duplicate opens Tray 3 and folds the sidebar away.
  nextCopy = { id: "tray-3", title: "Tray 3" };
  fireEvent.click(screen.getByRole("button", { name: "Show the list" }));
  const nav = screen.getByRole("navigation", { name: "Open Maker" });
  fireEvent.click(within(nav).getByRole("button", { name: "More for Tray 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Duplicate" }));
  await waitFor(() => expect(screen.getByRole("textbox", { name: "Name of the design" })).toHaveValue("Tray 3"));
  expect(screen.queryByRole("navigation", { name: "Open Maker" })).toBeNull();

  // 3. From My projects: failure keeps My projects open and shows the error, success opens Tray 4 in the editor.
  fireEvent.click(screen.getByRole("button", { name: "Show the list" }));
  fireEvent.click(screen.getByRole("button", { name: "My projects" }));
  expect(await screen.findByRole("heading", { name: "My projects" })).toBeVisible();

  nextCopy = { error: "“Tray 1” could not be duplicated. Is the disk full?" };
  fireEvent.click(screen.getAllByRole("button", { name: "More for Tray 1" }).at(-1)!);
  fireEvent.click(screen.getByRole("button", { name: "Duplicate" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("could not be duplicated");
  expect(screen.getByRole("heading", { name: "My projects" })).toBeVisible();

  nextCopy = { id: "tray-4", title: "Tray 4" };
  fireEvent.click(screen.getAllByRole("button", { name: "More for Tray 1" }).at(-1)!);
  fireEvent.click(screen.getByRole("button", { name: "Duplicate" }));
  await waitFor(() => expect(screen.queryByRole("heading", { name: "My projects" })).toBeNull());
  expect(screen.getByRole("textbox", { name: "Name of the design" })).toHaveValue("Tray 4");
});
