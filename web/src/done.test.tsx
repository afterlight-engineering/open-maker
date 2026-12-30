import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Health, Said, Version, WholeDesign } from "./api/types";
import { App } from "./App";
import { asleep } from "./lib/awake";
import { BEFORE } from "./lib/first";
import { setHosted } from "./lib/hosted";
import { highOf, MOST, roomInSmall } from "./lib/small";

vi.mock("./viewer/Stage", () => ({ Stage: () => null })); // jsdom has no WebGL

/** On a phone the sheet is away while the AI works, and when it is done. What one needs then stands below the design. Everywhere else nothing is different. */
const health = { ...BEFORE, version: "0.1.7", print_page: "https://example.com/print", left: { share: 1 } } as Health;
const design = (versions: number) => ({ id: "a-dog", title: "A dog", versions: Array.from({ length: versions }, (_, at) => ({ number: at + 1, why: "", made_at: "" })), made_at: "", shown: versions });
const version = (number: number): Version => ({ design: "a-dog", number, size_mm: [1, 1, 1], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } });
const talk: Said[] = [{ who: "you", text: "A dog" }, { who: "ai", text: "Here is your **dog**.\n\n- It sits.\n- It has a collar.", versions: [1] }];

const phone = (is: boolean) => {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: is && query.includes("699px"), addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  vi.stubGlobal("innerWidth", is ? 390 : 1440);
};

let stream: ReadableStreamDefaultController<Uint8Array> | null;
/** What comes back from the AI, piece by piece. */
const tell = (...events: [string, object][]) => act(async () => {
  for (const [kind, data] of events) stream!.enqueue(new TextEncoder().encode(`event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`));
});
const drew = (number: number): [string, object] => ["version", { design: design(number), version: version(number) }];
const over = async (versions: number, ...before: [string, object][]) => {
  await tell(...before, ["over", { design: design(versions), seconds: 1, next: [] }]);
  await act(async () => stream!.close());
};

interface Over {
  whole?: Partial<WholeDesign>;
  health?: Partial<Health>;
  /** How each message ends before anything has begun. */
  refuses?: Response;
}
async function opens({ whole = {}, health: more = {}, refuses }: Over = {}) {
  const asked: string[] = [];
  stream = null;
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    asked.push(path);
    const says = (data: unknown) => new Response(JSON.stringify({ ok: true, data }));
    if (path === "/api/health") return says({ ...health, ...more });
    if (path === "/api/say") return refuses ?? new Response(new ReadableStream<Uint8Array>({ start: (to) => void (stream = to) }));
    if (path === "/api/designs/a-dog") return says({ design: design(1), version: version(1), talk, busy: false, permission: null, ...whole });
    return says({ ais: health.ais, designs: [], roots: [], deleted_ones: 0, reading: false, files: [] });
  }));
  window.localStorage.setItem("open-maker.design", "a-dog");
  render(<App />);
  await screen.findByDisplayValue("A dog");
  await waitFor(() => expect(asked).toContain("/api/ai/look"));
  return asked;
}
const chat = () => screen.queryByRole("region", { name: "Chat" });
const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Your message" });
const button = (name: string | RegExp) => screen.queryByRole("button", { name });
const press = (name: string | RegExp) => userEvent.click(screen.getByRole("button", { name }));
/** On a phone, from what stays below the design. */
async function sends(words: string) {
  await press("What should change?");
  await userEvent.type(box(), `${words}{Enter}`);
  await waitFor(() => expect(stream).not.toBeNull());
  await tell(["begun", { design: design(1) }]);
}

