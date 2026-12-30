import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import type { Deleted } from "../api/types";
import { FIRST, type Where } from "../explorer/where";
import { DesignsPage } from "./DesignsPage";
import { Sidebar } from "./Sidebar";
import { useActions } from "./useActions";
import type { Listed } from "./useShell";
import { FOLDERS, NOTHING } from "../test/folders";

const one = (title: string, more: Partial<Listed> = {}): Listed => ({ id: title.toLowerCase(), title, versions: 2, shown: 2, busy: false, changed_at: "2026-12-23T10:00:00Z", root: "first", path: "", archived: false, size_mm: [10, 20, 30], news: false, ...more });
const all = NOTHING;
const around = { onAll: vi.fn(), onOpen: vi.fn(), onGone: vi.fn(), onRename: vi.fn().mockResolvedValue(undefined), onSave: vi.fn() };

function server(answers: Record<string, object>) {
  const asked: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, more?: { body: string }) => {
    if (path.endsWith(".stands")) return new Response(null, { status: 404 }); // the small pictures
    asked.push([path, more ? JSON.parse(more.body) : null]);
    const data = answers[path] as { error?: string } | undefined;
    return new Response(JSON.stringify(!data || data.error ? { ok: false, error: { message: data?.error ?? `Nothing at ${path}` } } : { ok: true, data }), { status: !data || data.error ? 400 : 200 });
  }));
  return asked;
}
function Mine({ designs, open = null, deleted = 0 }: { designs: Listed[]; open?: string | null; deleted?: number }) {
  const { does, line, hush } = useActions({ open, ...around });
  const [here, go] = useState<Where>(FIRST);
  return <><DesignsPage designs={designs} folders={{ ...FOLDERS, here, go }} deleted={deleted} wrong="" open={open} does={does} onAll={around.onAll} onBack={hush} onNew={vi.fn()} onGone={vi.fn()} onClose={vi.fn()} />{line}</>;
}
const more = async (title: string, then: string) => {
  await userEvent.click(screen.getAllByRole("button", { name: `More for ${title}` }).at(-1)!); // on its tile, and not in the tree
  await userEvent.click(screen.getByRole("button", { name: then }));
};
const tile = (title: string) => screen.getByRole("button", { name: new RegExp(`^${title}`) });
beforeEach(() => vi.clearAllMocks());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("taking a design along", () => {
  const files = () => {
    const taken: (string | null)[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      taken.push(this.getAttribute("href"));
    });
    return taken;
  };
  const download = async (title: string) => {
    await more(title, "Download");
    await userEvent.click(screen.getByRole("button", { name: /^3MF/ }));
  };
  afterEach(() => void vi.restoreAllMocks());

  it("takes the sizes that were on the screen, whether it is open or not", async () => {
    const taken = files();
    server({ "/api/settle": { number: 5 } });
    around.onSave.mockResolvedValue({ number: 7 });
    render(<Mine designs={[one("Vase"), one("Tray")]} open="tray" />);
    await download("Vase");
    await waitFor(() => expect(taken).toEqual(["/api/designs/vase/5.3mf"]));
    expect(around.onSave).not.toHaveBeenCalled();
    await download("Tray");
    await waitFor(() => expect(taken.at(-1)).toBe("/api/designs/tray/7.3mf"));
  });

  it("gives nothing at all when they can't be saved", async () => {
    const taken = files();
    const asked = server({ "/api/designs/duplicate": { ...all, design: "tray-2" } });
    around.onSave.mockResolvedValue(null);
    render(<Mine designs={[one("Tray")]} open="tray" />);
    await download("Tray");
    await more("Tray", "Duplicate");
    await waitFor(() => expect(around.onSave).toHaveBeenCalledTimes(2));
    expect([taken, asked]).toEqual([[], []]);
    expect(around.onOpen).not.toHaveBeenCalled();
  });

  it("makes a second one of a design that has nothing drawn yet, and opens it", async () => {
    const asked = server({ "/api/designs/duplicate": { ...all, design: "tray-2" } });
    render(<Mine designs={[one("Tray", { versions: 0, shown: 0 })]} open="tray" />);
    await more("Tray", "Duplicate");
    await waitFor(() => expect(asked).toEqual([["/api/designs/duplicate", { design: "tray" }]]));
    expect(around.onOpen).toHaveBeenCalledExactlyOnceWith("tray-2");
  });

  it("opens the new design after duplicating from the list, and stays put when it fails", async () => {
    server({ "/api/settle": { number: 2 }, "/api/designs/duplicate": { error: "“Vase” could not be duplicated. Is the disk full?" } });
    render(<Mine designs={[one("Vase")]} />);
    await more("Vase", "Duplicate");
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be duplicated");
    expect(around.onOpen).not.toHaveBeenCalled();

    server({ "/api/settle": { number: 2 }, "/api/designs/duplicate": { ...all, design: "vase-2" } });
    await more("Vase", "Duplicate");
    await waitFor(() => expect(around.onOpen).toHaveBeenCalledExactlyOnceWith("vase-2"));
  });
});

