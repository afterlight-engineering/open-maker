import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { DesignInList, Root } from "../api/types";
import { DesignsPage, useActions, useDesigns } from "../shell";
import { Start } from "../components/Start";
import { useMaker } from "../state";
import { useFolders } from "./useFolders";
import { nameOf, way, wayOf, whereOf, keyOf, within as liesIn, type Where } from "./where";

const DRAGGED = "application/x-open-maker-design";

/** A small Open Maker: folders and designs that can be made, moved and renamed. It keeps what it was asked to change. */
function maker() {
  const roots: Root[] = [{ id: "first", name: "Open Maker", shown: "~/Open Maker", there: true }, { id: "c1", name: "Client work", shown: "~/Desktop/Client work", there: true }, { id: "a1", name: "Archive", shown: "/Volumes/Stick/Archive", there: false }];
  const folders = new Set(["first/Gifts", "first/Gifts/Diwali", "first/Gifts/Diwali/Lamps", "first/Workshop", "c1/Hotel"]);
  const one = (title: string, root: string, path: string, more: Partial<DesignInList> = {}): DesignInList => ({ id: title.toLowerCase(), title, versions: 1, shown: 1, busy: false, changed_at: "2026-12-24T10:00:00Z", root, path, archived: false, size_mm: [10, 10, 10], ...more });
  const designs = [one("Tray", "first", ""), one("Vase", "first", "Gifts"), one("Cup", "first", "Gifts"), one("Lantern", "first", "Gifts/Diwali/Lamps"), one("Number", "c1", "Hotel")];
  const asked: [string, unknown][] = [];
  const state = { roots, folders, designs, asked, wrong: "", stuck: "", added: { root: "c1", path: "Hotel" } as Where | null, reading: false, pulled: false, waits: Promise.resolve() as Promise<void>, looked: [] as string[] };
  const under = (key: string) => [...state.folders].filter((one) => one.startsWith(key.endsWith("/") ? key : `${key}/`));
  const answer = (path: string, { root, path: at, name, designs: ids }: { root: string; path: string; name: string; designs: string[] }): object | string => {
    const key = `${root}/${at}`;
    const all = () => ({ designs: [...state.designs], roots: [...state.roots], deleted_ones: 0, reading: state.reading });
    if (path === "/api/designs") return all();
    if (path === "/api/folders/look") {
      state.looked.push(key);
      if (state.pulled) return "Its drive is gone.|folder_gone";
      if (at && !state.folders.has(key)) return "This folder is not there any more.|unknown_folder";
      const here = under(key).filter((one) => !one.slice(key.length + (at ? 1 : 0)).includes("/")).sort();
      return { folders: here.map((one) => ({ name: one.split("/").at(-1), path: whereOf(one).path, more: under(one).length > 0 })), designs: [] };
    }
    asked.push([path, JSON.parse(JSON.stringify({ root, path: at, name, designs: ids }))]);
    if (state.wrong) return state.wrong;
    const made = at ? `${at}/${name}` : name;
    if (path === "/api/folders/new") state.folders.add(`${root}/${made}`);
    if (path === "/api/folders/rename") {
      const to = [...at.split("/").slice(0, -1), name].join("/");
      state.folders = new Set([...state.folders].map((one) => (liesIn(whereOf(one), { root, path: at }) ? `${root}/${to}${one.slice(key.length)}` : one)));
      state.designs = state.designs.map((one) => (liesIn(one, { root, path: at }) ? { ...one, path: to + one.path.slice(at.length) } : one));
      return { ...all(), path: to };
    }
    if (path === "/api/folders/remove") state.folders.delete(key);
    if (path === "/api/folders/put") {
      const moved = ids.filter((id) => !ids.includes(state.stuck) || ids.indexOf(id) < ids.indexOf(state.stuck));
      state.designs = state.designs.map((one) => (moved.includes(one.id) ? { ...one, root, path: at } : one));
      return { ...all(), moved, trouble: moved.length < ids.length ? "There is not enough room." : "" };
    }
    if (path === "/api/roots/remove") [state.roots, state.designs] = [state.roots.filter((one) => one.id !== root), state.designs.filter((one) => one.root !== root)];
    return { ...all(), path: made, added: state.added, deleted: ["k1"], stopped: 0, back: ["tray"] };
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string, more?: { body: string }) => {
    if (path.endsWith(".stands")) return new Response(null, { status: 404 }); // the small pictures
    if (path === "/api/folders/put") await state.waits;
    const data = answer(path, more ? JSON.parse(more.body) : {});
    return new Response(JSON.stringify(typeof data === "string" ? { ok: false, error: { message: data.split("|")[0], code: data.split("|")[1] } } : { ok: true, data }));
  }));
  return state;
}

