import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Health, Plugin } from "../../api/types";
import { size } from "../../lib/sizes";
import { PluginsPage } from "../PluginsPage";
import { SOON } from "../places";
import { Sidebar } from "../Sidebar";
import type { Actions } from "../useActions";
import { FOLDERS } from "../../test/folders";

const COMMIT = "0123456789".repeat(4);
const plugin: Plugin = {
  name: "threads", title: "threads", kind: "make", description: "Screw threads that print.", note: "Print a small piece first.", version: "1", by: "Somebody", license: "MIT", from: "https://github.com/a/threads",
  link: `https://github.com/a/threads/tree/${COMMIT}/skills`, commit: COMMIT, mark: "not_checked", mark_says: "Not checked by us", listed: true, built_in: false, from_the_start: false, comes_along: false,
  installed: false, on: false, newer: false, featured: "", tried: "With it the thread fits; without it, it didn't.", teaches: "Which threads print, and which don't.", pages: ["SKILL.md", "sizes.md"], words: 1344, programs: [], programs_allowed: false, job: null,
};
const begun: Plugin = { ...plugin, name: "sizes", title: "sizes", kind: "check", description: "Sizes for screws and nuts.", by: "Ana", tried: "", from_the_start: true, comes_along: true, installed: true, on: true };
const boards: Plugin = { ...plugin, name: "boards", title: "boards", kind: "electronics", description: "Cases for small boards.", by: "Bo", tried: "" };
const strange: Plugin = { ...plugin, name: "strange", title: "strange", kind: "", description: "The words of its author, and there are so many of them that they would fill a page of their own.", listed: false, installed: true, on: true };
const all = [begun, boards, plugin];

/** A server that keeps what was asked. `now` is what it has at the moment, `next` what it has once it is asked to do something: the page also reads by itself. */
function server(now: Plugin[]) {
  const state = { now, next: null as Plugin[] | null, asked: [] as [string, unknown][], wrong: "" };
  vi.stubGlobal("fetch", vi.fn((path: string, more?: { body: string }) => {
    if (more) {
      state.asked.push([path, JSON.parse(more.body)]);
      [state.now, state.next] = [state.next ?? state.now, null];
    }
    const answer = state.wrong ? { ok: false, error: { message: state.wrong } } : { ok: true, data: { plugins: state.now } };
    return Promise.resolve(new Response(JSON.stringify(answer), { status: state.wrong ? 500 : 200 }));
  }));
  return state;
}
const change = (name: string, more: Partial<Plugin>) => all.map((one) => (one.name === name ? { ...one, ...more } : one));
const job = (state: "waiting" | "fetching" | "comparing" | "failed", done = 0, of = 0, says = "") => ({ job: { kind: "install" as const, state, done, of, says } });
const show = () => render(<PluginsPage onClose={onClose} onChanged={onChanged} />);
const card = (name: string) => screen.findByRole("article", { name });
const [onClose, onChanged] = [vi.fn(), vi.fn()];

