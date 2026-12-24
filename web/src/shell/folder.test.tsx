import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AllDesigns, FolderPlan } from "../api/types";
import { DesignsPage } from "./DesignsPage";
import { FolderChoice, FolderGone } from "./FolderChoice";
import { useActions } from "./useActions";
import type { Listed } from "./useShell";

const plan: FolderPlan = { folder: "/Users/maya/Desk/Open Maker", shown: "~/Desk/Open Maker", from: "~/Open Maker", here: 4, there: 0 };
const kept = { folder: "~/Desk/Open Maker", there: true, count: 4, moving: null, note: null };

function server(answers: Record<string, object | Promise<object>>) {
  const asked: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, more?: { body: string }) => {
    if (path.endsWith(".stands")) return new Response(null, { status: 404 }); // the small pictures
    asked.push([path, more ? JSON.parse(more.body) : null]);
    const data = (await answers[path]) as { error?: string };
    return new Response(JSON.stringify(data.error ? { ok: false, error: { message: data.error } } : { ok: true, data }));
  }));
  return asked;
}
const choose = () => userEvent.click(screen.getByRole("button", { name: "Change folder" }));
afterEach(() => vi.unstubAllGlobals());

it("asks once whether the designs should come along, and moves nothing before", async () => {
  const asked = server({ "/api/folder/ask": { plan }, "/api/folder/use": { moved: 4, left: 0, folder: plan.shown, from: plan.from, designs: kept } });
  const onChanged = vi.fn();
  render(<FolderChoice onChanged={onChanged} />);
  await choose();
  expect(await screen.findByText("Move your 4 designs there too?")).toBeVisible();
  expect(asked.map(([path]) => path)).toEqual(["/api/folder/ask"]);
  await userEvent.click(screen.getByRole("button", { name: "Move them" }));
  expect(await screen.findByText("Your 4 designs are in ~/Desk/Open Maker now. The old ones are in the Trash.")).toBeVisible();
  expect(asked.at(-1)).toEqual(["/api/folder/use", { folder: plan.folder, move: true }]);
  expect(onChanged).toHaveBeenCalledWith(false);
});

it("leaves them where they are when one wants that, and says how to see them again", async () => {
  const asked = server({ "/api/folder/ask": { plan }, "/api/folder/use": { moved: 0, left: 4, folder: plan.shown, from: plan.from, designs: kept } });
  const onChanged = vi.fn();
  render(<FolderChoice onChanged={onChanged} />);
  await choose();
  await userEvent.click(await screen.findByRole("button", { name: "Leave them where they are" }));
  expect(await screen.findByText(/The 4 in ~\/Open Maker will show again/)).toBeVisible();
  expect(asked.at(-1)).toEqual(["/api/folder/use", { folder: plan.folder, move: false }]);
  expect(onChanged).toHaveBeenCalledWith(true);
});

it("changes nothing when the window is closed or the question is cancelled, and says why something can't be", async () => {
  const answers: Record<string, object> = { "/api/folder/ask": { plan: null } };
  const asked = server(answers);
  render(<FolderChoice onChanged={vi.fn()} />);
  await choose();
  await waitFor(() => expect(screen.getByRole("button", { name: "Change folder" })).toBeEnabled());
  answers["/api/folder/ask"] = { plan: { ...plan, here: 0, there: 2 } };
  await choose();
  expect(await screen.findByText(/There are 2 designs already/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /Leave/ })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  answers["/api/folder/ask"] = { error: "Open Maker may not write into /Volumes/Archive." };
  await choose();
  expect(await screen.findByRole("alert")).toHaveTextContent("may not write");
  expect(asked.every(([path]) => path === "/api/folder/ask")).toBe(true);
});

it("says when one of the old ones had to stay", async () => {
  server({ "/api/folder/ask": { plan }, "/api/folder/use": { moved: 4, left: 1, folder: plan.shown, from: plan.from, designs: kept } });
  render(<FolderChoice onChanged={vi.fn()} />);
  await choose();
  await userEvent.click(await screen.findByRole("button", { name: "Move them" }));
  expect(await screen.findByText(/One of the old ones is still in ~\/Open Maker/)).toBeVisible();
});

it("shows how far it is", async () => {
  let done: (value: object) => void = () => undefined;
  server({ "/api/folder/ask": { plan }, "/api/folder/use": new Promise<object>((then) => (done = then)), "/api/health": { designs: { ...kept, moving: { done: 1, of: 4 } } } });
  render(<FolderChoice onChanged={vi.fn()} />);
  await choose();
  await userEvent.click(await screen.findByRole("button", { name: "Move them" }));
  expect(await screen.findByText("Copying and comparing: 1 of 4", undefined, { timeout: 2000 })).toBeVisible();
  done({ moved: 4, left: 4, folder: plan.shown, from: plan.from, designs: kept });
  expect(await screen.findByText(/could not go to the Trash and are still in ~\/Open Maker/)).toBeVisible();
});