const [onNew, onGone, onOpen] = [vi.fn(), vi.fn(), vi.fn()];
function Mine({ open = null }: { open?: string | null }) {
  const { all, designs, deleted, wrong, onAll } = useDesigns(null, false);
  const folders = useFolders(all);
  const { does, line } = useActions({ open, onAll, onOpen, onGone, onRename: vi.fn(), onSave: vi.fn() });
  return <><DesignsPage designs={designs} folders={folders} deleted={deleted} wrong={wrong} open={open} does={does} onAll={onAll} onNew={onNew} onGone={onGone} onClose={vi.fn()} />{line}</>;
}
const tree = () => within(screen.getByRole("tree", { name: "Folders" }));
const branch = (name: string) => tree().getByRole("treeitem", { name });
/** What can be seen in the tree, each as far in as it lies, and what is open with a star. */
const lines = () => tree().getAllByRole("treeitem").map((one) => "-".repeat(Number(one.getAttribute("aria-level")) - 1) + one.getAttribute("aria-label") + (one.getAttribute("aria-current") ? "*" : ""));
/** Only the folders. */
const seen = () => lines().filter((_, at) => !tree().getAllByRole("treeitem")[at]!.parentElement!.hasAttribute("data-design"));
/** At the right, beside the tree. */
const tileMenu = (title: string) => within(screen.getByRole("list", { name: "Designs" })).getByRole("button", { name: `More for ${title}` });
const pane = () => document.querySelector<HTMLElement>(".halves > .scroll")!;
const designs = () => within(screen.getByRole("region", { name: "My projects" })).queryAllByRole("list", { name: "Designs" }).flatMap((list) => within(list).getAllByRole("listitem").map((one) => one.querySelector("b")?.textContent));
/** From the bar on top: a design or a folder. */
const make = async (what: string) => {
  await userEvent.click(screen.getByRole("button", { name: "New" }));
  await userEvent.click(screen.getByRole("button", { name: what }));
};
const more = async (name: string, then: string) => {
  await userEvent.click(tree().getByRole("button", { name: `More for ${name}` }));
  await userEvent.click(screen.getByRole("button", { name: then }));
};
/** The page, with the first folder read. */
async function page(open?: string) {
  const state = maker();
  render(<Mine {...(open ? { open } : {})} />);
  await waitFor(() => expect(branch("Gifts")).toBeVisible());
  return state;
}
async function gifts() {
  const state = await page();
  await userEvent.click(branch("Gifts"));
  await waitFor(() => expect(branch("Diwali")).toBeVisible());
  return state;
}
beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("knows the way to a folder", () => {
  const roots = [{ id: "first", name: "Open Maker", shown: "", there: true }];
  const lamps = { root: "first", path: "Gifts/Diwali" };
  expect(way(lamps).map(keyOf)).toEqual(["first/", "first/Gifts", "first/Gifts/Diwali"]);
  expect(way(lamps).map(keyOf).map(whereOf)).toEqual(way(lamps));
  expect(wayOf(lamps, roots)).toBe("Open Maker / Gifts / Diwali");
  expect(nameOf({ root: "first", path: "" }, roots)).toBe("Open Maker");
  expect(liesIn(lamps, { root: "first", path: "Gifts" })).toBe(true);
  expect(liesIn({ root: "first", path: "Gifts 2" }, { root: "first", path: "Gifts" })).toBe(false);
  expect(liesIn(lamps, { root: "c1", path: "" })).toBe(false);
});