beforeEach(() => {
  window.localStorage.clear();
  asleep();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); // jsdom has none
});
afterEach(() => {
  vi.useRealTimers();
  act(() => setHosted(false));
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("a design that is done, on a phone", () => {
  beforeEach(() => phone(true));

  it("has the answer below it, and everything one does next", async () => {
    await opens();
    expect(chat()).toBeNull();
    expect(button("Here is your dog. It sits. It has a collar.")).toBeInTheDocument();
    for (const name of ["What should change?", "Sizes and colour", "Download", "Order a print"]) expect(button(name)).toBeInTheDocument();
    for (const name of ["Adjust", "Chat"]) expect(button(name)).toBeNull();
    await press("Sizes and colour");
    expect(screen.getByRole("region", { name: "Adjust and Chat" }).dataset["open"]).toBe("adjust");
    expect(button("Adjust")).toHaveAttribute("aria-pressed", "true"); // while the sheet is open its names are there as always
    expect(button("Order a print")).toBeNull();
  });

  it("has no answer when nobody said anything, as with one of ours from the shelf", async () => {
    await opens({ whole: { talk: [] } });
    expect(document.querySelector(".says")).toBeNull();
    expect(button("What should change?")).toBeInTheDocument();
  });

  it("gets the cursor into the box in the same press", async () => {
    await opens();
    act(() => fireEvent.click(screen.getByRole("button", { name: "What should change?" })) as never);
    expect(box()).toHaveFocus();
  });

  it("opens the chat at the beginning of the answer, and as high as it may be", async () => {
    await opens();
    const scrolled = vi.fn();
    vi.stubGlobal("innerHeight", 664);
    Object.assign(Element.prototype, { scrollTo: scrolled });
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) { return { top: this.matches(".ai") ? 500 : 100 } as DOMRect; });
    await press(/Here is your dog/);
    expect(scrolled).toHaveBeenLastCalledWith({ top: 388 });
    expect(screen.getByRole("region", { name: "Adjust and Chat" }).style.getPropertyValue("--high")).toBe(`${highOf(MOST, 0)}px`);
    delete (Element.prototype as Partial<Element>).scrollTo;
  });

  it("has all the room as soon as the AI has made a new version, also when the chat was open", async () => {
    await opens();
    await sends("Longer ears");
    await press(/Thinking about it/);
    act(() => box().blur());
    await tell(drew(2));
    expect(chat()).not.toBeNull(); // it may still draw another one
    await over(2, ["text", { piece: "The ears are longer." }]);
    expect(chat()).toBeNull();
    expect(button("The ears are longer.")).toBeInTheDocument();
    expect(button("Download")).toBeInTheDocument();
  });

  it.each<[string, () => Promise<void>, number, [string, object][]]>([
    ["when it ended with trouble", async () => undefined, 2, [drew(2), ["trouble", { message: "It broke off." }]]],
    ["when nothing new was drawn", async () => undefined, 1, [["text", { piece: "It weighs 40 g." }]]],
    ["while the cursor is in the box", async () => box().focus(), 2, [drew(2)]],
    ["while words are in the box", async () => { await userEvent.type(box(), "And a hat"); box().blur(); }, 2, [drew(2)]],
  ])("leaves the chat open %s", async (_, does, versions, events) => {
    await opens();
    await sends("Longer ears");
    await press(/Thinking about it/);
    await act(async () => { box().blur(); await does(); });
    await over(versions, ...events);
    expect(chat()).not.toBeNull();
  });

  it("opens the chat for a question, also when there is a new version", async () => {
    await opens();
    await sends("Longer ears");
    expect(chat()).toBeNull();
    await over(2, drew(2), ["questions", { questions: [{ question: "How long are they?", suggestion: "40" }] }]);
    expect(screen.getByLabelText(/How long are they/)).toBeInTheDocument();
  });

  it("knows how high that part is, and the design stands above it", async () => {
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(240);
    await opens();
    expect(document.querySelector<HTMLElement>(".maker")!.style.getPropertyValue("--covered")).toBe("240px");
    const [low, high] = [roomInSmall("below", false, 0, 0, 140), roomInSmall("below", false, 0, 0, 240)];
    expect([high.bottom - low.bottom, high.sheet! - low.sheet!]).toEqual([100, 100]);
  });
});