describe("deleting", () => {
  it.each(["tray", "vase"])("only undoes the completed part of a failed deletion with %s open", async (open) => {
    const asked = server({
      "/api/designs/delete": { ...all, deleted: ["k1"], removed: ["vase"], trouble: "Tray could not be deleted.", stopped: 0 },
      "/api/deleted/back": { ...all, back: ["vase"] },
    });
    function Page() {
      const { does, line } = useActions({ open, ...around });
      return <><button onClick={() => does.delete([one("Vase"), one("Tray"), one("Mug")])}>Delete selected</button>{line}</>;
    }
    render(<Page />);
    await userEvent.click(screen.getByRole("button", { name: "Delete selected" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Vase.*deleted.*Tray could not be deleted/);
    expect(around.onGone).toHaveBeenCalledTimes(open === "vase" ? 1 : 0);
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(around.onAll).toHaveBeenCalledTimes(2));
    expect(asked.at(-1)).toEqual(["/api/deleted/back", { deleted: ["k1"] }]);
    expect(around.onOpen).toHaveBeenCalledTimes(open === "vase" ? 1 : 0);
  });

  it("goes at once, and Undo brings it back and opens it again", async () => {
    const asked = server({ "/api/designs/delete": { ...all, deleted: ["k1"], stopped: 1 }, "/api/deleted/back": { ...all, back: ["vase"] } });
    render(<Mine designs={[one("Vase"), one("Tray")]} open="vase" />);
    await more("Vase", "Delete");
    expect(await screen.findByText("“Vase” is deleted. Your AI has stopped.")).toBeVisible();
    expect(around.onGone).toHaveBeenCalledOnce();
    expect(around.onAll).toHaveBeenCalledOnce();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(around.onOpen).toHaveBeenCalledWith("vase"));
    expect(asked).toEqual([["/api/designs/delete", { designs: ["vase"] }], ["/api/deleted/back", { deleted: ["k1"] }]]);
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
  });

  it("Undo asks for the design as the page is by then, when it isn't open any more", async () => {
    server({ "/api/designs/delete": { ...all, deleted: ["k1"], stopped: 0 }, "/api/deleted/back": { ...all, back: ["vase"] } });
    const opened = vi.fn();
    function Page({ open }: { open: string | null }) {
      const { does, line } = useActions({ open, ...around, onOpen: (id) => id !== open && opened(id) }); // like the page: what is open isn't opened again
      return <><button type="button" onClick={() => does.delete([one("Vase")])}>Delete it</button>{line}</>;
    }
    const { rerender } = render(<Page open="vase" />);
    await userEvent.click(screen.getByRole("button", { name: "Delete it" }));
    await screen.findByText("“Vase” is deleted.");
    rerender(<Page open={null} />);
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(opened).toHaveBeenCalledWith("vase"));
  });

  it("offers Undo for ten seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    server({ "/api/designs/delete": { ...all, deleted: ["k1"], stopped: 0 } });
    render(<Mine designs={[one("Vase")]} />);
    await more("Vase", "Delete");
    expect(await screen.findByRole("button", { name: "Undo" })).toBeVisible();
    act(() => void vi.advanceTimersByTime(9_000));
    expect(screen.getByRole("button", { name: "Undo" })).toBeVisible();
    act(() => void vi.advanceTimersByTime(1_500));
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
    expect(around.onGone).not.toHaveBeenCalled(); // it wasn't the open one
  });

  it("says why it could not be done, and that stays", async () => {
    server({ "/api/designs/delete": { error: "“Vase” could not be deleted. It is still where it was." } });
    render(<Mine designs={[one("Vase")]} />);
    await more("Vase", "Delete");
    expect(await screen.findByRole("alert")).toHaveTextContent("still where it was");
  });

  it("offers no Undo any more when it was brought back by hand", async () => {
    server({ "/api/designs/delete": { ...all, deleted: ["k1"], stopped: 0 }, "/api/deleted": { deleted: [{ key: "k1", design: "vase", title: "Vase", at: "2026-12-23T10:00:00Z", from: "Open Maker", bytes: 700 }] }, "/api/deleted/back": { ...all, back: ["vase"] } });
    render(<Mine designs={[one("Vase")]} deleted={1} />);
    await more("Vase", "Delete");
    expect(await screen.findByRole("button", { name: "Undo" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Deleted 1" }));
    await userEvent.click(await screen.findByRole("button", { name: "Bring back" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Undo" })).toBeNull());
  });

  it("is for good only after a second question", async () => {
    const prefix = "open-maker.slicing.v1/";
    for (const entry of ["vase/1", "vase/2", "tray/1"]) localStorage.setItem(prefix + entry, "saved");
    sessionStorage.setItem(prefix + "vase/2/view", "preview");
    const gone: Deleted[] = [{ key: "k1", design: "vase", title: "Vase", at: "2026-12-23T10:00:00Z", from: "Open Maker / Gifts", bytes: 2_400_000 }, { key: "k2", design: "tray", title: "Tray", at: "2026-12-23T09:00:00Z", from: "Open Maker", bytes: 700 }];
    const asked = server({ "/api/deleted": { deleted: gone }, "/api/deleted/remove": { deleted: [gone[1]!] }, "/api/designs": all });
    render(<Mine designs={[]} deleted={2} />);
    await userEvent.click(screen.getByRole("button", { name: "Deleted 2" }));
    expect(await screen.findByText(/They take 2.4 MB/)).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Remove for good" })[0]!);
    expect(screen.getByRole("alert")).toHaveTextContent("Remove “Vase”? This can’t be undone.");
    expect(asked.map(([path]) => path)).not.toContain("/api/deleted/remove");
    await userEvent.click(screen.getByRole("button", { name: "Keep" }));
    expect(screen.queryByRole("alert")).toBeNull();
    await userEvent.click(screen.getAllByRole("button", { name: "Remove for good" })[0]!);
    await userEvent.click(within(screen.getByRole("alert")).getByRole("button", { name: "Remove for good" }));
    await waitFor(() => expect(asked).toContainEqual(["/api/deleted/remove", { deleted: ["k1"] }]));
    await waitFor(() => expect(screen.queryByText("Vase")).toBeNull());
    await waitFor(() => expect(localStorage.getItem(prefix + "vase/1")).toBeNull());
    expect(localStorage.getItem(prefix + "vase/2")).toBeNull();
    expect(sessionStorage.getItem(prefix + "vase/2/view")).toBeNull();
    expect(localStorage.getItem(prefix + "tray/1")).toBe("saved");
    localStorage.removeItem(prefix + "tray/1");
  });
});

describe("archiving", () => {
  it("takes it out of the list and of Recent, and it can be opened where it is", async () => {
    const asked = server({ "/api/designs/archive": all });
    const { unmount } = render(<Mine designs={[one("Vase", { archived: true }), one("Tray")]} />);
    expect(within(screen.getByRole("list", { name: "Designs" })).queryByText("Vase")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Archived 1" }));
    const away = screen.getByRole("list", { name: "Archived" });
    await userEvent.click(within(away).getByRole("button", { name: /^Vase/ }));
    expect(around.onOpen).toHaveBeenCalledWith("vase");
    expect(asked).toEqual([]);
    await more("Vase", "Bring back");
    expect(asked).toEqual([["/api/designs/archive", { designs: ["vase"], archived: false }]]);
    unmount();
    const { does } = { does: { open: vi.fn(), rename: vi.fn(), duplicate: vi.fn(), put: vi.fn(), putNew: vi.fn(), show: vi.fn(), save: vi.fn(), archive: vi.fn(), delete: vi.fn() } };
    render(<Sidebar shell={{ folded: false, over: false, onFold: vi.fn() }} place="make" health={null} designs={[one("Vase", { archived: true }), one("Tray")]} folders={FOLDERS} open={null} does={does} onNew={vi.fn()} onOpen={vi.fn()} onGo={vi.fn()} onSettings={vi.fn()} />);
    expect(within(screen.getByRole("list", { name: "Recent" })).queryByText("Vase")).toBeNull();
    fireEvent.contextMenu(within(screen.getByRole("list", { name: "Recent" })).getByRole("listitem"));
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(does.delete).toHaveBeenCalledWith([expect.objectContaining({ id: "tray" })]);
  });
});

describe("several at once", () => {
  const five = ["Ant", "Bee", "Cat", "Dog", "Elk"].map((title) => one(title));

  it("are chosen with ⌘ and Shift, and deleted with the key", async () => {
    const asked = server({ "/api/designs/delete": { ...all, deleted: ["1", "2", "3"], stopped: 0 } });
    render(<Mine designs={five} />);
    const user = userEvent.setup();
    await user.keyboard("{Meta>}");
    await user.click(tile("Bee"));
    await user.keyboard("{/Meta}{Shift>}");
    await user.click(tile("Dog"));
    await user.keyboard("{/Shift}");
    expect(screen.getByRole("toolbar")).toHaveTextContent("3 of 5 chosen");
    expect(tile("Cat")).toHaveAttribute("aria-pressed", "true");
    expect(tile("Elk")).toHaveAttribute("aria-pressed", "false");
    expect(around.onOpen).not.toHaveBeenCalled();
    await user.keyboard("{Delete}");
    expect(asked).toEqual([["/api/designs/delete", { designs: ["bee", "cat", "dog"] }]]);
    expect(await screen.findByText("3 designs are deleted.")).toBeVisible();
    expect(screen.queryByRole("toolbar")).toBeNull();
  });

  it("are let go with Escape, and then a press opens again", async () => {
    server({});
    render(<Mine designs={five} />);
    fireEvent.click(tile("Bee"), { metaKey: true });
    await userEvent.click(tile("Cat"));
    expect(screen.getByRole("toolbar")).toHaveTextContent("2 of 5 chosen");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("toolbar")).toBeNull();
    await userEvent.click(tile("Cat"));
    expect(around.onOpen).toHaveBeenCalledWith("cat");
  });

  it("no key deletes anything while one is typing, or when none is chosen", async () => {
    const asked = server({});
    render(<Mine designs={five} />);
    await userEvent.keyboard("{Delete}");
    fireEvent.click(tile("Bee"), { metaKey: true });
    await more("Bee", "Rename");
    await userEvent.keyboard("{Delete}");
    expect(asked).toEqual([]);
  });

  it("on a Mac ⌘⌫ deletes them, as in Finder, and ⌫ alone does nothing", async () => {
    vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)");
    const asked = server({});
    render(<Mine designs={five} />);
    fireEvent.click(tile("Bee"), { metaKey: true });
    await userEvent.keyboard("{Backspace}{Delete}");
    expect(asked).toEqual([]);
    await userEvent.keyboard("{Meta>}{Backspace}{/Meta}");
    expect(asked).toContainEqual(["/api/designs/delete", { designs: ["bee"] }]);
    vi.restoreAllMocks();
  });

  it("no key does anything here while the settings or the help lie over it", async () => {
    const asked = server({});
    const { rerender } = render(<><Mine designs={five} /><div role="dialog" aria-modal="true" aria-label="Settings" /></>);
    fireEvent.click(tile("Bee"), { metaKey: true });
    await userEvent.keyboard("{Delete}{Meta>}a{/Meta}");
    expect(asked).toEqual([]);
    expect(screen.getByRole("toolbar")).toHaveTextContent("1 of 5 chosen");
    rerender(<><Mine designs={five} />{null}</>);
    await userEvent.keyboard("{Delete}");
    expect(asked).toContainEqual(["/api/designs/delete", { designs: ["bee"] }]);
  });
});

it("gives a design another name from its menu", async () => {
  const asked = server({ "/api/rename": { design: {} }, "/api/designs": all });
  render(<Mine designs={[one("Vase")]} />);
  await more("Vase", "Rename");
  await userEvent.keyboard("Tall vase{Enter}");
  await waitFor(() => expect(asked).toEqual([["/api/rename", { design: "vase", title: "Tall vase" }], ["/api/designs", null]]));
  await more("Vase", "Rename");
  await userEvent.keyboard("Other{Escape}");
  expect(asked).toHaveLength(2);
});

it("sorts and searches", async () => {
  server({});
  const few = Array.from({ length: 12 }, (_, at) => one(`Tray ${at}`));
  render(<Mine designs={[...few, one("Lamp", { size_mm: [300, 1, 1] })]} />);
  const names = () => within(screen.getByRole("list", { name: "Designs" })).getAllByRole("listitem").map((item) => item.querySelector("b")?.textContent);
  const order = async (from: string, to: string) => {
    await userEvent.click(screen.getByRole("button", { name: "Order" }));
    expect(screen.getByRole("button", { name: from })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: to }));
  };
  await order("Last changed", "Largest first");
  expect(names()[0]).toBe("Lamp");
  await order("Largest first", "Name");
  expect(names().slice(0, 3)).toEqual(["Lamp", "Tray 0", "Tray 1"]);
  expect(names().at(-1)).toBe("Tray 11"); // and not between 1 and 2
  await userEvent.type(screen.getByRole("searchbox"), "tray 1");
  expect(names()).toEqual(["Tray 1", "Tray 10", "Tray 11"]);
  await userEvent.type(screen.getByRole("searchbox"), "x");
  expect(screen.getByText("None of them is called “tray 1x”.")).toBeVisible();
});
