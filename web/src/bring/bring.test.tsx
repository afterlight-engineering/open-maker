import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRef, useState } from "react";
import type { AboutAI, Health, Plugin } from "../api/types";
import { Box } from "../components/Box";
import type { Listed } from "../shell/useShell";
import type { Card, Takes } from "./api";
import { Bring } from "./Bring";
import { Sent } from "./Cards";
import { commandsOf, matching, typedOut, type Does } from "./commands";
import { AroundTheBox, type Around } from "./context";
import { aboveOrBelow, toTheSide } from "./place";
import { useBrought } from "./useBrought";

const takes: Takes = { files: 3, bytes: { picture: 100, text: 100, pdf: 100, model: 100, other: 100 }, kinds: { txt: "text", png: "picture" }, folder: true };
const plugin = { name: "threads", title: "Threads", installed: true, on: true } as Plugin;
const card = (more: Partial<Card> = {}): Card => ({ id: "a1", name: "sizes.txt", kind: "text", says: "Text", trouble: "", picture: false, ...more });

/** Answers what the server would, and keeps what was asked. */
function server(answers: Record<string, unknown>) {
  const asked: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn((path: string, more?: { body: unknown; headers: Record<string, string> }) => {
    asked.push([path, more?.body instanceof Blob ? decodeURIComponent(more.headers["X-File-Name"]!) : more ? JSON.parse(more.body as string) : null]);
    const answer = answers[path];
    const data = typeof answer === "function" ? answer() : answer;
    return Promise.resolve(new Response(JSON.stringify(data ? { ok: true, data } : { ok: false, error: { message: `Nothing at ${path}` } }), { status: data ? 200 : 404 }));
  }));
  return asked;
}
beforeEach(() => server({}));
afterEach(() => vi.unstubAllGlobals());

const does = { undo: vi.fn(), check: vi.fn(), save: vi.fn(), rename: vi.fn(), begin: vi.fn(), designs: vi.fn(), model: vi.fn(), plugins: vi.fn(), settings: vi.fn(), help: vi.fn() };
const drawn: Does = { ...does, design: true, version: true, ours: true, busy: false };
beforeEach(() => vi.clearAllMocks());

describe("a list always has its place in the window", () => {
  const size = { width: 260, height: 200 };

  it("stands above or below, where there is room", () => {
    const at = (top: number) => ({ left: 700, right: 734, top, bottom: top + 34 });
    const window = { width: 1000, height: 700 };
    expect(aboveOrBelow(at(640), size, window, "below")).toMatchObject({ left: 700, top: 432 });
    expect(aboveOrBelow(at(100), size, window, "above")).toMatchObject({ top: 142 });
    expect(aboveOrBelow(at(300), { width: 400, height: 900 }, window, "above")).toEqual({ left: 592, top: 342, maxHeight: 350, from: "24px 0" }); // neither is enough: the larger one, and it scrolls
  });

  it("has its second one beside it, to the right or to the left, and over it when it is narrow", () => {
    const list = { left: 700, right: 960, top: 400, bottom: 600 };
    const line = { left: 706, right: 954, top: 560, bottom: 596 };
    expect(toTheSide(line, list, size, { width: 1440, height: 900 }).left).toBe(966);
    expect(toTheSide(line, list, { width: 330, height: 460 }, { width: 1000, height: 700 })).toMatchObject({ left: 364, top: 232 });
    expect(toTheSide({ ...line, left: 20 }, { ...list, left: 14, right: 274 }, size, { width: 375, height: 700 }).left).toBe(44);
  });
});

describe("what is typed after a slash", () => {
  const commands = commandsOf(drawn);
  const names = (typed: string) => matching(commands, typed).map(({ name }) => name);

  it("leaves the commands that fit, and none when it is no command", () => {
    expect(names("/")).toHaveLength(13);
    expect(names("/do")).toEqual(["download 3mf", "download stl", "download step"]);
    expect(names("/rename Pen cup")).toEqual(["rename"]);
    expect([names("/make it bigger"), names("/undo the last change"), names("1/2 of it"), names("")]).toEqual([[], [], [], []]);
  });

  it("is a command only when it is whole", () => {
    expect(typedOut(commands, "/Rename  Pen cup ")).toMatchObject({ command: { name: "rename" }, given: "Pen cup" });
    expect(typedOut(commands, "/download")).toBeNull();
  });

  it("says why something can't be done now", () => {
    const why = (does: Does) => Object.fromEntries(commandsOf(does).filter(({ not }) => not).map(({ name, not }) => [name, not]));
    expect(why(drawn)).toEqual({ redo: "There is nothing to redo." });
    expect(Object.keys(why({ ...drawn, design: false, version: false }))).toEqual(["check", "undo", "redo", "download 3mf", "download stl", "download step", "rename"]);
    expect(Object.keys(why({ ...drawn, ours: false }))).toEqual(["redo", "download step"]);
    expect(why({ ...drawn, busy: true }).undo).toBe("Wait until it’s drawn.");
  });
});