describe("the waiting on a phone", () => {
  beforeEach(() => phone(true));

  it("has no sheet: only what the AI does, how long it takes, and Stop", async () => {
    const asked = await opens({ health: { hosted: false } });
    await sends("Longer ears");
    expect(chat()).toBeNull();
    expect(button("Thinking about it This usually takes a few minutes.")).toBeInTheDocument(); // on one's own computer nobody goes away
    expect(screen.getAllByText("Thinking about it")).toHaveLength(1);
    expect(button("Download")).toBeNull();
    await tell(["line", { says: "Drawing", status: "now" }]);
    expect(button(/^Drawing it/)).toBeInTheDocument();
    await act(() => new Promise((later) => setTimeout(later, 400)));
    await press("Stop");
    expect(asked).toContain("/api/stop");
  });

  it("isn't stopped by a second tap on Send, for Stop comes in its place", async () => {
    const asked = await opens();
    await press("What should change?");
    fireEvent.change(box(), { target: { value: "Longer ears" } });
    act(() => fireEvent.click(screen.getByRole("button", { name: "Send" })) as never);
    act(() => fireEvent.click(screen.getByRole("button", { name: "Stop" })) as never);
    expect(asked).not.toContain("/api/stop");
  });

  it("says on a server that one may go", async () => {
    await opens();
    await sends("Longer ears");
    expect(button(/You can put your phone away: it goes on, and your design is here when you come back\./)).toBeInTheDocument();
  });

  it.each([
    [{ code: "waking" }, /^Getting ready$/, null],
    [{ code: "full", place: 3 }, /^Waiting in line$/, /You’re number 3 in line/],
    [{ code: "failed" }, /^Not sent yet$/, /Open Maker couldn’t start/],
  ])("shows what it waits for on a server: %o", async (error, name, why) => {
    await opens();
    const answers = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((path: string) => (path === "/api/say" ? Promise.resolve(new Response(JSON.stringify({ ok: false, error }), { status: 503 })) : answers(path))));
    vi.useFakeTimers({ toFake: ["setTimeout"], shouldAdvanceTime: true }); // it asks again and again, and that has to end with this test
    await press("What should change?");
    await userEvent.type(box(), "Longer ears{Enter}");
    expect(await screen.findByRole("button", { name })).toBeInTheDocument();
    if (why) expect(screen.getByText(why)).toBeInTheDocument();
    expect(chat()).toBeNull();
  });

  it("shows below the design what went wrong", async () => {
    await opens();
    await sends("Longer ears");
    await over(1, ["trouble", { message: "The AI has too much to do at the moment." }]);
    expect(await screen.findByRole("button", { name: "The AI has too much to do at the moment." })).toBeInTheDocument();
    expect(chat()).toBeNull();
  });

  it("gives a message back that could not be sent, and opens the chat with it", async () => {
    await opens({ refuses: new Response(JSON.stringify({ ok: false, error: { code: "busy", message: "Your AI is still working on this design." } }), { status: 409 }) });
    await press("What should change?");
    await userEvent.type(box(), "Longer ears{Enter}");
    expect(await screen.findByText("Your AI is still working on this design.")).toBeInTheDocument();
    await waitFor(() => expect(box()).toHaveValue("Longer ears"));
  });

  it("says without opening anything that no credits are left, and offers no field then", async () => {
    await opens({ health: { left: { share: 0 } } });
    expect(screen.getByText("You’ve used all of your credits.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Get the free app" })).toHaveAttribute("href", "https://open-maker.app/home");
    expect(button("What should change?")).toBeNull();
    expect(button("Download")).toBeInTheDocument();
  });

  it("opens the chat for a permission, and goes on without it", async () => {
    await opens();
    await sends("Longer ears");
    await tell(["permission", { id: "one", wants: "rm", options: [{ id: "yes", says: "Allow it", kind: "allow_once" }] }]);
    await press("Allow it");
    expect(chat()).toBeNull();
    expect(button(/Thinking about it/)).toBeInTheDocument();
  });
});

it("changes nothing on a computer: the chat stays open, and all stands where it stood", async () => {
  phone(false);
  await opens();
  fireEvent.change(box(), { target: { value: "Longer ears" } });
  fireEvent.submit(box().closest("form")!);
  await waitFor(() => expect(stream).not.toBeNull());
  await tell(["begun", { design: design(1) }]);
  expect(document.querySelector(".chat .doing")).toHaveTextContent("Thinking");
  expect(screen.queryByText(/This usually takes/)).toBeNull();
  act(() => box().blur());
  await over(2, drew(2), ["text", { piece: "The ears are longer." }]);
  expect(chat()).toHaveTextContent("The ears are longer.");
  expect(document.querySelector(".stays")).toBeNull();
  for (const name of ["Download", "Order a print"]) expect(document.querySelector(".strip")).toContainElement(button(name));
});
