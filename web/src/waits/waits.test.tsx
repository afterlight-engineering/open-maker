import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Said } from "../api/types";
import { AroundTheBox, useBrought, type Card } from "../bring";
import { Chat } from "../components/Chat";
import { useMaker } from "../state";
import { useWaits } from "./useWaits";

const AI = { id: "claude-code", name: "Claude Code", chosen: true, state: "ready", says: "" };
const TITLES: Record<string, string> = { cup: "Cup", tray: "Tray" };
const file: Card = { id: "a1b2c3d4e5f6", name: "sketch.png", kind: "picture", says: "Picture", trouble: "", picture: true };

/** Two designs, and an AI that is done when the test says so. */
function server() {
  const said: { message: string; design: string; files?: string[] }[] = [];
  const state = { session: "", talk: {} as Record<string, Said[]>, busy: new Map<string, string>(), refuses: "", here: [file], removed: [] as string[], update: "", reads: Promise.resolve() };
  const lines = new Map<string, (events: string, last: boolean) => void>();
  const design = (id: string) => ({ id, title: TITLES[id], made_at: "", shown: 0, versions: [] });
  vi.stubGlobal("fetch", vi.fn(async (path: string, more?: { body: string }) => {
    const answer = (data: object) => new Response(JSON.stringify({ ok: true, data }));
    if (path === "/api/health") return answer({ ais: [{ ...AI, included: !!state.session }], account: { session: state.session }, message_chars: 60, takes: { files: 10, bytes: { text: 100 }, kinds: { txt: "text" }, folder: true }, update: { state: state.update }, examples_state: "here" });
    if (path === "/api/say") {
      const given = JSON.parse(more!.body) as (typeof said)[number];
      if (state.refuses || state.busy.has(given.design)) return new Response(JSON.stringify({ ok: false, error: { message: state.refuses || "Your AI is still working on this design." } }), { status: 409 });
      said.push(given);
      state.busy.set(given.design, given.message);
      const body = new ReadableStream<Uint8Array>({ start: (to) => { lines.set(given.design, (events, last) => { to.enqueue(new TextEncoder().encode(events)); if (last) to.close(); }); } });
      lines.get(given.design)!(`event: begun\ndata: ${JSON.stringify({ design: design(given.design) })}\n\n`, false);
      return new Response(body);
    }
    if (path === "/api/files" && more) {
      await state.reads;
      return answer({ file: { ...file, id: "f1f1f1f1f1f1", name: "plan.txt", kind: "text", picture: false } });
    }
    if (path === "/api/files") return answer({ files: state.here });
    if (path === "/api/files/remove") {
      state.removed.push((JSON.parse(more!.body) as { id: string }).id);
      return answer({});
    }
    if (path.endsWith("/files")) return answer({ files: [] });
    const id = /^\/api\/designs\/(\w+)$/.exec(path)?.[1];
    if (id) return answer({ design: design(id), version: null, talk: [...(state.talk[id] ?? []), ...(state.busy.has(id) ? turn(id) : [])], busy: state.busy.has(id), permission: null });
    return answer({ ais: [{ ...AI, included: !!state.session }] });
  }));
  /** As the server keeps it at the end of a turn. */
  const turn = (id: string, answer?: Partial<Said>): Said[] => [{ who: "you", text: state.busy.get(id) ?? "" }, { who: "ai", text: "Done.", ...(answer ? { ...answer, at: new Date().toISOString() } : {}) }];
  const over = (id = "cup", more: Partial<Said> = {}) => {
    state.talk[id] = [...(state.talk[id] ?? []), ...turn(id, more)];
    state.busy.delete(id);
  };
  /** The AI says this, and is done. */
  const done = async (more: Partial<Said> = {}, id = "cup") => {
    const events = [["text", { piece: "Done." }], ...(more.questions ? [["questions", { questions: more.questions }]] : []), ...(more.trouble ? [["trouble", { message: more.trouble }]] : []), ["over", { design: design(id), seconds: 1, next: [] }]];
    over(id, more);
    await act(async () => {
      lines.get(id)!(events.map(([kind, data]) => `event: ${kind as string}\ndata: ${JSON.stringify(data)}\n\n`).join(""), true);
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
  };
  return { said, state, done, over };
}

function Page() {
  const maker = useMaker();
  const { now } = maker;
  const brought = useBrought(now.health?.takes, now.design?.id ?? null);
  const send = async (text: string) => {
    const cards = brought.take();
    return maker.send(text, null, cards);
  };
  const waits = useWaits({ now, ready: now.health !== null, brought, designs: Object.entries(TITLES).map(([id, title]) => ({ id, title })), onOpen: (id) => void maker.open(id), onSend: (text, cards) => maker.send(text, null, cards), onBehind: maker.catchUp });
  return (
    <AroundTheBox value={{ brought, commands: [], designs: [], onFiles: () => undefined, onPlugins: () => undefined, onSwitched: () => undefined }}>
      <button type="button" onClick={maker.clear}>Close the message</button>
      <button type="button" onClick={() => brought.giveBack([{ ...file, key: file.id }])}>Add the sketch</button>
      <button type="button" onClick={() => brought.add([new File(["x"], "plan.txt")])}>Add a plan</button>
      {Object.keys(TITLES).map((id) => <button key={id} type="button" onClick={() => void maker.open(id)}>{`Open ${id}`}</button>)}
      {now.design ? <Chat health={now.health} does={maker.ai} design={now.design} talk={now.talk} ideas={[]} working={now.working} shown={null} permission={now.permission} spot={null} onSpot={() => undefined} onSettings={() => undefined} onSend={send} waits={waits} onStop={maker.stop} onAnswer={maker.answer} onShow={() => undefined} onFold={() => undefined} /> : null}
    </AroundTheBox>
  );
}

const box = () => screen.getByRole("textbox", { name: "Your message" });
const write = async (text: string) => userEvent.type(box(), `${text}{Enter}`);
const row = () => screen.queryByRole("group", { name: "What waits" });
const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));
const opens = async (id = "cup") => {
  await press(`Open ${id}`);
  await waitFor(() => expect(box()).toBeVisible());
};