it("says so when the folder is gone, and offers to look again or to choose", async () => {
  const onLook = vi.fn();
  render(<FolderGone kept={{ ...kept, folder: "/Volumes/Stick/Open Maker", there: false }} onLook={onLook} onChanged={vi.fn()} />);
  expect(screen.getByText("/Volumes/Stick/Open Maker")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Look again" }));
  expect(onLook).toHaveBeenCalledOnce();
  expect(screen.getByRole("button", { name: "Change folder" })).toBeVisible();
});

describe("folders in My designs", () => {
  const one = (id: string, group: string | null): Listed => ({ id, title: id, versions: 1, shown: 1, busy: false, changed_at: "", group, archived: false, size_mm: null, news: false });
  const nothing = { designs: [], groups: [], deleted_ones: 0 };
  const [onFolder, onClose] = [vi.fn(), vi.fn()];
  const part = (name: string) => within(screen.getByRole("region", { name }));
  /** The page as it is in the window, with what one can do on it. */
  function Mine({ onAll = vi.fn() }: { onAll?: (all: AllDesigns) => void }) {
    const { does, line } = useActions({ open: null, onAll, onOpen: vi.fn(), onGone: vi.fn(), onRename: vi.fn(), onSave: vi.fn() });
    return <><DesignsPage designs={[one("Tray", null), one("Vase", "Gifts")]} groups={["Desk", "Gifts"]} deleted={0} wrong="" folder="~/Open Maker" open={null} does={does} onAll={onAll} onNew={vi.fn()} onFolder={onFolder} onClose={onClose} />{line}</>;
  }

  it("lie in one folder, which is shown and changed here", async () => {
    const asked = server({ "/api/folder": {}, "/api/folder/ask": { plan }, "/api/folder/use": { moved: 0, left: 4, folder: plan.shown, from: plan.from, designs: kept } });
    render(<Mine />);
    expect(screen.getByTitle("~/Open Maker")).toHaveTextContent(/^Open Maker$/);
    await userEvent.click(screen.getByRole("button", { name: /^Show in / }));
    await choose(); // at once, and not in the settings
    expect(await screen.findByText("Move your 4 designs there too?")).toBeVisible();
    await userEvent.keyboard("{Escape}"); // only the question goes
    expect(screen.queryByText("Move your 4 designs there too?")).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
    await choose();
    await userEvent.click(await screen.findByRole("button", { name: "Leave them where they are" }));
    await waitFor(() => expect(onFolder).toHaveBeenCalledWith(true));
    expect(asked.map(([path]) => path)).toEqual(["/api/folder", "/api/folder/ask", "/api/folder/ask", "/api/folder/use"]);
  });

  it("are parts of the page, and an empty one can be removed", async () => {
    const asked = server({ "/api/groups/remove": nothing });
    render(<Mine />);
    expect(part("In no folder").getByText("Tray")).toBeVisible();
    expect(part("Gifts").getByText("Vase")).toBeVisible();
    await userEvent.click(part("Gifts").getByRole("button", { name: "Change Gifts" }));
    expect(part("Gifts").queryByRole("button", { name: /Remove/ })).toBeNull();
    await userEvent.click(part("Desk").getByRole("button", { name: "Change Desk" }));
    await userEvent.click(part("Desk").getByRole("button", { name: "Remove this empty folder" }));
    expect(asked.at(-1)).toEqual(["/api/groups/remove", { group: "Desk" }]);
  });

  it("take a design from its menu, also one that is made for it", async () => {
    const all = { ...nothing, groups: ["Desk", "Gifts", "For Maya"] };
    const asked = server({ "/api/groups/put": { ...all, design: "Tray" }, "/api/groups/new": { ...all, group: "For Maya" } });
    const onAll = vi.fn();
    render(<Mine onAll={onAll} />);
    const move = async (title: string) => {
      await userEvent.click(screen.getByRole("button", { name: `More for ${title}` }));
      await userEvent.click(screen.getByRole("button", { name: "Move to a folder" }));
    };
    await move("Tray");
    await userEvent.click(screen.getByRole("button", { name: "Into “Desk”" }));
    expect(asked).toEqual([["/api/groups/put", { design: "Tray", group: "Desk" }]]);
    await waitFor(() => expect(onAll).toHaveBeenCalledOnce());
    await move("Vase");
    await userEvent.click(screen.getByRole("button", { name: "Into a new folder" }));
    await userEvent.keyboard("For Maya{Enter}");
    await waitFor(() => expect(asked.slice(1)).toEqual([["/api/groups/new", { name: "For Maya" }], ["/api/groups/put", { design: "Vase", group: "For Maya" }]]));
  });

  it("take a design that is dropped on them, and nothing else", () => {
    const asked = server({ "/api/groups/put": { ...nothing, design: "Tray" } });
    render(<Mine />);
    const dropped = (types: string[], data: string) => ({ dataTransfer: { types, getData: () => data } });
    const gifts = screen.getByRole("region", { name: "Gifts" });
    fireEvent.drop(gifts, dropped(["Files"], "x"));
    fireEvent.drop(gifts, dropped(["application/x-open-maker-design"], "Vase")); // it is there already
    expect(asked).toEqual([]);
    fireEvent.drop(gifts, dropped(["application/x-open-maker-design"], "Tray"));
    expect(asked).toEqual([["/api/groups/put", { design: "Tray", group: "Gifts" }]]);
  });

  it("say why something could not be done", async () => {
    server({ "/api/groups/rename": { error: "There is already something called “Gifts”." } });
    render(<Mine />);
    await userEvent.click(screen.getByRole("button", { name: "Change Desk" }));
    await userEvent.click(screen.getByRole("button", { name: "Give it another name" }));
    await userEvent.keyboard("Gifts{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("already something called");
    expect(screen.getByRole("textbox", { name: "Another name for Desk" })).toHaveValue("Gifts");
  });
});