describe("the tree", () => {
  it("reads a folder when it opens, and shows only what lies in it", async () => {
    const { looked } = await page();
    expect(seen()).toEqual(["Open Maker*", "-Gifts", "-Workshop", "Client work", "Archive, not plugged in"]);
    expect(designs()).toEqual(["Tray"]);
    expect(looked).toEqual(["first/"]);
    await userEvent.click(branch("Gifts"));
    await waitFor(() => expect(seen()).toEqual(["Open Maker", "-Gifts*", "--Diwali", "-Workshop", "Client work", "Archive, not plugged in"]));
    expect(designs()).toEqual(["Vase", "Cup"]);
    expect(within(screen.getByRole("list", { name: "Folders in it" })).getByRole("button", { name: "Diwali 1 design" })).toBeVisible(); // the one in Lamps counts
    expect(looked).not.toContain("a1/");
  });

  it("is walked through with the arrow keys", async () => {
    await page();
    act(() => branch("Open Maker").focus());
    await userEvent.keyboard("{ArrowDown}{ArrowRight}");
    await waitFor(() => expect(seen()).toContain("--Diwali"));
    expect(seen()[0]).toBe("Open Maker*"); // it only unfolds
    await userEvent.keyboard("{ArrowRight}");
    expect(branch("Diwali")).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(seen()).toContain("--Diwali*"));
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}");
    expect(branch("Gifts")).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}");
    expect(branch("Gifts")).toHaveAttribute("aria-expanded", "false");
    await userEvent.keyboard("{End}");
    expect(branch("Archive, not plugged in")).toHaveFocus();
    await userEvent.keyboard("{Home}");
    expect(branch("Open Maker")).toHaveFocus();
    expect(tree().getAllByRole("treeitem").filter((one) => one.tabIndex === 0)).toHaveLength(1);
  });

  it("remembers what was open and unfolded", async () => {
    const state = maker();
    const { unmount } = render(<Mine />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    await userEvent.click(branch("Gifts"));
    await waitFor(() => expect(branch("Diwali")).toBeVisible());
    unmount();
    render(<Mine />);
    await waitFor(() => expect(seen()).toEqual(["Open Maker", "-Gifts*", "--Diwali", "-Workshop", "Client work", "Archive, not plugged in"]));
    state.pulled = true; // its drive went at this very moment: nobody forgets anything
    act(() => void window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(state.looked.length).toBeGreaterThan(5));
    expect(seen()).toContain("-Gifts*");
    state.pulled = false;
    state.folders = new Set(["first/Workshop"]); // deleted in Finder meanwhile
    act(() => void window.dispatchEvent(new Event("focus")));
    await waitFor(() => expect(seen()).toEqual(["Open Maker*", "-Workshop", "Client work", "Archive, not plugged in"]));
  });

  it("says what to do about a folder that isn't there", async () => {
    await page();
    await userEvent.click(branch("Archive, not plugged in"));
    expect(screen.getByText(/isn’t there right now/)).toHaveTextContent("/Volumes/Stick/Archive");
    await make("Design");
    expect(onNew).toHaveBeenCalledWith({ root: "first", path: "" }); // it can't lie in there
    expect(screen.getByRole("status")).toHaveTextContent("Not plugged in"); // and not that there is nothing in it
    await userEvent.click(tree().getByRole("button", { name: "More for Archive" }));
    expect(screen.getAllByRole("button", { name: /Rename|Show in|New folder in it|Take out of the list/ }).map((one) => one.textContent?.trim())).toEqual(["Take out of the list"]);
  });
});