let its: ReturnType<typeof server>;
beforeEach(() => {
  window.localStorage.clear();
  window.dispatchEvent(new StorageEvent("storage", { key: null }));
  its = server();
});
afterEach(() => vi.unstubAllGlobals());

/** The cup is open, and its AI is at work on the first message. */
async function atWork() {
  const page = render(<Page />);
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  await opens();
  await write("a cup");
  await waitFor(() => expect(its.said).toHaveLength(1));
  return page;
}

describe("what one writes while the AI is at work", () => {
  it("waits under the talk, and goes off as one message, once and in its order", async () => {
    await atWork();
    await write("make it taller");
    await write("make it red");
    expect(row()).toHaveTextContent(/make it taller.*make it red.*Waits until your AI is done/);
    expect(box()).toHaveValue("");
    expect(its.said).toHaveLength(1);
    await its.done();
    expect(its.said.map(({ message }) => message)).toEqual(["a cup", "make it taller\n\nmake it red"]);
    expect(row()).toBeNull();
    await its.done();
    expect(its.said).toHaveLength(2);
  });

  it("goes in two parts when it is too long for one message", async () => {
    await atWork();
    const [first, second, third] = ["1".repeat(30), "2".repeat(28), "3".repeat(20)];
    for (const one of [first, second, third]) await write(one!);
    await its.done(); // 60 letters fit
    expect(its.said.at(-1)!.message).toBe(`${first}\n\n${second}`);
    expect(row()).toHaveTextContent(third!);
    await its.done();
    expect(its.said.at(-1)!.message).toBe(third);
    expect(row()).toBeNull();
  });

  it.each([
    ["has asked something", { questions: [{ question: "How wide?" }] }, "Waits for your answer"],
    ["was stopped", { trouble: "You stopped it." }, "Not sent yet"],
    ["went wrong", { trouble: "Claude Code stopped." }, "Not sent yet"],
  ])("stays there when the AI %s, until somebody presses", async (_, more, says) => {
    await atWork();
    await write("make it red");
    await its.done(more);
    expect(row()).toHaveTextContent(says);
    expect(its.said).toHaveLength(1);
    await press("Send now");
    expect(its.said.at(-1)!.message).toBe("make it red");
    expect(row()).toBeNull();
  });

  it("goes after the answer to a question", async () => {
    await atWork();
    await write("make it red");
    await its.done({ questions: [{ question: "How wide?", suggestion: "80" }] });
    await press("Send the answers");
    expect(its.said.at(-1)!.message).toBe("How wide? 80");
    await its.done();
    expect(its.said.at(-1)!.message).toBe("make it red");
  });

  it("stays when it can't be sent, and doesn't try again and again", async () => {
    await atWork();
    await write("make it red");
    its.state.refuses = "Your designs are being moved right now.";
    await its.done();
    expect(row()).toHaveTextContent(/make it red.*Not sent yet/);
    its.state.refuses = "";
    await press("Close the message");
    await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
    expect(its.said).toHaveLength(1);
    await press("Send now");
    expect(its.said).toHaveLength(2);
  });

  it("can be taken away, and be changed with what stands in the box and with its files", async () => {
    await atWork();
    await press("Add the sketch");
    await write("like this");
    await write("and red");
    expect(within(row()!).getByText("sketch.png")).toBeVisible();
    await userEvent.type(box(), "with a handle");
    await userEvent.click(within(row()!).getByRole("button", { name: /like this/ }));
    expect(box()).toHaveValue("like this\n\nwith a handle");
    expect(box()).toHaveFocus();
    expect(within(screen.getByRole("group", { name: "What goes along" })).getByText("sketch.png")).toBeVisible();
    await userEvent.keyboard("{Enter}");
    await userEvent.click(within(row()!).getAllByRole("button", { name: "Take it away" })[0]!); // "and red" is the first one now
    await its.done();
    expect(its.said.at(-1)).toMatchObject({ message: "like this\n\nwith a handle", files: [file.id] });
    expect(its.state.removed).toEqual([]);
  });

  it("throws its files away with it", async () => {
    await atWork();
    await press("Add the sketch");
    await write("like this");
    await userEvent.click(within(row()!).getByRole("button", { name: "Take it away" }));
    expect(its.state.removed).toEqual([file.id]);
    expect(row()).toBeNull();
  });

  it("belongs to its design, and the other one says so", async () => {
    await atWork();
    await write("make it red");
    await opens("tray");
    expect(row()).toBeNull();
    expect(screen.getByText(/A message waits for “Cup”/)).toBeVisible();
    await its.done(); // the cup is ready, and nobody looks at it
    expect(its.said).toHaveLength(1);
    await press("open it");
    await waitFor(() => expect(its.said).toHaveLength(2));
    expect(its.said.at(-1)).toMatchObject({ message: "make it red", design: "cup" });
    expect(screen.queryByText(/A message waits/)).toBeNull();
  });

  it("keeps a queued follow-up for review when a different account opens the design", async () => {
    its.state.session = "first";
    const page = await atWork();
    await write("make it taller");
    page.unmount();
    its.state.session = "second";
    its.over();
    render(<Page />);
    await waitFor(() => expect(row()).toHaveTextContent(/make it taller.*Not sent yet/));
    expect(its.said).toHaveLength(1);
    await press("Send now");
    await waitFor(() => expect(its.said.at(-1)).toMatchObject({ message: "make it taller", session: "second" }));
  });

  it("is still there when the page was loaded again, and goes then", async () => {
    const page = await atWork();
    await press("Add the sketch");
    await write("make it like this");
    page.unmount();
    render(<Page />);
    await waitFor(() => expect(row()).toHaveTextContent("make it like this"));
    its.over();
    await waitFor(() => expect(its.said).toHaveLength(2), { timeout: 3000 });
    expect(its.said.at(-1)).toMatchObject({ message: "make it like this", files: [file.id] });
  });

  it("says that a file is gone after Open Maker started again, and waits for somebody", async () => {
    const page = await atWork();
    await press("Add the sketch");
    await write("make it like this");
    page.unmount();
    its.state.here = [];
    its.over();
    render(<Page />);
    await waitFor(() => expect(row()).toHaveTextContent(/Gone since Open Maker started again.*Not sent yet/));
    expect(its.said).toHaveLength(1);
    await press("Send now");
    expect(its.said.at(-1)!.message).toBe("make it like this");
    expect(its.said.at(-1)!.files).toBeUndefined();
  });

  it("doesn't go off by itself when somebody opens the page the next morning", async () => {
    const page = await atWork();
    await write("make it red");
    page.unmount();
    const kept = JSON.parse(window.localStorage.getItem("open-maker.waits")!) as Record<string, { at: number }[]>;
    kept.cup![0]!.at -= 9 * 60 * 60_000;
    window.localStorage.setItem("open-maker.waits", JSON.stringify(kept));
    window.dispatchEvent(new StorageEvent("storage", { key: "open-maker.waits" }));
    its.over();
    render(<Page />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Send now" })).toBeVisible());
    expect(its.said).toHaveLength(1);
  });

  it("goes only once when the other window was quicker", async () => {
    await atWork();
    await write("make it red");
    const other = window.localStorage.getItem("open-maker.waits")!;
    window.localStorage.setItem("open-maker.waits", "{}"); // the other window has just taken it, and this one hasn't heard of it yet
    await its.done();
    expect(other).toContain("make it red");
    expect(its.said).toHaveLength(1);
    expect(row()).toBeNull();
  });

  it("waits in both windows on the same design, and goes once", async () => {
    const other = render(<Page />); // it has the cup open, and hears nothing of what the first one sends
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    await userEvent.click(within(other.container).getByRole("button", { name: "Open cup" }));
    const first = render(<Page />);
    const inside = within(first.container);
    await userEvent.click(inside.getByRole("button", { name: "Open cup" }));
    await waitFor(() => expect(inside.getByRole("textbox", { name: "Your message" })).toBeVisible());
    await userEvent.type(inside.getByRole("textbox", { name: "Your message" }), "a cup{Enter}");
    await waitFor(() => expect(its.said).toHaveLength(1));
    await userEvent.type(inside.getByRole("textbox", { name: "Your message" }), "make it red{Enter}");
    await waitFor(() => expect(within(other.container).getByRole("button", { name: "Stop" })).toBeVisible()); // it has caught up
    for (const { container } of [other, first]) expect(within(container).getByRole("group", { name: "What waits" })).toHaveTextContent(/make it red.*Waits until your AI is done/);
    await its.done();
    await waitFor(() => expect(its.said).toHaveLength(2));
    await act(() => new Promise((resolve) => setTimeout(resolve, 1200)));
    expect(its.said.map(({ message }) => message)).toEqual(["a cup", "make it red"]);
    expect(screen.queryByText(/still working on this design/)).toBeNull();
    expect(screen.queryByRole("group", { name: "What waits" })).toBeNull();
  });

  it("after a stop stays for somebody to press, whatever is sent meanwhile", async () => {
    await atWork();
    await write("make it ten metres tall");
    await its.done({ trouble: "You stopped it." });
    await write("make it blue");
    await waitFor(() => expect(its.said).toHaveLength(2));
    await write("and shiny");
    expect(row()).toHaveTextContent(/ten metres tall.*Not sent yet.*and shiny.*Waits until your AI is done/);
    await its.done();
    await waitFor(() => expect(its.said).toHaveLength(3));
    await its.done();
    expect(its.said.map(({ message }) => message)).toEqual(["a cup", "make it blue", "and shiny"]);
    expect(row()).toHaveTextContent(/ten metres tall.*Not sent yet/);
    await press("Send now");
    await waitFor(() => expect(its.said).toHaveLength(4));
  });

  it("doesn't go without the one before it, when Open Maker ended in the middle of that", async () => {
    const page = await atWork();
    await write("make it red");
    page.unmount();
    its.state.busy.clear(); // a power cut: nothing of the first message was kept
    render(<Page />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Send now" })).toBeVisible());
    expect(its.said).toHaveLength(1);
  });

  it("leaves an old one behind when a new one goes", async () => {
    await atWork();
    await write("from yesterday");
    const kept = JSON.parse(window.localStorage.getItem("open-maker.waits")!) as Record<string, { at: number }[]>;
    kept.cup![0]!.at -= 24 * 60 * 60_000;
    window.localStorage.setItem("open-maker.waits", JSON.stringify(kept));
    await write("from today");
    await its.done();
    await waitFor(() => expect(its.said).toHaveLength(2));
    expect(its.said.at(-1)!.message).toBe("from today");
    expect(row()).toHaveTextContent(/from yesterday/);
  });

  it("loses nothing when the browser keeps no more", async () => {
    await atWork();
    await write("one");
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("full"); });
    await write("two");
    await write("three");
    expect(row()).toHaveTextContent(/one.*two.*three/);
    await its.done();
    await waitFor(() => expect(its.said.at(-1)!.message).toBe("one\n\ntwo\n\nthree"));
    full.mockRestore();
  });

  it("with a file that is still being read doesn't go to a design that was opened meanwhile", async () => {
    let ready = () => undefined as unknown;
    its.state.reads = new Promise<void>((resolve) => { ready = resolve; });
    await atWork();
    await press("Add a plan");
    await write("like in the plan");
    await opens("tray");
    await act(async () => {
      ready();
      await new Promise((resolve) => setTimeout(resolve, 30));
    });
    expect(its.said).toHaveLength(1);
    expect(box()).toHaveValue("like in the plan"); // it is still there, and nobody has sent it
  });

  it("has Send beside Stop as soon as something is typed, and a second tap stops nothing", async () => {
    await atWork();
    const stops = () => vi.mocked(fetch).mock.calls.filter(([path]) => path === "/api/stop").length;
    expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
    await userEvent.type(box(), "make it red");
    expect(screen.getByRole("button", { name: "Stop" })).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Stop" })); // the finger was quicker than the page
    expect(stops()).toBe(0);
    await act(() => new Promise((resolve) => setTimeout(resolve, 360)));
    await userEvent.type(box(), "and taller");
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(stops()).toBe(1);
    expect(box()).toHaveValue("and taller");
  });
});
