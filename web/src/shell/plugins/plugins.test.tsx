import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Health, Plugin } from "../../api/types";
import { PluginsPage } from "../PluginsPage";
import { Sidebar } from "../Sidebar";
import { PLUGIN_SIGNS } from "../signs";
import { madeBy, pictureOf } from "./ItsPicture";
import type { Actions } from "../useActions";
import listed from "../../../../open_maker/marketplace/.claude-plugin/marketplace.json?raw";
import { FOLDERS } from "../../test/folders";

const COMMIT = "0123456789".repeat(4);
const plugin: Plugin = {
  name: "threads", title: "threads", kind: "make", description: "Screw threads that print.", says: "It knows every thread.", wish: "A jar with a lid", stars: 29398, needs: [], when: ["thread", "screw cap"], needs_a_computer: false, note: "Print a small piece first.", version: "1", by: "Somebody", license: "MIT", from: "https://github.com/a/threads",
  link: `https://github.com/a/threads/tree/${COMMIT}/skills`, commit: COMMIT, mark: "not_checked", mark_says: "Not checked by us", listed: true, built_in: false, from_the_start: false, comes_along: false,
  installed: false, on: false, newer: false, sign: "screw", tried: "With it the thread fits; without it, it didn't.", teaches: "Which threads print, and which don't.", pages: ["SKILL.md", "sizes.md"], words: 1344, programs: [], programs_allowed: false, job: null,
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

beforeEach(() => {
  vi.clearAllMocks();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const names = (group: string) => within(screen.getByRole("region", { name: group })).getAllByRole("article").map((one) => one.getAttribute("aria-label"));
/** So many that there is something to search. */
const many = [...all, ...Array.from({ length: 7 }, (_, at): Plugin => ({ ...plugin, name: `more${at}`, title: `more${at}`, teaches: "", tried: "" }))];

describe("the plugins", () => {
  it("are one list: what one has, and under it what one can add", async () => {
    server([boards, begun, plugin, strange]);
    show();
    await card("threads");
    expect(screen.getAllByRole("heading", { level: 2 }).map((one) => one.textContent)).toEqual(["Added", "More to add"]);
    expect([names("Added"), names("More to add")]).toEqual([["sizes", "strange"], ["boards", "threads"]]); // in the order of the list
    expect(screen.getByText("They teach your AI new things, or connect it to a program that you have.")).toBeVisible();
    expect(screen.queryByText(/checked|recommend/i)).toBeNull();
    for (const role of ["tab", "searchbox"]) expect(screen.queryByRole(role)).toBeNull(); // four of them one sees at once
  });

  it("can be browsed by category, with everything in All plugins", async () => {
    server([boards, begun, plugin, strange]);
    show();
    await card("threads");
    const categories = screen.getByRole("group", { name: "Plugin categories" });
    const button = (name: string) => within(categories).getByRole("button", { name });
    expect(within(categories).getAllByRole("button").map((one) => one.textContent)).toEqual(["All plugins", "CAD & modeling", "3D printing & slicing", "Electronics"]);
    expect(button("All plugins")).toHaveAttribute("aria-pressed", "true");
    expect([names("Added"), names("More to add")]).toEqual([["sizes", "strange"], ["boards", "threads"]]);

    await userEvent.click(button("CAD & modeling"));
    expect(button("CAD & modeling")).toHaveAttribute("aria-pressed", "true");
    expect(button("All plugins")).toHaveAttribute("aria-pressed", "false");
    expect(names("More to add")).toEqual(["threads"]);
    expect(screen.queryByRole("region", { name: "Added" })).toBeNull();

    await userEvent.click(button("3D printing & slicing"));
    expect(names("Added")).toEqual(["sizes"]);
    expect(screen.queryByRole("region", { name: "More to add" })).toBeNull();
    expect(within(await card("sizes")).getByRole("switch")).toBeChecked();

    await userEvent.click(button("Electronics"));
    expect(names("More to add")).toEqual(["boards"]);

    await userEvent.click(button("All plugins"));
    expect([names("Added"), names("More to add")]).toEqual([["sizes", "strange"], ["boards", "threads"]]); // strange has no category, and is still here
  });

  it("puts Filament colours under 3D printing & slicing", async () => {
    const colours: Plugin = { ...begun, name: "colours", title: "Filament colours", kind: "check", built_in: true, license: "", commit: null, pages: [], link: "https://github.com/afterlight-engineering/open-maker/tree/main/open_maker/filaments" };
    server([colours, plugin, boards]);
    show();
    await card("Filament colours");
    const categories = screen.getByRole("group", { name: "Plugin categories" });
    await userEvent.click(within(categories).getByRole("button", { name: "3D printing & slicing" }));
    expect(names("Added")).toEqual(["Filament colours"]);
    expect(screen.queryByRole("region", { name: "More to add" })).toBeNull();
  });

  it("searches within the chosen category, and All plugins brings back the rest", async () => {
    server([...many, strange]);
    show();
    const field = await screen.findByRole("searchbox");
    const categories = screen.getByRole("group", { name: "Plugin categories" });
    const button = (name: string) => within(categories).getByRole("button", { name });
    const shown = () => screen.getAllByRole("article").map((one) => one.getAttribute("aria-label"));

    await userEvent.click(button("CAD & modeling"));
    expect(shown()).toHaveLength(8);
    await userEvent.type(field, "more3");
    expect(shown()).toEqual(["more3"]);
    expect(screen.getByRole("status")).toHaveTextContent("1 found");

    await userEvent.click(button("Electronics"));
    expect(screen.getByText(/Nothing here has “more3” in it/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Show all again" }));
    expect(shown()).toEqual(["boards"]); // the category stays until one chooses another

    await userEvent.click(button("All plugins"));
    expect(shown().sort()).toEqual([...many, strange].map((one) => one.title).sort());
  });

  it("have no heading over nothing", async () => {
    server([plugin]);
    const { unmount } = show();
    await card("threads");
    expect(screen.queryByRole("heading", { name: "Added" })).toBeNull();
    unmount();
    server([]);
    show();
    expect(await screen.findByRole("button", { name: "Add one from GitHub" })).toBeVisible();
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
    expect(screen.queryByText(/Nothing here/)).toBeNull();
  });

  it("are searched by name, sentence, author and what they teach, with / and with ⌘F", async () => {
    server(many);
    show();
    const field = await screen.findByRole("searchbox");
    fireEvent.keyDown(document.body, { key: "/" });
    expect(field).toHaveFocus();
    field.blur();
    fireEvent.keyDown(document.body, { key: "f", metaKey: true });
    expect(field).toHaveFocus();
    for (const [words, name] of [["which threads", "threads"], ["ana", "sizes"], ["small boards", "boards"], ["MORE3", "more3"]] as const) {
      await userEvent.clear(field);
      await userEvent.type(field, words);
      expect(screen.getAllByRole("article").map((one) => one.getAttribute("aria-label"))).toContain(name);
      expect(screen.getByRole("status")).toHaveTextContent(`${screen.getAllByRole("article").length} found`);
    }
    await userEvent.clear(field);
    await userEvent.type(field, "nonsense");
    expect(screen.getByText(/Nothing here has “nonsense” in it/)).toBeVisible();
    await userEvent.type(field, "{Escape}"); // empties it, and doesn't leave the page
    expect(field).toHaveValue("");
    expect(onClose).not.toHaveBeenCalled();
    await userEvent.type(field, "nonsense");
    await userEvent.click(screen.getByRole("button", { name: "Show all again" }));
    expect(screen.getAllByRole("article")).toHaveLength(many.length);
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

  it("of our list have the exact name that their authors gave them, a picture, and words that say what they are", () => {
    const { plugins } = JSON.parse(listed) as { plugins: { name: string; displayName: string; description: string; source: { repo: string }; metadata: { sign: string; says: string; wish: string } }[] };
    const letters = (words: string) => words.toLowerCase().replace(/[^a-z0-9]/g, "");
    /** The name of their repository says nothing, so these have the name that they have in it, and the one of the project. */
    const inside: Record<string, string> = { "Autodesk/ai-integrations": "Autodesk Fusion MCP", "tscircuit/skill": "tscircuit" };
    for (const one of plugins) {
      expect(letters(one.displayName), one.name).toBe(letters(inside[one.source.repo] ?? one.source.repo.split("/")[1]!)); // people look for this name, so we never give them another one
      expect(one.description.length, one.name).toBeLessThanOrEqual(72);
      expect(one.metadata.says.length, one.name).toBeGreaterThan(80);
      expect(one.metadata.wish, one.name).toMatch(/^[A-Z]/);
      expect(pictureOf({ name: one.name, listed: true }), one.name).toBeTruthy();
      expect(PLUGIN_SIGNS, one.name).toContain(one.metadata.sign);
    }
    expect(pictureOf({ name: plugins[0]!.name, listed: false })).toBeUndefined(); // nobody else gets a picture of ours by taking a name
  });

  it("say who made them, and how many know them when those are many", () => {
    expect([41588, 5990, 4000, 226, 14, null].map((stars) => madeBy({ ...plugin, stars }))).toEqual(["by Somebody · 41k stars on GitHub", "by Somebody · 5.9k stars on GitHub", "by Somebody · 4k stars on GitHub", "by Somebody · 226 stars on GitHub", "by Somebody", "by Somebody"]);
  });
});

describe("a plugin", () => {
  it("says who starts a printing connector and whose rights it has", async () => {
    server([{ ...strange, fills: "slicer", programs: [{ name: "connector", starts: "local-connector" }] }]);
    show();
    await userEvent.click(within(await card("strange")).getByRole("button", { name: "strange" }));
    expect(screen.getByText("It connects Open Maker to a slicer.")).toBeVisible();
    expect(screen.getByText(/Open Maker starts this from Print with your rights/)).toBeVisible();
    expect(screen.queryByText(/It needs Claude Code or another agent/)).toBeNull();
    expect(screen.getByRole("button", { name: "Allow it" })).toBeVisible();
  });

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
    expect(within(await card("threads")).getByRole("progressbar")).toHaveAttribute("aria-valuetext", "Fetching page 3 of 7");
    expect(onChanged.mock.calls.length).toBeGreaterThan(1); // the list at the left hears of it
    unmount();
    show();
    expect(await screen.findByText("Fetching page 3 of 7")).toBeVisible();
    state.now = change("threads", { installed: true, on: true });
    expect(await screen.findByRole("switch", { name: "threads" })).toBeChecked();
    expect(within(await card("threads")).getByText("Added")).toBeVisible();
    expect(names("More to add")).toEqual(["boards", "threads"]); // it stays under the pointer, until one looks away
    cleanup();
    show();
    await card("threads");
    expect(names("Added")).toEqual(["sizes", "threads"]);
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

  it("is switched off where it stands, and stays there", async () => {
    const state = server(all);
    show();
    state.next = change("sizes", { on: false });
    await userEvent.click(within(await card("sizes")).getByRole("switch"));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/switch", { name: "sizes", yes: false }]);
    await waitFor(() => expect(screen.getByRole("switch", { name: "sizes" })).not.toBeChecked());
    expect(names("Added")).toEqual(["sizes"]);
  });

  it("has its technical name in its sheet, when its author writes the title otherwise", async () => {
    server([{ ...plugin, name: "3dp-threads", title: "Threads that print" }]);
    show();
    await userEvent.click(within(await card("Threads that print")).getByRole("button", { name: "Threads that print" }));
    expect(within(screen.getByRole("dialog", { name: "Threads that print" })).getByText("3dp-threads")).toBeVisible();
  });

  it("tells everything in its sheet, in this window, and gives the focus back to its card", async () => {
    server(all);
    show();
    const opens = within(await card("threads")).getByRole("button", { name: "threads" });
    for (const close of [() => userEvent.keyboard("{Escape}"), () => userEvent.click(screen.getByRole("button", { name: "Close" })), () => userEvent.pointer({ keys: "[MouseLeft]", target: screen.getByRole("dialog").parentElement! })]) {
      await userEvent.click(opens);
      const sheet = within(screen.getByRole("dialog", { name: "threads" }));
      for (const says of [plugin.description, plugin.says, "“A jar with a lid”", plugin.tried, plugin.note, "by Somebody · 29k stars on GitHub", "MIT", "1,344 words", "SKILL.md", "sizes.md", /may read 2 pages of text.*It starts no programs/]) expect(sheet.getByText(says)).toBeVisible();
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

  it("from any address on GitHub asks first, and says that nobody of us has looked at it", async () => {
    const state = server(many);
    const scrolled = vi.fn();
    HTMLElement.prototype.scrollIntoView = scrolled; // jsdom has none
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Add one from GitHub" }));
    const sheet = within(screen.getByRole("dialog", { name: "Add one from GitHub" }));
    expect(sheet.getByText(/Nobody of us has looked at these/)).toBeVisible();
    expect(sheet.getByRole("textbox", { name: "Address on GitHub" })).toHaveFocus();
    await userEvent.keyboard("some/body{Enter}"); // the / is a letter here, and not the way to the search
    expect(state.asked).toEqual([]);
    expect(sheet.getByRole("alertdialog")).toHaveTextContent("starts none of its programs unless you allow that later");
    state.wrong = "“Threads that print” is on Open Maker's list.";
    await userEvent.click(sheet.getByRole("button", { name: "Add it" }));
    expect(await sheet.findByRole("alert")).toHaveTextContent("is on Open Maker's list");
    state.wrong = "";
    await userEvent.click(sheet.getByRole("button", { name: "Add" }));
    state.next = [...many, { ...strange, name: "some/body", title: "some/body", description: "", installed: false, from: "https://github.com/some/body", ...job("failed", 0, 0, "There is no plugin here.") }];
    await userEvent.click(sheet.getByRole("button", { name: "Add it" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/install", { repo: "some/body" }]);
    expect(await within(await card("some/body")).findByRole("alert")).toHaveTextContent("There is no plugin here");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(names("From GitHub")).toEqual(["some/body"]); // not among those on our list
    expect(scrolled).toHaveBeenCalled(); // it comes at the end of a long list, and one sees it
    await userEvent.click(screen.getByRole("button", { name: "Try again: some/body" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/install", { repo: "some/body" }]);
    await userEvent.click(screen.getByRole("button", { name: "Take some/body away" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/stop", { name: "some/body" }]);
  });

  it("switches back to All plugins when a GitHub installation starts", async () => {
    const state = server(many);
    HTMLElement.prototype.scrollIntoView = vi.fn(); // jsdom has none
    show();
    await card("threads");
    const categories = screen.getByRole("group", { name: "Plugin categories" });
    const all = within(categories).getByRole("button", { name: "All plugins" });
    await userEvent.click(within(categories).getByRole("button", { name: "CAD & modeling" }));
    expect(all).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(screen.getByRole("button", { name: "Add one from GitHub" }));
    const sheet = within(screen.getByRole("dialog", { name: "Add one from GitHub" }));
    await userEvent.keyboard("some/body{Enter}");
    state.next = [...many, { ...strange, name: "some/body", title: "some/body", kind: "", description: "", installed: false, from: "https://github.com/some/body", ...job("failed", 0, 0, "There is no plugin here.") }];
    await userEvent.click(sheet.getByRole("button", { name: "Add it" }));

    expect(all).toHaveAttribute("aria-pressed", "true");
    expect(await within(await card("some/body")).findByRole("alert")).toHaveTextContent("There is no plugin here");
    await userEvent.click(screen.getByRole("button", { name: "Try again: some/body" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/install", { repo: "some/body" }]);
  });

  it("with a program says first what to install, and is allowed only once it is there", async () => {
    const connects = { needs: ["Install Blender.", "In the Terminal: `uvx add-on`"], programs: [{ name: "blender", starts: "uvx mcp-for-blender==2.7.0" }] };
    const state = server(change("threads", connects));
    show();
    await userEvent.click(within(await card("threads")).getByRole("button", { name: "threads" }));
    const sheet = within(screen.getByRole("dialog"));
    expect(sheet.getAllByRole("listitem").slice(0, 2).map((one) => one.textContent)).toEqual(["Install Blender.", "In the Terminal: uvx add-on"]);
    expect(sheet.getByText("uvx mcp-for-blender==2.7.0")).toBeVisible();
    expect(sheet.queryByRole("button", { name: "Allow it" })).toBeNull();
    state.next = change("threads", { ...connects, installed: true, on: true });
    await userEvent.click(sheet.getByRole("button", { name: "Add threads" }));
    await userEvent.click(await sheet.findByRole("button", { name: "Allow it" }));
    expect(state.asked.at(-1)).toEqual(["/api/plugins/allow", { name: "threads", yes: true, starts: ["uvx mcp-for-blender==2.7.0"] }]);
  });

  it("that is built in has a switch, and nothing to remove", async () => {
    server([{ ...begun, name: "colours", title: "Filament colours", kind: "check", built_in: true, license: "", commit: null, pages: [], link: "https://github.com/afterlight-engineering/open-maker/tree/main/open_maker/filaments" }, ...all]);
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
