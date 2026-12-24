import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { FolderPlan } from "../api/types";
import { FolderChoice, FolderGone } from "./FolderChoice";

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

it("calls the bin what the system calls it", async () => {
  vi.resetModules();
  vi.stubGlobal("navigator", { userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" });
  expect(await import("./words")).toMatchObject({ BIN: "Recycle Bin", FILES: "Explorer", WITH: "Ctrl" });
});