const ai: AboutAI = { id: "claude-code", name: "Claude Code", chosen: true, state: "ready", says: "" };
const health = { ais: [ai], message_chars: 100, takes } as unknown as Health;
const onSend = vi.fn().mockResolvedValue(true);
const onPlugins = vi.fn();
const own: Listed = { id: "tray-1", title: "Tray", versions: 2, shown: 2, busy: false, changed_at: "", root: "first", path: "", archived: false, size_mm: null, news: false };

/** The box with everything around it, as the window has it. */
function Whole({ design = null, around = {} }: { design?: string | null; around?: Partial<Around> }) {
  const brought = useBrought(takes, design);
  const files = useRef<HTMLInputElement>(null);
  const [arrived, setArrived] = useState(0);
  return (
    <AroundTheBox value={{ brought, commands: commandsOf(drawn), designs: [own], onFiles: () => files.current?.click(), onPlugins, onSwitched: vi.fn(), ...around }}>
      <Box health={health} does={{ look: () => Promise.resolve(), change: vi.fn(), test: vi.fn() }} working={false} placeholder="" spot={null} onSpot={vi.fn()} onSettings={vi.fn()} onSend={(message) => { const cards = brought.take(); brought.lend(cards); return onSend(message, cards.map(({ id }) => id)).then((sent: boolean) => { if (!sent) brought.giveBack(cards); return sent; }); }} onStop={vi.fn()} />
      <Bring brought={brought} files={files} onArrived={() => setArrived(arrived + 1)} />
      <output>{arrived}</output>
    </AroundTheBox>
  );
}
const field = () => screen.getByRole("textbox", { name: "Your message" });
const text = (name = "sizes.txt", content = "Width 10") => new File([content], name, { type: "text/plain" });
const dragged = (...given: File[]) => ({ dataTransfer: { types: ["Files"], files: given, items: [], dropEffect: "" } });