/** As wide as so many cards. jsdom knows of no widths. */
const wide = (columns: number) => void vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(columns * size("--plugin-least"));

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); // jsdom has none
  window.localStorage.clear();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the plugins", () => {
  it("open where there is something to do, in three parts with their numbers", async () => {
    server(all);
    const { unmount } = show();
    await card("threads");
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Mine1", "Listed by Open Maker3", "Community0"]);
    expect(screen.getByRole("tab", { name: /Listed/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText(/An AI of ours has read them. None of us has printed with them yet/)).toBeVisible();
    expect(screen.queryByText(/checked|recommend/i)).toBeNull();
    unmount();
    server([...all, strange]);
    show();
    expect(await card("strange")).toBeVisible(); // something of one's own: one comes to look after it
    await userEvent.click(screen.getByRole("tab", { name: /Community/ }));
    expect(screen.getByText(/Nobody of us has looked at these/)).toBeVisible();
    expect(screen.getAllByRole("article")).toHaveLength(1);
  });

  it("stand in the order of what one gets from them today, and what comes soon has no button", async () => {
    server(all);
    show();
    await card("boards");
    const names = (region: string) => within(screen.getByRole("region", { name: region })).getAllByRole("article").map((one) => one.getAttribute("aria-label"));
    expect([names("Good to begin with"), names("Knowledge only")]).toEqual([["threads"], ["sizes", "boards"]]);
    expect(screen.queryByRole("region", { name: "Themes" })).toBeNull(); // nothing in it yet
    const soon = within(screen.getByRole("region", { name: "Soon" }));
    expect(soon.getAllByRole("article")).toHaveLength(SOON.length);
    expect(SOON.length).toBeLessThanOrEqual(5);
    expect(soon.queryByRole("button")).toBeNull();
  });

  it("are found by name, sentence, author and group, with / and with ⌘F", async () => {
    server(all);
    show();
    await card("threads");
    const field = screen.getByRole("searchbox");
    fireEvent.keyDown(document.body, { key: "/" });
    expect(field).toHaveFocus();
    field.blur();
    fireEvent.keyDown(document.body, { key: "f", metaKey: true });
    expect(field).toHaveFocus();
    for (const [words, name] of [["screw threads", "threads"], ["ana", "sizes"], ["electronics", "boards"]] as const) {
      await userEvent.clear(field);
      await userEvent.type(field, words);
      expect(screen.getAllByRole("article").map((one) => one.getAttribute("aria-label"))).toEqual([name]);
      expect(screen.getByText("1 found")).toBeVisible();
    }
    await userEvent.clear(field);
    await userEvent.type(field, "nonsense");
    expect(screen.getByText("Nothing here has “nonsense” in it.")).toBeVisible();
    await userEvent.type(field, "{Escape}"); // empties it, and doesn't leave the page
    expect(field).toHaveValue("");
    expect(onClose).not.toHaveBeenCalled();
  });

  it("lead to where a search has something", async () => {
    server([...all, strange]);
    show();
    await card("strange");
    await userEvent.click(screen.getByRole("tab", { name: /Community/ }));
    await userEvent.type(screen.getByRole("searchbox"), "boards");
    await userEvent.click(screen.getByRole("button", { name: "Look under Listed by Open Maker" }));
    expect(await card("boards")).toBeVisible();
  });

  it("are cards or a list, and stay as one chose", async () => {
    server(all);
    const { unmount } = show();
    expect(within(await card("threads")).queryByRole("link")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "List" }));
    expect(within(await card("threads")).getByRole("link", { name: "threads on GitHub" })).toHaveAttribute("href", plugin.link);
    unmount();
    show();
    await card("threads");
    expect(screen.getByRole("button", { name: "List" })).toHaveAttribute("aria-pressed", "true");
  });

  it("say what is wrong when nobody answers, and try again", async () => {
    const state = server(all);
    state.wrong = "Open Maker does not answer.";
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("does not answer");
    state.wrong = "";
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await card("threads")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("under one's own", () => {
  const large = { ...plugin, name: "bins", title: "bins", featured: "Ask for bins that stack." };
  const more = Array.from({ length: 5 }, (_, at): Plugin => ({ ...plugin, name: `more${at}`, title: `more${at}`, tried: at === 4 ? "It fitted." : "" }));
  const names = (region: string) => within(screen.getByRole("region", { name: region })).getAllByRole("article").map((one) => one.getAttribute("aria-label"));
  const headings = () => screen.getAllByRole("heading", { level: 2 }).map((one) => one.textContent);
  const mine = async (now: Plugin[]) => {
    const state = server(now);
    show();
    await userEvent.click(await screen.findByRole("tab", { name: /Mine/ }));
    return state;
  };

  it("stand the featured ones and one row of the listed ones, and nothing that one has already", async () => {
    wide(3);
    await mine([begun, strange, { ...large, name: "had", title: "had", installed: true, on: true }, large, ...more]);
    expect(headings()).toEqual(["Featured", "Listed by Open Maker"]); // from the community one has everything there is
    expect(names("Featured")).toEqual(["bins"]);
    expect(screen.getByText("Ask for bins that stack.")).toBeVisible();
    expect(names("Listed by Open Maker")).toEqual(["more4", "more0", "more1"]); // what made a difference comes first
    for (const name of ["sizes", "strange", "had", "bins"]) expect(screen.getAllByRole("article", { name })).toHaveLength(1);
  });

  it("are as many as fit, and at most three large ones", async () => {
    const four = ["a", "b", "c", "d"].map((name) => ({ ...large, name, title: name }));
    for (const [columns, featured, listed] of [[2, ["a", "b"], ["c", "d"]], [4, ["a", "b", "c"], ["d", "more4", "more0", "more1"]]] as const) {
      wide(columns);
      await mine([begun, ...four, ...more]);
      expect([names("Featured"), names("Listed by Open Maker")]).toEqual([featured, listed]);
      cleanup();
      vi.restoreAllMocks();
    }
  });

  it("lead to the whole list, at its top and with the keyboard", async () => {
    await mine([begun, large, ...more]);
    await userEvent.click(screen.getByRole("button", { name: "See all 7: Listed by Open Maker" }));
    expect(screen.getByRole("tab", { name: /Listed/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /Listed/ })).toHaveFocus();
    expect(screen.getAllByRole("article")).toHaveLength(7 + SOON.length);
  });

  it("has the community a row only when there is something new in it", async () => {
    await mine([begun, { ...strange, name: "some/body", title: "some/body", installed: false, ...job("fetching", 1, 2) }, strange]);
    expect(headings()).toEqual(["Community"]);
    expect(names("Community")).toEqual(["some/body"]);
    await userEvent.click(screen.getByRole("button", { name: "See all 2: Community" }));
    expect(screen.getByText(/Nobody of us has looked at these/)).toBeVisible();
  });

  it("are searched together, under their headings and without a limit", async () => {
    wide(2);
    await mine([begun, large, ...more]);
    const field = screen.getByRole("searchbox");
    await userEvent.type(field, "more");
    expect(headings()).toEqual(["Listed by Open Maker"]);
    expect(names("Listed by Open Maker")).toHaveLength(5);
    expect(screen.getByText("5 found")).toBeVisible();
    await userEvent.clear(field);
    await userEvent.type(field, "that stack");
    expect(headings()).toEqual(["Featured"]);
    await userEvent.clear(field);
    await userEvent.type(field, "s"); // in all of them
    expect(headings()).toEqual(["Featured", "Listed by Open Maker"]);
    expect(screen.getByRole("article", { name: "sizes" })).toBeVisible();
    await userEvent.type(field, "omething else");
    expect(screen.getByText("Nothing here has “something else” in it.")).toBeVisible();
  });

  it("move up when one has none, after a sentence about what a plugin is", async () => {
    await mine([{ ...begun, installed: false, on: false }, large]);
    expect(screen.getByText(/A plugin teaches your AI something new/)).toBeVisible();
    expect(headings()).toEqual(["Featured", "Listed by Open Maker"]);
    cleanup();
    await mine(all);
    expect(screen.queryByText(/A plugin teaches/)).toBeNull();
  });

  it("goes one to the others as soon as it is added, and is on", async () => {
    const state = await mine([begun, large]);
    state.next = [begun, { ...large, ...job("fetching", 1, 2) }];
    await userEvent.click(screen.getByRole("button", { name: "Add bins" }));
    expect(within(await card("bins")).getByRole("status")).toHaveTextContent("Fetching page 1 of 2");
    state.now = [begun, { ...large, installed: true, on: true }];
    expect(await screen.findByRole("switch", { name: "bins" })).toBeChecked();
    expect(names("Switched on")).toEqual(["sizes", "bins"]);
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
  });

  it("are lines when one reads a list", async () => {
    wide(1);
    await mine([begun, large, ...more]);
    await userEvent.click(screen.getByRole("button", { name: "List" }));
    expect(names("Featured")).toEqual(["bins"]);
    expect(names("Listed by Open Maker")).toHaveLength(4);
  });
});

describe("a plugin", () => {
  it("shows how far it is, also to whoever comes back in the middle", async () => {
    const state = server(all);
    const { unmount } = show();
    state.next = change("threads", job("waiting"));
    await userEvent.click(within(await card("threads")).getByRole("button", { name: "Add threads" }));
    expect(state.asked).toEqual([["/api/plugins/install", { name: "threads" }]]);
    expect(within(await card("threads")).getByRole("status")).toHaveTextContent("Waiting");
    expect(within(await card("threads")).queryByRole("button", { name: /Add/ })).toBeNull(); // it can't be pressed twice
    state.now = change("threads", job("fetching", 3, 7));
    expect(await screen.findByText("Fetching page 3 of 7")).toBeVisible();
    expect(onChanged.mock.calls.length).toBeGreaterThan(1); // the list at the left hears of it
    unmount();
    show();
    expect(await screen.findByText("Fetching page 3 of 7")).toBeVisible();
    state.now = change("threads", { installed: true, on: true });
    expect(await screen.findByRole("switch", { name: "threads" })).toBeChecked();
    expect(within(await card("threads")).getByText("Added")).toBeVisible();
  });

  it("can be stopped, and says why it failed and tries again", async () => {
    const state = server(change("threads", job("fetching", 1, 7)));
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Stop threads" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/stop", { name: "threads" }]);
    state.now = change("threads", job("failed", 1, 7, "GitHub doesn't answer. Are you online?"));
    expect(await within(await card("threads")).findByRole("alert")).toHaveTextContent("Are you online?");
    await userEvent.click(screen.getByRole("button", { name: "Try again: threads" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/install", { name: "threads" }]);
  });

  it("is switched off where it stands, and stays there until one looks away", async () => {
    const state = server(all);
    show();
    await userEvent.click(await screen.findByRole("tab", { name: /Mine/ }));
    state.next = change("sizes", { on: false });
    await userEvent.click(within(await card("sizes")).getByRole("switch"));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/switch", { name: "sizes", yes: false }]);
    await waitFor(() => expect(screen.getByRole("switch", { name: "sizes" })).not.toBeChecked());
    expect(screen.queryByRole("region", { name: "Switched off" })).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: /Listed/ }));
    await userEvent.click(screen.getByRole("tab", { name: /Mine/ }));
    expect(within(screen.getByRole("region", { name: "Switched off" })).getByRole("article")).toHaveAccessibleName("sizes");
  });

  it("tells everything in its sheet, in this window, and gives the focus back to its card", async () => {
    server(all);
    show();
    const opens = within(await card("threads")).getByRole("button", { name: "threads" });
    for (const close of [() => userEvent.keyboard("{Escape}"), () => userEvent.click(screen.getByRole("button", { name: "Close" })), () => userEvent.pointer({ keys: "[MouseLeft]", target: screen.getByRole("dialog").parentElement! })]) {
      await userEvent.click(opens);
      const sheet = within(screen.getByRole("dialog", { name: "threads" }));
      for (const says of [plugin.description, plugin.tried, plugin.teaches, plugin.note, "by Somebody", "MIT", "1,344 words", "SKILL.md", "sizes.md", /may read 2 pages of text.*It starts no programs/]) expect(sheet.getByText(says)).toBeVisible();
      await close();
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(opens).toHaveFocus();
    }
    expect(onClose).not.toHaveBeenCalled(); // only the sheet closes
  });

  it("is installed and removed in its sheet, with what goes on", async () => {
    const state = server(all);
    show();
    await userEvent.click(within(await card("threads")).getByRole("button", { name: "threads" }));
    const sheet = within(screen.getByRole("dialog"));
    state.next = change("threads", job("fetching", 2, 2));
    await userEvent.click(sheet.getByRole("button", { name: "Add threads" }));
    expect(sheet.getByRole("status")).toHaveTextContent("Fetching page 2 of 2");
    state.now = change("threads", { installed: true, on: true });
    expect(await sheet.findByRole("switch")).toBeChecked();
    state.next = all;
    await userEvent.click(sheet.getByRole("button", { name: "Remove" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/remove", { name: "threads" }]);
    expect(await sheet.findByRole("button", { name: "Add threads" })).toBeVisible();
  });

  it("from elsewhere has all of its author's words, and one that came along can't be removed", async () => {
    server([...all, strange]);
    show();
    await userEvent.click(within(await card("strange")).getByRole("button", { name: "strange" }));
    const sheet = within(screen.getByRole("dialog", { name: "strange" }));
    expect(sheet.getByText(strange.description)).toBeVisible();
    expect(sheet.getByText("From GitHub. None of us has looked at it")).toBeVisible();
    expect(sheet.getByRole("link", { name: "Its pages on GitHub" })).toHaveAttribute("href", strange.link);
    expect(sheet.getByRole("link", { name: "0123456789" })).toHaveAttribute("href", `https://github.com/a/threads/commit/${COMMIT}`);
    await userEvent.keyboard("{Escape}");
    await userEvent.click(within(await card("sizes")).getByRole("button", { name: "sizes" }));
    expect(within(screen.getByRole("dialog", { name: "sizes" })).queryByRole("button", { name: "Remove" })).toBeNull();
  });

  it("from any address asks first", async () => {
    const state = server(all);
    show();
    await userEvent.click(await screen.findByRole("tab", { name: /Community/ }));
    await userEvent.type(screen.getByRole("textbox", { name: "Address on GitHub" }), "some/body{Enter}");
    expect(state.asked).toEqual([]);
    state.next = [...all, { ...strange, name: "some/body", title: "some/body", description: "", installed: false, from: "https://github.com/some/body", ...job("failed", 0, 0, "There is no plugin here.") }];
    await userEvent.click(screen.getByRole("button", { name: "Install it" }));
    expect(state.asked).toEqual([["/api/plugins/install", { repo: "some/body" }]]);
    expect(await within(await card("some/body")).findByRole("alert")).toHaveTextContent("There is no plugin here");
    await userEvent.click(screen.getByRole("button", { name: "Try again: some/body" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/install", { repo: "some/body" }]);
    await userEvent.click(screen.getByRole("button", { name: "Take some/body away" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/stop", { name: "some/body" }]);
  });

  it("that is built in has a switch, and nothing to remove", async () => {
    server([{ ...begun, name: "colours", title: "Filament colours", kind: "look", built_in: true, license: "", commit: null, pages: [], link: "https://github.com/afterlight-engineering/open-maker/tree/main/open_maker/filaments" }, ...all]);
    show();
    const colours = within(await card("Filament colours"));
    expect(colours.getByRole("switch")).toBeChecked();
    await userEvent.click(colours.getByRole("button", { name: "Filament colours" }));
    const sheet = within(screen.getByRole("dialog"));
    expect(sheet.getByRole("link", { name: "Its code on GitHub" })).toHaveAttribute("href", expect.stringContaining("open_maker/filaments"));
    expect(sheet.queryByRole("button", { name: "Remove" })).toBeNull();
  });
});

it("the list at the left shows that something is being fetched", () => {
  const health = { update: { version: null }, plugins_busy: true } as unknown as Health;
  const list = { shell: { folded: false, over: false, onFold: vi.fn() }, place: "make" as const, designs: [], folders: FOLDERS, open: null, does: {} as Actions, onNew: vi.fn(), onOpen: vi.fn(), onGo: vi.fn(), onSettings: vi.fn() };
  const { rerender } = render(<Sidebar {...list} health={health} />);
  expect(screen.getByRole("status", { name: "Fetching" })).toBeInTheDocument();
  act(() => rerender(<Sidebar {...list} health={{ ...health, plugins_busy: false }} />));
  expect(screen.queryByRole("status", { name: "Fetching" })).toBeNull();
});