describe("the designs in the tree", () => {
  const held = (id: string) => ({ dataTransfer: { types: [DRAGGED], getData: () => id, setData: vi.fn(), effectAllowed: "" } });

  it("stand under the folders of each folder, by their names, and an arrow is beside every folder that holds something", async () => {
    const state = maker();
    state.designs.push({ ...state.designs[0]!, id: "old", title: "Old", archived: true, path: "Gifts" }, { ...state.designs[0]!, id: "jig", title: "Jig", path: "Workshop" });
    render(<Mine />);
    await waitFor(() => expect(lines()).toEqual(["Open Maker*", "-Gifts", "-Workshop", "-Tray", "Client work", "Archive, not plugged in"]));
    expect(branch("Workshop")).toHaveAttribute("aria-expanded", "false"); // there is no folder in it
    fireEvent.click(branch("Workshop").querySelector(".twist")!);
    expect(lines()).toContain("--Jig");
    expect(lines()[0]).toBe("Open Maker*"); // the arrow only unfolds
    await userEvent.click(branch("Gifts"));
    await waitFor(() => expect(lines()).toEqual(["Open Maker", "-Gifts*", "--Diwali", "--Cup", "--Vase", "-Workshop", "--Jig", "-Tray", "Client work", "Archive, not plugged in"]));
    expect(branch("Vase")).toHaveAttribute("data-hint", "Vase");
    expect(branch("Vase").querySelector(".thumb")).toBeInTheDocument();
  });

  it("open with a press or with Enter, and the one that is open or was last is marked", async () => {
    const { unmount } = render(<Mine open={(maker(), "cup")} />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    unmount();
    await gifts(); // a new one is being begun now
    expect(lines()).toContain("--Cup*");
    await userEvent.click(branch("Tray"));
    expect(onOpen).toHaveBeenLastCalledWith("tray");
    act(() => branch("Diwali").focus());
    await userEvent.keyboard("{ArrowDown}{ArrowRight}{ArrowDown}");
    expect(branch("Vase")).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(onOpen).toHaveBeenLastCalledWith("vase");
    await userEvent.keyboard("{ArrowLeft}");
    expect(branch("Gifts")).toHaveFocus();
  });

  it("have the same menu as at the right, and get their other name where one asked for it", async () => {
    const { asked } = await gifts();
    fireEvent.contextMenu(branch("Vase"));
    expect(screen.getAllByRole("button", { name: /^(Open|Rename|Duplicate|Move to a folder|Download|Archive|Delete)$/ })).toHaveLength(7);
    await userEvent.click(screen.getByRole("button", { name: "Rename" }));
    expect(tree().getByRole("textbox", { name: "Another name for Vase" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    await more("Cup", "Move to a folder");
    const where = within(screen.getByRole("tree", { name: "Into which folder" }));
    expect(where.queryByRole("treeitem", { name: "Vase" })).toBeNull(); // here one chooses a folder
    await userEvent.click(where.getByRole("treeitem", { name: "Workshop" }));
    expect(await screen.findByText("“Cup” is in “Workshop” now.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(lines()).toContain("--Cup"));
    expect(asked).toEqual([["/api/folders/put", { designs: ["cup"], root: "first", path: "Workshop" }], ["/api/folders/put", { designs: ["cup"], root: "first", path: "Gifts" }]]);
  });

  it("are dragged to the right side and back, and beside another one", async () => {
    const { asked } = await gifts();
    const puts = () => asked.map(([, given]) => { const { designs, path } = given as { designs: string[]; path: string }; return `${designs.join()} to ${path || "the first"}`; });
    fireEvent.dragStart(branch("Tray"), held("tray"));
    fireEvent.dragOver(branch("Open Maker"), held("tray"));
    expect(branch("Open Maker")).not.toHaveAttribute("data-over"); // it lies there
    fireEvent.dragOver(pane(), held("tray"));
    expect(pane()).toHaveAttribute("data-over");
    fireEvent.drop(pane(), held("tray"));
    fireEvent.dragEnd(branch("Tray"));
    await waitFor(() => expect(lines()).toContain("--Tray"));

    await userEvent.click(branch("Open Maker"));
    expect(designs()).toEqual([]);
    const inner = screen.getByRole("button", { name: /^Workshop/ }).closest("li")!; // a folder in the open one takes it, and the open one doesn't as well
    fireEvent.dragStart(branch("Vase"), held("vase"));
    fireEvent.dragOver(inner, held("vase"));
    expect([inner.hasAttribute("data-over"), pane().hasAttribute("data-over")]).toEqual([true, false]);
    fireEvent.drop(inner, held("vase"));
    fireEvent.dragEnd(branch("Vase"));
    await waitFor(() => expect(lines()).not.toContain("--Vase"));
    fireEvent.dragStart(branch("Cup"), held("cup"));
    fireEvent.drop(pane(), held("cup"));
    fireEvent.dragEnd(branch("Cup"));
    await waitFor(() => expect(designs()).toEqual(["Cup"]));
    const cup = screen.getByRole("button", { name: /^Cup/ }).closest("li")!;
    fireEvent.dragStart(cup, held("cup"));
    fireEvent.dragOver(branch("Tray"), held("cup")); // beside that one
    expect(branch("Gifts")).toHaveAttribute("data-over");
    expect(branch("Tray")).not.toHaveAttribute("data-over");
    fireEvent.drop(branch("Tray"), held("cup"));
    await waitFor(() => expect(puts()).toEqual(["tray to Gifts", "vase to Workshop", "cup to the first", "cup to Gifts"]));
  });
});

describe("folders", () => {
  it("are made in the one that is open, or in the one that was pointed at", async () => {
    const { asked } = await gifts();
    await make("Folder");
    expect(screen.getByRole("textbox", { name: "Name of the new folder" })).toHaveFocus();
    await userEvent.keyboard("Birthdays{Enter}");
    await waitFor(() => expect(branch("Birthdays")).toBeVisible());
    await more("Workshop", "New folder in it");
    await userEvent.keyboard("Jigs{Enter}");
    await waitFor(() => expect(seen()).toContain("--Jigs"));
    expect(asked).toEqual([["/api/folders/new", { root: "first", path: "Gifts", name: "Birthdays" }], ["/api/folders/new", { root: "first", path: "Workshop", name: "Jigs" }]]);
    expect(seen()).toContain("-Workshop*");
  });

  it("get another name, and stay open under it", async () => {
    const { asked } = await gifts();
    await userEvent.click(branch("Diwali"));
    await more("Gifts", "Rename");
    await userEvent.keyboard("Presents{Enter}");
    await waitFor(() => expect(seen()).toEqual(["Open Maker", "-Presents", "--Diwali*", "---Lamps", "-Workshop", "Client work", "Archive, not plugged in"]));
    expect(asked).toEqual([["/api/folders/rename", { root: "first", path: "Gifts", name: "Presents" }]]);
  });

  it("say why something can't be done", async () => {
    const state = await gifts();
    state.wrong = "There is already something called “Workshop”.";
    fireEvent.contextMenu(branch("Gifts"));
    await userEvent.click(screen.getByRole("button", { name: "Rename" }));
    await userEvent.keyboard("Workshop{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("already something called");
    expect(branch("Gifts")).toBeVisible();
  });

  it("can be removed only when they are empty", async () => {
    const { asked } = await gifts();
    await userEvent.click(tree().getByRole("button", { name: "More for Diwali" }));
    expect(screen.queryByRole("button", { name: /Remove/ })).toBeNull();
    await userEvent.keyboard("{Escape}");
    await more("Workshop", "Remove this empty folder");
    await waitFor(() => expect(seen()).not.toContain("-Workshop"));
    expect(asked).toEqual([["/api/folders/remove", { root: "first", path: "Workshop" }]]);
  });

  it("from elsewhere are added, and taken out of the list again", async () => {
    const { asked } = await page("number");
    await userEvent.click(screen.getByRole("button", { name: "Add folder" }));
    await waitFor(() => expect(seen()).toContain("-Hotel*")); // it was in the list already, and is shown
    await userEvent.click(tree().getByRole("button", { name: "More for Open Maker" }));
    expect(screen.queryByRole("button", { name: /Rename|Take out/ })).toBeNull();
    await userEvent.keyboard("{Escape}");
    await more("Client work", "Take out of the list");
    expect(await screen.findByText("“Client work” is out of the list. Everything in it is still where it was.")).toBeVisible();
    expect(seen()).toEqual(["Open Maker*", "-Gifts", "-Workshop", "Archive, not plugged in"]);
    expect(onGone).toHaveBeenCalledOnce(); // the open design lay in it
    expect(asked.map(([path]) => path)).toEqual(["/api/roots/ask", "/api/roots/remove"]);
  });

  it("nothing happens when nobody chose one", async () => {
    const state = await page();
    state.added = null;
    await userEvent.click(screen.getByRole("button", { name: "Add folder" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Add folder" })).toBeEnabled());
    expect(seen()[0]).toBe("Open Maker*");
  });
});

describe("designs", () => {
  const moveTo = (name: string) => userEvent.click(within(screen.getByRole("tree", { name: "Into which folder" })).getByRole("treeitem", { name }));

  it("are moved from their menu, and back with Undo", async () => {
    const { asked } = await gifts();
    await userEvent.click(tileMenu("Vase"));
    await userEvent.click(screen.getByRole("button", { name: "Move to a folder" }));
    expect(within(screen.getByRole("tree", { name: "Into which folder" })).getByRole("treeitem", { name: "Gifts" })).toHaveFocus();
    await moveTo("Archive, not plugged in"); // nothing can go there
    await moveTo("Workshop");
    expect(await screen.findByText("“Vase” is in “Workshop” now.")).toBeVisible();
    expect(designs()).toEqual(["Cup"]);
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(designs()).toEqual(["Vase", "Cup"]));
    expect(asked).toEqual([["/api/folders/put", { designs: ["vase"], root: "first", path: "Workshop" }], ["/api/folders/put", { designs: ["vase"], root: "first", path: "Gifts" }]]);
  });

  it("name three of many that have gone, and how many more", async () => {
    const state = maker();
    const more = ["Jig", "Hook", "Tray", "Lamp"].map((title) => ({ ...state.designs[1]!, id: title.toLowerCase(), title }));
    state.designs.push(...more);
    render(<Mine />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    await userEvent.click(branch("Gifts"));
    await waitFor(() => expect(designs()).toHaveLength(6));
    for (const name of [/^Vase/, /^Cup/, /^Jig/, /^Hook/, /^Tray/, /^Lamp/]) fireEvent.click(screen.getByRole("button", { name }), { metaKey: true });
    state.stuck = "lamp";
    fireEvent.drop(branch("Workshop"), { dataTransfer: { types: [DRAGGED], getData: () => "vase" } });
    expect(await screen.findByRole("alert")).toHaveTextContent("“Vase”, “Cup”, “Jig” and 2 more are in “Workshop” now, and the rest is where it was.");
  });

  it("say which ones have gone when one can’t, and Undo takes back just those", async () => {
    const state = maker();
    state.designs.push({ ...state.designs[1]!, id: "jig", title: "Jig" });
    render(<Mine />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    await userEvent.click(branch("Gifts"));
    await waitFor(() => expect(designs()).toEqual(["Vase", "Cup", "Jig"]));
    for (const name of [/^Vase/, /^Cup/, /^Jig/]) fireEvent.click(screen.getByRole("button", { name }), { metaKey: true });
    state.stuck = "jig";
    fireEvent.drop(branch("Workshop"), { dataTransfer: { types: [DRAGGED], getData: () => "vase" } });
    expect(await screen.findByRole("alert")).toHaveTextContent("“Vase” and “Cup” are in “Workshop” now, and the rest is where it was. There is not enough room.");
    expect(designs()).toEqual(["Jig"]);
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(designs()).toEqual(["Vase", "Cup", "Jig"]));
    expect(state.asked.at(-1)).toEqual(["/api/folders/put", { designs: ["vase", "cup"], root: "first", path: "Gifts" }]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("say that they are moving to another disk, for as long as it takes", async () => {
    const state = await gifts();
    let arrive = () => undefined as void;
    state.waits = new Promise((done) => (arrive = done));
    fireEvent.contextMenu(screen.getByRole("button", { name: /^Vase/ }));
    await userEvent.click(screen.getByRole("button", { name: "Move to a folder" }));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fireEvent.click(within(screen.getByRole("tree", { name: "Into which folder" })).getByRole("treeitem", { name: "Client work" }));
    expect(await screen.findByText(/^Moving “Vase”/)).toBeVisible();
    act(() => void vi.advanceTimersByTime(30_000));
    expect(screen.getByText(/^Moving “Vase”/)).toBeVisible();
    await act(async () => arrive());
    expect(await screen.findByText("“Vase” is in “Client work” now.")).toBeVisible();
  });

  it("go into a new folder beside them", async () => {
    const { asked } = await gifts();
    await userEvent.click(tileMenu("Cup"));
    await userEvent.click(screen.getByRole("button", { name: "Move to a folder" }));
    await userEvent.click(screen.getByRole("button", { name: "Into a new folder" }));
    await userEvent.keyboard("For Maya{Enter}");
    await waitFor(() => expect(designs()).toEqual(["Vase"]));
    expect(asked).toEqual([["/api/folders/new", { root: "first", path: "Gifts", name: "For Maya" }], ["/api/folders/put", { designs: ["cup"], root: "first", path: "Gifts/For Maya" }]]);
  });

  it("are dropped on a folder, all the chosen ones together, and nothing else can be", async () => {
    const { asked } = await gifts();
    const held = (id: string, types = [DRAGGED]) => ({ dataTransfer: { types, getData: () => id } });
    fireEvent.drop(branch("Workshop"), held("x", ["Files"]));
    fireEvent.drop(branch("Gifts"), held("vase")); // it is there already
    expect(asked).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: /^Vase/ }), { metaKey: true });
    fireEvent.click(screen.getByRole("button", { name: /^Cup/ }), { metaKey: true });
    fireEvent.dragEnter(branch("Workshop"), held("cup"));
    expect(branch("Workshop")).toHaveAttribute("data-over");
    fireEvent.drop(branch("Workshop"), held("cup"));
    expect(branch("Workshop")).not.toHaveAttribute("data-over");
    expect(await screen.findByText("2 designs are in “Workshop” now.")).toBeVisible();
    expect(asked).toEqual([["/api/folders/put", { designs: ["vase", "cup"], root: "first", path: "Workshop" }]]);
  });

  it("unfold a folder that they are held over for a moment", async () => {
    await page();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fireEvent.dragEnter(branch("Gifts"), { dataTransfer: { types: [DRAGGED] } });
    expect(branch("Gifts")).toHaveAttribute("aria-expanded", "false");
    act(() => void vi.advanceTimersByTime(700));
    expect(branch("Gifts")).toHaveAttribute("aria-expanded", "true");
  });

  it("are found in every folder, and each says where it lies", async () => {
    await page();
    await userEvent.type(screen.getByRole("searchbox"), "n");
    expect(designs()).toEqual(["Lantern", "Number"]);
    expect(screen.getByRole("button", { name: /^Number/ })).toHaveTextContent("Client work / Hotel");
    expect(screen.queryByRole("list", { name: "Folders in it" })).toBeNull();
    await userEvent.click(branch("Workshop")); // whoever goes somewhere doesn't search any more
    expect(screen.getByRole("searchbox")).toHaveValue("");
    expect(screen.getByText(/nothing in here yet/)).toBeVisible();
  });

  it("are let go when another folder opens", async () => {
    await gifts();
    fireEvent.click(screen.getByRole("button", { name: /^Vase/ }), { metaKey: true });
    expect(screen.getByRole("toolbar")).toHaveTextContent("1 of 2 chosen");
    await userEvent.click(branch("Workshop"));
    await userEvent.click(branch("Gifts"));
    expect(screen.queryByRole("toolbar")).toBeNull();
  });

  it("new ones begin in the open folder, and are saved there", async () => {
    await gifts();
    await make("Design");
    const into = { root: "first", path: "Gifts" };
    expect(onNew).toHaveBeenCalledWith(into);
    const sent: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn(async (path: string, more?: { body: string }) => {
      if (path === "/api/say" || path === "/api/examples" || path === "/api/lines") sent.push(JSON.parse(more!.body));
      return new Response(JSON.stringify({ ok: false, error: { message: "No" } }), { status: 400 });
    }));
    const { result } = renderHook(useMaker);
    await act(async () => void (await result.current.send("A lamp", null, [], into)));
    await act(async () => void (await result.current.example("lantern", into)));
    await act(async () => void (await result.current.example("lantern")));
    await act(async () => void (await result.current.line("lithophane-lamp", into)));
    expect(sent).toEqual([{ message: "A lamp", ...into }, { name: "lantern", ...into }, { name: "lantern" }, { name: "lithophane-lamp", ...into }]);
  });

  it("the start page says where the new one will lie, and that can be taken away", async () => {
    const onInto = vi.fn();
    const start = { health: null, does: { look: vi.fn(), change: vi.fn(), test: vi.fn() }, onExample: vi.fn(), onMore: vi.fn(), onSettings: vi.fn(), onSend: vi.fn(), onInto };
    const { rerender } = render(<Start {...start} into="Gifts" />);
    expect(screen.getByText("in Gifts")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Not in Gifts" }));
    expect(onInto).toHaveBeenCalledOnce();
    rerender(<Start {...start} into={null} />);
    expect(screen.queryByText("in Gifts")).toBeNull();
  });

  it("come one after the other while a large folder is looked through", async () => {
    const state = maker();
    state.reading = true;
    const [last] = state.designs.splice(0, 1);
    render(<Mine />);
    expect(await screen.findByText("Still looking through your folders")).toBeVisible();
    expect((await screen.findByRole("button", { name: "Gifts" })).textContent?.trim()).toBe("Gifts"); // no number that is wrong a moment later
    state.designs.unshift(last!);
    state.reading = false;
    await waitFor(() => expect(designs()).toEqual(["Tray"]), { timeout: 2500 });
    expect(screen.getByRole("button", { name: "Gifts 3 designs" })).toBeVisible();
    expect(screen.queryByText("Still looking through your folders")).toBeNull();
  });
});

describe("as in a file manager", () => {
  const way = () => within(screen.getByRole("navigation", { name: "The way to this folder" })).getAllByRole("button").map((one) => one.textContent!.trim());
  const says = (what: string) => expect(screen.getByRole("status")).toHaveTextContent(what);

  it("goes back and forth, also with the keys, and says where one is and what is there", async () => {
    await gifts();
    says("1 folder, 2 designs");
    expect(way()).toEqual(["Open Maker", "Gifts"]);
    expect(screen.getByRole("button", { name: "Forward" })).toBeDisabled();
    await userEvent.click(branch("Workshop"));
    says("0 designs");
    await userEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(seen()).toContain("-Gifts*");
    await userEvent.keyboard("{Meta>}[[{/Meta}");
    expect(seen()[0]).toBe("Open Maker*");
    expect(screen.getByRole("button", { name: "Back" })).toBeDisabled();
    await userEvent.keyboard("{Meta>}]{/Meta}");
    expect(seen()).toContain("-Gifts*");
    await userEvent.click(within(screen.getByRole("navigation", { name: "The way to this folder" })).getByRole("button", { name: "Open Maker" }));
    expect(seen()[0]).toBe("Open Maker*");
    expect(screen.queryByRole("navigation", { name: "The way to this folder" })).toBeNull(); // here it leads nowhere
    says("2 folders, 1 design");
    expect(screen.getByRole("button", { name: "Forward" })).toBeDisabled(); // from here it goes on anew
  });

  it("shows them as a list, sorted by its columns, and remembers both", async () => {
    const state = maker();
    state.designs[1]!.size_mm = [300, 10, 10];
    const { unmount } = render(<Mine />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    await userEvent.click(branch("Gifts"));
    await userEvent.click(screen.getByRole("button", { name: "List" }));
    expect(screen.getByRole("button", { name: /^Vase/ })).toHaveTextContent("300 × 10 × 10 mm");
    await userEvent.click(screen.getByRole("button", { name: "Name" }));
    expect(designs()).toEqual(["Cup", "Vase"]);
    unmount();
    render(<Mine />);
    await waitFor(() => expect(designs()).toEqual(["Cup", "Vase"]));
    await userEvent.click(screen.getByRole("button", { name: "Size" }));
    expect(designs()).toEqual(["Vase", "Cup"]);
  });

  it("chooses all with the key, and says at the bottom what can be done with them", async () => {
    await gifts();
    await userEvent.keyboard("{Meta>}a{/Meta}");
    const bar = screen.getByRole("toolbar", { name: "The chosen designs" });
    expect(bar).toHaveTextContent("2 of 2 chosen");
    expect(within(bar).getAllByRole("button").map((one) => one.textContent?.trim() || one.getAttribute("aria-label"))).toEqual(["Archive", "Download as 3MF", "Move to a folder", "Delete", "Choose none"]);
  });

  it("takes what is dropped on Deleted, also while it is still empty, and Undo brings it back", async () => {
    const state = await page();
    fireEvent.drop(screen.getByRole("button", { name: "Deleted" }), { dataTransfer: { types: [DRAGGED], getData: () => "tray" } });
    expect(await screen.findByText("“Tray” is deleted.")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(state.asked.map(([path]) => path)).toEqual(["/api/designs/delete", "/api/deleted/back"]));
  });

  it("puts away what is dropped on Archived or Deleted, and shows it there", async () => {
    const state = maker();
    state.designs.push({ ...state.designs[0]!, id: "old", title: "Old", archived: true, path: "Gifts" });
    render(<Mine />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    const archived = screen.getByRole("button", { name: "Archived 1" });
    fireEvent.drop(archived, { dataTransfer: { types: [DRAGGED], getData: () => "tray" } });
    await waitFor(() => expect(state.asked.map(([path]) => path)).toEqual(["/api/designs/archive"]));
    await userEvent.click(archived);
    expect(within(screen.getByRole("list", { name: "Archived" })).getByRole("button", { name: /^Old/ })).toHaveTextContent("Open Maker / Gifts");
    expect(screen.queryByRole("navigation", { name: "The way to this folder" })).toBeNull();
  });

  it("leaves an archived one alone that is only dragged about in there, so that Undo can't bring it out", async () => {
    const state = maker();
    state.designs.push({ ...state.designs[0]!, id: "old", title: "Old", archived: true, path: "Gifts" });
    render(<Mine />);
    await waitFor(() => expect(branch("Gifts")).toBeVisible());
    await userEvent.click(screen.getByRole("button", { name: "Archived 1" }));
    const held = { dataTransfer: { types: [DRAGGED], setData: vi.fn(), getData: () => "old" } };
    fireEvent.dragStart(screen.getByRole("list", { name: "Archived" }).querySelector("li")!, held);
    fireEvent.drop(pane(), held);
    fireEvent.drop(screen.getByRole("button", { name: "Archived 1" }), held);
    await act(async () => {});
    expect(state.asked).toEqual([]);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });
});