describe("the plus", () => {
  const open = () => userEvent.click(screen.getByRole("button", { name: "Add something" }));

  it("has five entries, and all of them can be reached with the keyboard", async () => {
    server({ "/api/plugins": { plugins: [plugin, { ...plugin, name: "other", title: "Other", installed: false }] } });
    render(<Whole />);
    screen.getByRole("button", { name: "Add something" }).focus();
    await userEvent.keyboard("{Enter}");
    const lines = within(screen.getByRole("menu", { name: "Add something" })).getAllByRole("menuitem");
    expect(lines.map((line) => line.textContent?.trim())).toEqual([expect.stringMatching(/^Add files or photos (⌘|Ctrl )U$/), "Add folder", "One of my designs", "Slash commands", "Plugins"]);
    expect(lines[0]).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}{ArrowRight}");
    const plugins = screen.getByRole("menu", { name: "Plugins" });
    expect(within(plugins).getByRole("menuitemcheckbox", { name: "Threads" })).toHaveFocus();
    expect(within(plugins).queryByText("Other")).toBeNull();
    await userEvent.keyboard("{Escape}");
    expect(lines[4]).toHaveFocus();
    await userEvent.keyboard("{ArrowUp}{Enter}{End}");
    expect(within(screen.getByRole("menu", { name: "Slash commands" })).getByText("/help").closest("button")).toHaveFocus();
    await userEvent.keyboard("{ArrowLeft}{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
    expect(screen.getByRole("button", { name: "Add something" })).toHaveFocus();
  });

  it("switches a plugin off and on, and leads to more", async () => {
    let on = true;
    const asked = server({ "/api/plugins": { plugins: [plugin] }, "/api/plugins/switch": () => ({ plugins: [{ ...plugin, on: (on = !on) }] }) });
    const onSwitched = vi.fn();
    render(<Whole around={{ onSwitched }} />);
    await open();
    await userEvent.click(screen.getByRole("menuitem", { name: "Plugins" }));
    const threads = await screen.findByRole("menuitemcheckbox", { name: "Threads" });
    expect(threads).toBeChecked();
    await userEvent.click(threads);
    await waitFor(() => expect(threads).not.toBeChecked());
    expect(asked.at(-1)).toEqual(["/api/plugins/switch", { name: "threads", yes: false }]);
    expect(onSwitched).toHaveBeenCalledOnce();
    await userEvent.click(screen.getByRole("menuitem", { name: "Get more" }));
    expect(onPlugins).toHaveBeenCalledOnce();
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("lists no plugin where only printing with us is there, which belongs to the program", async () => {
    server({ "/api/plugins": { plugins: [{ ...plugin, name: "have-it-printed", title: "Have it printed" }] } });
    render(<Whole />);
    await open();
    await userEvent.click(screen.getByRole("menuitem", { name: "Plugins" }));
    const plugins = screen.getByRole("menu", { name: "Plugins" });
    expect(await within(plugins).findByText("None yet")).toBeVisible();
    expect(within(plugins).queryByText("Have it printed")).toBeNull();
    expect(within(plugins).queryByRole("menuitemcheckbox")).toBeNull();
    expect(within(plugins).getByRole("menuitem", { name: "Get more" })).toBeVisible();
    expect(matching(commandsOf(drawn), "/").filter(({ name }) => /print/.test(name))).toEqual([]);
  });

  it("adds a design of one's own, and a folder", async () => {
    const folder = card({ id: "f1", name: "Plans", kind: "folder", says: "12 files" });
    const asked = server({ "/api/plugins": { plugins: [] }, "/api/settle": { number: 3 }, "/api/files/design": { file: card({ id: "d1", name: "Tray", kind: "design", says: "Version 2", picture: true }) }, "/api/files/folder": { file: folder }, "/api/files/remove": {} });
    render(<Whole />);
    await open();
    await userEvent.click(screen.getByRole("menuitem", { name: "One of my designs" }));
    await userEvent.click(within(screen.getByRole("menu", { name: "One of my designs" })).getByRole("menuitem", { name: "Tray" }));
    expect(await screen.findByText("Version 2")).toBeVisible();
    expect(asked.slice(-2)).toEqual([["/api/settle", { design: "tray-1" }], ["/api/files/design", { design: "tray-1", number: 3 }]]); // as it was left
    await open();
    await userEvent.click(screen.getByRole("menuitem", { name: "Add folder" }));
    expect(await screen.findByText("12 files")).toBeVisible();
    await userEvent.type(field(), "Go{Enter}");
    expect(onSend).toHaveBeenCalledWith("Go", ["d1", "f1"]);
    expect(screen.queryByText("Version 2")).toBeNull();
    expect(screen.getByText("Plans")).toBeVisible(); // the folder stays, until one takes it away
    await userEvent.click(screen.getByRole("button", { name: "Take away Plans" }));
    expect(asked.at(-1)).toEqual(["/api/files/remove", { id: "f1" }]);
    expect(screen.queryByText("Plans")).toBeNull();
  });
});

describe("files", () => {
  it("come by the shortcut, by paste, and dropped anywhere on the window", async () => {
    const asked = server({ "/api/files": () => ({ file: card({ id: `a${asked.length}`, name: String(asked.at(-1)![1]) }) }) });
    render(<Whole />);
    const chosen = vi.spyOn(HTMLInputElement.prototype, "click");
    fireEvent.keyDown(document.body, { key: "u", metaKey: true });
    expect(chosen).toHaveBeenCalledOnce();
    await userEvent.upload(screen.getByLabelText("Files or photos"), [text("chosen.txt"), text("Größe.txt")], { applyAccept: false });
    fireEvent.dragEnter(document.body, dragged(text("dropped.txt")));
    expect(screen.getByText("Drop it anywhere")).toBeVisible();
    fireEvent.drop(document.body, dragged(text("dropped.txt")));
    expect(screen.queryByText("Drop it anywhere")).toBeNull();
    await waitFor(() => expect(asked.map(([, name]) => name)).toEqual(["chosen.txt", "Größe.txt", "dropped.txt"]));
    expect(await screen.findByText("dropped.txt")).toBeVisible();
    fireEvent.paste(field(), { clipboardData: { types: ["Files"], files: [text("pasted.txt")], getData: () => "" } });
    expect(screen.getByRole("alert")).toHaveTextContent("Up to 3 files go along with one message.");
    expect(asked).toHaveLength(3);
  });

  it("leave a table from an office program to the field: it brings a picture of itself along", () => {
    const asked = server({});
    render(<Whole />);
    fireEvent.paste(field(), { clipboardData: { types: ["text/plain", "text/html", "Files"], files: [new File(["x"], "image.png")], getData: () => "a\tb" } });
    expect(asked).toEqual([]);
  });

  it("wait until they are read, go along, and come back when the message could not be sent", async () => {
    let ready = () => undefined as void;
    vi.stubGlobal("fetch", vi.fn(() => new Promise((resolve) => { ready = () => resolve(new Response(JSON.stringify({ ok: true, data: { file: card() } }))); })));
    render(<Whole />);
    await userEvent.upload(screen.getByLabelText("Files or photos"), text());
    await userEvent.type(field(), "Fits this{Enter}");
    expect(onSend).not.toHaveBeenCalled();
    expect(field()).toHaveValue("Fits this");
    onSend.mockResolvedValueOnce(false);
    await act(async () => ready()); // nobody has to press Enter once more
    expect(onSend).toHaveBeenCalledExactlyOnceWith("Fits this", ["a1"]);
    await waitFor(() => expect(screen.getByText("sizes.txt")).toBeVisible());
    expect(field()).toHaveValue("Fits this");
  });

  it("hold a message back when they can't be read, and when somebody types on", async () => {
    let ready = () => undefined as void;
    const comes = (one: object) => vi.stubGlobal("fetch", vi.fn(() => new Promise((resolve) => { ready = () => resolve(new Response(JSON.stringify({ ok: true, data: { file: one } }))); })));
    comes(card({ kind: "other", trouble: "Your AI can’t read this kind of file." }));
    render(<Whole />);
    await userEvent.upload(screen.getByLabelText("Files or photos"), text());
    await userEvent.type(field(), "Fits this{Enter}");
    await act(async () => ready());
    comes(card({ id: "a2", name: "other.txt" }));
    await userEvent.upload(screen.getByLabelText("Files or photos"), text("other.txt"));
    await userEvent.type(field(), "{Enter}, and");
    await act(async () => ready());
    expect(onSend).not.toHaveBeenCalled();
    expect(field()).toHaveValue("Fits this, and");
  });

  it("that can't be read stay on their card with a sentence", async () => {
    const asked = server({ "/api/files": { file: card({ id: "o1", name: "plan.docx", kind: "other", says: "", trouble: "Your AI can’t read this kind of file." }) } });
    render(<Whole />);
    await userEvent.upload(screen.getByLabelText("Files or photos"), [new File(["x"], "plan.docx"), text("long.txt", "x".repeat(101))], { applyAccept: false });
    expect(await screen.findByText("Your AI can’t read this kind of file.")).toBeVisible();
    expect(screen.getByText(/It is larger than/)).toBeVisible();
    expect(asked).toHaveLength(1); // the large one was not even sent
  });

  it("are taken away on the server as well, also when their card went while they were read", async () => {
    let ready = () => undefined as void;
    const asked: string[] = [];
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      asked.push(path);
      const answer = () => new Response(JSON.stringify({ ok: true, data: { file: card() } }));
      return path === "/api/files" ? new Promise((resolve) => { ready = () => resolve(answer()); }) : Promise.resolve(answer());
    }));
    const { result } = renderHook(() => useBrought(takes, null));
    act(() => result.current.add([text()]));
    act(() => result.current.remove(result.current.waiting[0]!.key));
    await act(async () => ready());
    expect(asked).toEqual(["/api/files", "/api/files/remove"]);
    expect(result.current.waiting).toEqual([]);
  });

  it("stand above the message that they went along with", () => {
    render(<Sent files={[card({ id: "p1", name: "desk.png", kind: "picture", says: "Picture", picture: true })]} design="tray-1" />);
    expect(document.querySelector<HTMLElement>(".tile")?.style.backgroundImage).toContain("/api/designs/tray-1/files/p1/picture");
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("a slash in the empty box", () => {
  it("shows the commands, typing filters, arrows and Enter choose", async () => {
    render(<Whole />);
    await userEvent.type(field(), "/");
    expect(within(screen.getByRole("listbox")).getAllByRole("option")).toHaveLength(13);
    await userEvent.type(field(), "do{ArrowDown}");
    expect(screen.getByRole("option", { name: /download stl/ })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Enter}");
    expect(does.save).toHaveBeenCalledExactlyOnceWith("stl");
    expect(field()).toHaveValue("");
    await userEvent.type(field(), "/ren{Enter}Pen cup{Enter}");
    expect(does.rename).toHaveBeenCalledExactlyOnceWith("Pen cup");
    expect(onSend).not.toHaveBeenCalled();
  });

  it("closes with Escape, and sends what is no command as normal words", async () => {
    render(<Whole />);
    await userEvent.type(field(), "/che{Escape}");
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(field()).toHaveValue("/che");
    await userEvent.type(field(), "er it up{Enter}");
    expect(onSend).toHaveBeenCalledExactlyOnceWith("/cheer it up", []);
    expect(does.check).not.toHaveBeenCalled();
  });

  it("says why, when one can't be used now", async () => {
    render(<Whole />);
    await userEvent.type(field(), "/redo{Enter}");
    expect(screen.getByRole("alert")).toHaveTextContent("There is nothing to redo.");
    expect(onSend).not.toHaveBeenCalled();
  });

  it("opens the choice of the AI right at the box", async () => {
    render(<Whole />);
    await userEvent.type(field(), "/model{Enter}");
    expect(screen.getByRole("group", { name: "The model" })).toBeVisible();
    expect(does.model).not.toHaveBeenCalled();
  });
});
