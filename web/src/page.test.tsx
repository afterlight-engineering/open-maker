import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readEvents, type Heard } from "./api/client";
import type { AboutAI, Design, Health, Model, Update, Version } from "./api/types";
import { Box } from "./components/Box";
import { PickAI } from "./components/PickAI";
import { Chat } from "./components/Chat";
import { Printed } from "./components/Printed";
import { SaveStep } from "./components/SaveStep";
import { Start } from "./components/Start";
import { YourAI } from "./components/YourAI";
import { colourOf, paint } from "./lib/colours";
import { ago, fileName, ideasIn, measures, onStep, unitOf } from "./lib/words";
import { NO_TRAIL, walk } from "./lib/trail";
import { heard, type Now } from "./state";

const design: Design = { id: "tray-1", title: "Tray", made_at: "", shown: 1, versions: [{ number: 1, why: "First", made_at: "" }] };
const version = { design: "tray-1", number: 1, size_mm: [40, 20, 10], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } } satisfies Version;
const before: Now = { health: null, design: null, version: null, talk: [{ who: "you", text: "A tray" }, { who: "ai", text: "" }], working: true, drawing: false, settling: false, checks: null, permission: null, trouble: null };
const update: Update = { possible: true, on: true, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" };
const hear = (...events: Heard[]) => events.reduce(heard, before);

describe("what comes back while the AI works", () => {
  it("is read right, wherever the pieces are cut", async () => {
    const bytes = new TextEncoder().encode('event: text\ndata: {"piece":"Größe – 40 mm"}\n\nevent: over\ndata: {"design":{}}\n\n');
    for (const cut of [1, 7, 33, 41]) {
      const pieces = Array.from({ length: Math.ceil(bytes.length / cut) }, (_, at) => bytes.slice(at * cut, (at + 1) * cut));
      const body = new ReadableStream<Uint8Array>({ start: (to) => { pieces.forEach((piece) => to.enqueue(piece)); to.close(); } });
      const said: [string, unknown][] = [];
      await readEvents(body, (kind, data) => said.push([kind, data]));
      expect(said).toEqual([["text", { piece: "Größe – 40 mm" }], ["over", { design: {} }]]);
    }
  });

  it("becomes one answer with its versions, and shows the newest", () => {
    const now = hear({ kind: "text", piece: "Here " }, { kind: "line", says: "Drawing", status: "now" }, { kind: "line", says: "Version 1", status: "done" }, { kind: "version", design, version }, { kind: "text", piece: "it is." });
    expect(now.talk).toHaveLength(2);
    expect(now.talk[1]).toEqual({ who: "ai", text: "Here it is.", lines: [{ says: "Version 1", status: "done" }], versions: [1] });
    expect(now.version).toBe(version);
  });

  it("forgets a permission only when that one is over", () => {
    const asked = hear({ kind: "permission", id: "ask-2", wants: "rm", options: [] });
    expect(heard(asked, { kind: "permission_over", id: "ask-1" }).permission?.id).toBe("ask-2");
    expect(heard(asked, { kind: "permission_over", id: "ask-2" }).permission).toBeNull();
  });
});

describe("a size", () => {
  const size = { min: 20, max: 80, step: 0.5 };

  it("stays on its steps and inside its ends", () => {
    expect([onStep(33.26, size), onStep(5, size), onStep(500, size)]).toEqual([33.5, 20, 80]);
  });
});

it("has a unit only when it is a length", () => {
  expect(["Turns", "Terraces", "Clock hour", "Number of waves", "Waves around it", "Twist in degrees", "Lean angle", "How many pens"].map(unitOf)).toEqual(Array(8).fill(""));
  expect(["Extra room between turns", "Pen hole width", "Wall", "Step height", "Terrace height", "Phone thickness, with case"].map(unitOf)).toEqual(Array(6).fill("mm"));
});

it("goes back to what one saw before, not to the version with the number before", () => {
  const seen = [4, 3, 2, 5].reduce((trail, shown) => walk(trail, "tray-1", [1, 2, 3, 4], shown), NO_TRAIL);
  expect(seen.seen[seen.at - 1]).toBe(2);
  expect(walk(seen, "tray-1", [], 2).seen[seen.at]).toBe(5); // and forward again
});

const ai: AboutAI = { id: "claude-code", name: "Claude Code", chosen: true, state: "ready", says: "", models: [], model: "" };
const codex: AboutAI = { ...ai, id: "codex", name: "Codex", chosen: false, state: "untested" };
const health = { facings: {}, version: "", source: "", draws: true, why_not: null, designs_folder: "", designs: { folder: "~/Open Maker", there: true, count: 0, moving: null, note: null }, knows: "", knows_chars: 4000, ais: [ai, codex], message_chars: 100, takes: { files: 10, bytes: {}, kinds: {}, folder: true }, print_page: null, update, examples: [{ name: "pen-cup", title: "Pen cup", colour: "Orange", pictures: { day: "/d", night: "/n", shade: "/s" } }], examples_state: "here", examples_on: true } satisfies Health;
const model = (id: string, name: string, more: Partial<Model> = {}): Model => ({ id, name, about: "", older: false, thinking: [], ...more });
const does = { look: vi.fn().mockResolvedValue(undefined), change: vi.fn().mockResolvedValue(undefined), test: vi.fn().mockResolvedValue(undefined) };
const waits = { ones: [], says: "", going: false, onAway: vi.fn(), onChange: () => "", elsewhere: null };
beforeEach(() => vi.clearAllMocks());

it("says at the first start that our designs are coming, and what may hold them up when it takes long", () => {
  vi.useFakeTimers();
  const start = { does, onExample: vi.fn(), onMore: vi.fn(), onSettings: vi.fn(), onSend: vi.fn().mockResolvedValue(true) };
  const coming: Health = { ...health, examples: [], examples_state: "coming" };
  const { rerender } = render(<Start {...start} health={coming} />);
  expect(screen.getByText("Our designs are being downloaded.")).toBeVisible();
  act(() => void vi.advanceTimersByTime(9000));
  expect(screen.getByText(/still being downloaded. Is a security program asking about Open Maker/)).toBeVisible();
  rerender(<Start {...start} health={health} />);
  expect(screen.queryByText(/being downloaded/)).toBeNull();
  vi.useRealTimers();
});

it("says nothing about an AI that works, marks one that doesn't, and shows a logo only where there is one", () => {
  const pick = { does, onSettings: vi.fn() };
  const { container, rerender } = render(<PickAI {...pick} ais={[ai]} />);
  expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent(/^Claude Code$/);
  expect(container.querySelector("img")).toBeNull();
  rerender(<PickAI {...pick} ais={[{ ...ai, state: "signed_out" }]} />);
  expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent("Not signed in");
  rerender(<PickAI {...pick} ais={[{ ...ai, logo: "data:image/svg+xml;base64,PHN2Zy8+" }]} />);
  expect(container.querySelector("img")).toHaveAttribute("src", "data:image/svg+xml;base64,PHN2Zy8+");
});

describe("the box", () => {
  it("leaves the field's own Undo alone: what is typed goes nowhere but into its value", async () => {
    render(<Box {...nothing} />);
    const field = screen.getByRole("textbox", { name: "Your message" });
    await userEvent.type(field, "A round tray");
    expect(field).toHaveValue("A round tray");
    expect(field.textContent).toBe(""); // with words in here Chromium begins a new step at each letter
  });

  const nothing = { health, does, working: false, placeholder: "", spot: null, onSpot: vi.fn(), onSettings: vi.fn(), onSend: vi.fn().mockResolvedValue(true), onStop: vi.fn() };
  const field = () => screen.getByRole("textbox", { name: "Your message" });

  it("sends with Enter and makes a line with Shift and Enter", async () => {
    render(<Box {...nothing} />);
    await userEvent.type(field(), "A tray{Shift>}{Enter}{/Shift}for clips{Enter}");
    expect(nothing.onSend).toHaveBeenCalledExactlyOnceWith("A tray\nfor clips");
    expect(field()).toHaveValue("");
  });

  it("gives the words back when they could not be sent", async () => {
    render(<Box {...nothing} onSend={vi.fn().mockResolvedValue(false)} />);
    await userEvent.type(field(), "A tray{Enter}");
    await waitFor(() => expect(field()).toHaveValue("A tray"));
  });

  it("says that it needs an AI when somebody writes without one, and keeps the words", async () => {
    render(<Box {...nothing} health={{ ...health, ais: [{ ...ai, chosen: false }] }} />);
    await userEvent.type(field(), "A tray{Enter}");
    expect(nothing.onSend).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("it needs an AI of yours");
    expect(field()).toHaveValue("A tray");
  });

  const pickAI = () => screen.getByRole("button", { name: "Your AI" });
  const pickModel = () => screen.getByRole("button", { name: "The model" });
  const lists = () => screen.queryAllByRole("group").length;

  it("closes a list with a press anywhere else, the box itself included, and with Escape", async () => {
    render(<Box {...nothing} />);
    await userEvent.click(pickAI());
    expect(lists()).toBe(1);
    await userEvent.click(field());
    expect(lists()).toBe(0);
    expect(field()).toHaveFocus();
    await userEvent.click(pickAI());
    await userEvent.click(pickModel()); // one list at a time
    expect(screen.queryByRole("group", { name: "Your AI" })).toBeNull();
    expect(screen.getByRole("group", { name: "The model" })).toBeVisible();
    await userEvent.keyboard("{Escape}");
    expect(lists()).toBe(0);
  });

  it("tests an AI when it is chosen for the first time, and one can type on at once", async () => {
    render(<Box {...nothing} />);
    await userEvent.click(pickAI());
    await userEvent.click(screen.getByRole("button", { name: /Codex/ }));
    expect(lists()).toBe(0);
    expect(field()).toHaveFocus();
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "codex" });
    await waitFor(() => expect(does.test).toHaveBeenCalledExactlyOnceWith("codex"));
  });

  it("has the model on its own, with a search when there are many, and changing it tests nothing", async () => {
    const models = [model("", "OpenAI/GPT-3"), ...Array.from({ length: 9 }, (_, at) => model(`openai/gpt-${at}`, `OpenAI/GPT-${at}`)), model("minimax/m4", "MiniMax (minimax.io)/MiniMax-M4")];
    render(<Box {...nothing} health={{ ...health, ais: [{ ...ai, models }, codex] }} />);
    expect(pickModel()).toHaveTextContent("GPT-3");
    await userEvent.click(pickModel());
    await userEvent.type(screen.getByRole("textbox", { name: "Search a model" }), "minimax m4");
    await userEvent.click(screen.getByRole("button", { name: "MiniMax-M4" }));
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "claude-code", model: "minimax/m4" });
    expect(does.test).not.toHaveBeenCalled();
  });

  it("shows the models as their maker names them, the older ones on request, and how hard this one can think", async () => {
    const thinking = ["low", "high", "xhigh"];
    const models = [model("", "Opus 5.6", { thinking }), model("opus", "Opus 5.6", { thinking }), model("haiku", "Haiku 5.5", { about: "Fastest for quick answers" }), model("opus-5", "Opus 5", { older: true })];
    const { rerender } = render(<Box {...nothing} health={{ ...health, ais: [{ ...ai, models }] }} />);
    await userEvent.click(pickModel());
    const list = within(screen.getByRole("group", { name: "The model" }));
    expect(list.getAllByRole("button", { name: /Opus 5.6/ })).toHaveLength(1); // the usual one, and not the same one twice
    expect(list.getByRole("button", { name: /Opus 5.6/ })).toHaveTextContent("Recommended by Claude Code");
    expect(list.getByRole("button", { name: /Haiku 5.5/ })).toHaveTextContent("Fastest for quick answers");
    expect(list.queryByRole("button", { name: "Opus 5" })).toBeNull();
    await userEvent.click(list.getByRole("button", { name: "1 older one" }));
    expect(list.getByRole("button", { name: "Opus 5" })).toBeVisible();
    await userEvent.click(list.getByRole("button", { name: "Very high" }));
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "claude-code", thinking: "xhigh" });
    expect(screen.getByRole("group", { name: "The model" })).toBeVisible(); // it stays, so that one sees it
    rerender(<Box {...nothing} health={{ ...health, ais: [{ ...ai, models, thinking: "xhigh" }] }} />);
    expect(pickModel()).toHaveTextContent("Opus 5.6, very high");
  });

  it("takes the name of a model that it doesn’t know", async () => {
    render(<Box {...nothing} />);
    await userEvent.click(pickModel());
    await userEvent.type(screen.getByRole("textbox", { name: "A model’s name" }), "my-model{Enter}");
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "claude-code", model: "my-model" });
  });

  it("says what stands in the way of an AI, and never chooses one that can't answer", async () => {
    render(<Box {...nothing} health={{ ...health, ais: [{ ...ai, state: "failed", says: "It stopped." }, { ...codex, state: "signed_out", says: "Open the Terminal, type codex login." }, { ...codex, id: "goose", name: "Goose", state: "missing" }] }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("It stopped.");
    await userEvent.click(pickAI());
    expect(screen.queryByRole("button", { name: /Goose/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Codex/ }));
    expect(screen.getByText(/type codex login/)).toBeVisible();
    expect(does.change).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Add another AI" }));
    expect(nothing.onSettings).toHaveBeenCalledOnce();
  });
});

describe("the chat", () => {
  const nothing = { health, does, design, ideas: [], working: false, shown: null, permission: null, spot: null, onSpot: vi.fn(), onSettings: vi.fn(), onSend: vi.fn().mockResolvedValue(true), onStop: vi.fn(), onAnswer: vi.fn(), onShow: vi.fn(), onFold: vi.fn(), waits };

  it("sends the answers to its questions together, with their units", async () => {
    const questions = [{ question: "How thick is your desk?", unit: "mm", suggestion: "25" }, { question: "Which colour is the cable?" }];
    render(<Chat {...nothing} talk={[{ who: "you", text: "A clip" }, { who: "ai", text: "", questions }]} />);
    expect(screen.getByRole("button", { name: "Send the answers" })).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox", { name: /colour/ }), "Black");
    await userEvent.click(screen.getByRole("button", { name: "Send the answers" }));
    expect(nothing.onSend).toHaveBeenCalledWith("How thick is your desk? 25 mm\nWhich colour is the cable? Black");
  });

  it("lets the person answer an agent that asks for a permission", async () => {
    const permission = { id: "ask-1", wants: "rm -rf build", options: [{ id: "yes", says: "Allow once", kind: "allow_once" as const }, { id: "no", says: "Reject", kind: "reject_once" as const }] };
    render(<Chat {...nothing} working talk={[{ who: "you", text: "x" }, { who: "ai", text: "" }]} permission={permission} />);
    expect(screen.getByText("rm -rf build")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(nothing.onAnswer).toHaveBeenCalledWith("no");
  });

  it("ends an answer with what was made, how long it took, and what one might want next", async () => {
    render(<Chat {...nothing} talk={[{ who: "you", text: "x" }, { who: "ai", text: "Here.", versions: [1], seconds: 34, next: ["Make it wider"] }]} />);
    expect(screen.getByRole("button", { name: /Version 1/ })).toHaveTextContent("Drawn in 34 seconds");
    await userEvent.click(screen.getByRole("button", { name: "Make it wider" }));
    expect(nothing.onSend).toHaveBeenCalledWith("Make it wider");
  });

  it("asks after five minutes whether to go on", () => {
    render(<Chat {...nothing} working talk={[{ who: "you", text: "x" }, { who: "ai", text: "", seconds: 301 }]} />);
    expect(screen.getByRole("button", { name: "stop it" })).toBeVisible();
  });
});

it("opens a piece from the start page at once, also without an AI", async () => {
  const onExample = vi.fn();
  render(<Start health={{ ...health, ais: [] }} does={does} onExample={onExample} onMore={vi.fn()} onSettings={vi.fn()} onSend={vi.fn()} />);
  expect(screen.getByText(/draws with an AI of yours/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Pen cup" }));
  expect(onExample).toHaveBeenCalledExactlyOnceWith("pen-cup");
});

it("tags a product line of ours on the start page", () => {
  const lamp = { name: "lamp", title: "Lithophane lamp", colour: "Silver", pictures: { day: "/d", night: "/n", shade: "/s" }, kind: "product line" as const };
  render(<Start health={{ ...health, examples: [...health.examples, lamp] }} does={does} onExample={vi.fn()} onMore={vi.fn()} onSettings={vi.fn()} onSend={vi.fn()} />);
  expect(screen.getByRole("button", { name: "Lithophane lamp Product line" })).toBeVisible();
  expect(screen.getAllByText("Product line")).toHaveLength(1);
});

it("puts our product lines among designs of ours on the start page, first, and opens one from its own program", async () => {
  const onLine = vi.fn();
  const onExample = vi.fn();
  const lamp = { name: "lithophane-lamp", title: "Lithophane lamp", colour: "", pictures: { day: "/d", night: "/n", shade: "/s" }, kind: "product line" as const };
  render(<Start health={{ ...health, lines: [lamp] }} does={does} onExample={onExample} onLine={onLine} onMore={vi.fn()} onSettings={vi.fn()} onSend={vi.fn()} />);
  const tiles = within(screen.getByRole("group", { name: "Pieces to start from" })).getAllByRole("button");
  expect(tiles.map((one) => one.textContent)).toEqual(["Lithophane lamp Product line", "Pen cup"]);
  expect(screen.queryByRole("heading", { name: "Product lines" })).toBeNull();
  await userEvent.click(tiles[0]!);
  expect(onLine).toHaveBeenCalledExactlyOnceWith("lithophane-lamp");
  expect(onExample).not.toHaveBeenCalled();
});

it("shows our product lines without internet and with designs of ours turned off", () => {
  const lamp = { name: "lithophane-lamp", title: "Lithophane lamp", colour: "", pictures: { day: "/d", night: "/n", shade: "/s" }, kind: "product line" as const };
  render(<Start health={{ ...health, examples: [], examples_state: "missing", examples_on: false, lines: [lamp] }} does={does} onExample={vi.fn()} onLine={vi.fn()} onMore={vi.fn()} onSettings={vi.fn()} onSend={vi.fn()} />);
  expect(screen.getByRole("button", { name: "Lithophane lamp Product line" })).toBeVisible();
  expect(screen.queryByRole("status")).toBeNull(); // nothing says that ours are missing, since one stands there
});

it("stays at the end of the talk when a picture comes late, but not for somebody who reads further up", async () => {
  const chat = { health, does, design, working: false, ideas: [], permission: null, spot: null, shown: null, onSpot: vi.fn(), onSettings: vi.fn(), onSend: vi.fn(), onStop: vi.fn(), onAnswer: vi.fn(), onShow: vi.fn(), onFold: vi.fn(), waits };
  render(<Chat {...chat} talk={[{ who: "you", text: "Like this", files: [{ id: "p1", name: "desk.jpg", kind: "picture", says: "Picture", trouble: "", picture: true }] }]} />);
  const list = document.querySelector<HTMLElement>(".talk")!;
  const scrollTo = vi.fn();
  Object.assign(list, { scrollTo });
  const isAt = (scrollTop: number, scrollHeight: number) => {
    Object.defineProperties(list, { scrollHeight: { value: scrollHeight, configurable: true }, clientHeight: { value: 300, configurable: true }, scrollTop: { value: scrollTop, configurable: true } });
    fireEvent.scroll(list);
  };
  const comes = async () => {
    scrollTo.mockClear();
    fireEvent.load(screen.getByRole("img", { name: "desk.jpg" }));
    await new Promise((resolve) => setTimeout(resolve, 30));
  };
  isAt(700, 1000);
  isAt(700, 1200); // it has grown, and nobody has moved
  await comes();
  expect(scrollTo).toHaveBeenCalledWith({ top: 1200 });
  isAt(400, 1200);
  await comes();
  expect(scrollTo).not.toHaveBeenCalled();
});

it("takes a change back right where it was made, and puts it there again", async () => {
  const three = { ...design, versions: [1, 2, 3].map((number) => ({ number, why: `Change ${number}`, made_at: "" })) };
  const chat = { health, does, design: three, working: false, ideas: [], permission: null, spot: null, onSpot: vi.fn(), onSettings: vi.fn(), onSend: vi.fn(), onStop: vi.fn(), onAnswer: vi.fn(), onShow: vi.fn(), onFold: vi.fn(), waits, talk: [{ who: "you" as const, text: "Taller" }, { who: "ai" as const, text: "It is 12 mm taller.", versions: [2, 3] }] };
  const { rerender } = render(<Chat {...chat} shown={3} />);
  expect(screen.getByRole("button", { name: /Version 3/ })).toHaveTextContent("Change 3");
  await userEvent.click(screen.getByRole("button", { name: "Undo" }));
  expect(chat.onShow).toHaveBeenLastCalledWith(1); // before this answer, and not one of its tries
  rerender(<Chat {...chat} shown={1} />);
  await userEvent.click(screen.getByRole("button", { name: "Put it back" }));
  expect(chat.onShow).toHaveBeenLastCalledWith(3);
});

it("says what fits this piece, and names a file as it is", () => {
  expect(ideasIn('"""Marble run\n\nAsk for: One more turn | A wider cup\n"""\nimport math')).toEqual(["One more turn", "A wider cup"]);
  expect(ideasIn("from build123d import *")).toEqual([]);
  expect([fileName("Straße für Stifte", 2, "stl"), fileName("मेज़", 1, "3mf")]).toEqual(["Strasse-fur-Stifte-v2.stl", "design-v1.3mf"]);
});

it("makes a STEP file when somebody wants it, shows that it works on it, and says why when it can't", async () => {
  const saved: string[] = [];
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(this.getAttribute("href")!);
  });
  let done!: (answer: Response) => void;
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((answer) => (done = answer))));
  const onTrouble = vi.fn();
  const onDone = vi.fn();
  const onSave = vi.fn().mockResolvedValue({ ...version, number: 4 }); // what was changed was saved first
  render(<SaveStep version={version} onSave={onSave} onTrouble={onTrouble} onDone={onDone} />);
  const button = screen.getByRole("button", { name: /STEP/ });
  await userEvent.click(button);
  await userEvent.click(button); // once more changes nothing
  expect([onSave, fetch].map((one) => vi.mocked(one).mock.calls.length)).toEqual([1, 1]);
  expect(button).toHaveTextContent("Making it");
  expect(saved).toEqual([]);
  done(new Response("ISO-10303-21;"));
  await waitFor(() => expect(saved).toEqual(["/api/designs/tray-1/4.step"]));
  expect(onDone).toHaveBeenCalledOnce();
  await userEvent.click(button);
  done(new Response(JSON.stringify({ ok: false, error: { message: "The drawing took too long." } }), { status: 422 }));
  await waitFor(() => expect(onTrouble).toHaveBeenCalledExactlyOnceWith("The drawing took too long."));
  expect(button).not.toHaveTextContent("Making it");
  click.mockRestore();
  vi.unstubAllGlobals();
});

describe("having it printed", () => {
  it("says first what happens, saves and opens only then, and stays to say what is next", async () => {
    const saved: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      saved.push(`${this.getAttribute("href")} ${this.download}`);
    });
    const onOpen = vi.fn();
    const card = { version, title: "Tray für Clips", page: "https://example.com/custom", onOpen };
    const { rerender } = render(<Printed {...card} wait={<p>Saving what you changed</p>} />);
    const button = screen.getByRole("button", { name: "Have it printed" });
    await userEvent.click(button);
    expect(onOpen).toHaveBeenCalledOnce();
    expect(screen.queryByRole("link", { name: /Continue/ })).toBeNull(); // nobody gets the sizes of before
    rerender(<Printed {...card} wait={null} />);
    expect(screen.getByRole("heading")).toHaveTextContent("Afterlight Engineering prints it and sends it to you");
    expect(saved).toEqual([]);
    await userEvent.click(screen.getByRole("link", { name: /Continue/ }));
    expect(saved).toEqual(["/api/designs/tray-1/1.3mf Tray-fur-Clips-v1.3mf"]);
    window.dispatchEvent(new Event("blur")); // the website came to the front
    expect(screen.getByText("Tray-fur-Clips-v1.3mf")).toBeVisible();
    expect(screen.getByRole("link", { name: "Open the page again" })).toHaveAttribute("href", "https://example.com/custom");
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByRole("heading")).toBeNull();
    vi.restoreAllMocks();
  });
});

describe("the AIs in the settings", () => {
  const away: AboutAI = { ...codex, id: "goose", name: "Goose", state: "missing", tried: false, get: "https://example.com/goose" };
  const key: AboutAI = { ...codex, id: "api-key", name: "Your own API key", state: "no_key", says: "Needs a key." };

  it("say of each one what is true, and what one can do", async () => {
    const works: AboutAI = { ...ai, version: "2.1", worked_at: new Date().toISOString(), models: [model("", "Opus 5.6", { thinking: ["low", "high"] })] };
    render(<YourAI ais={[works, { ...codex, tried: true }, away, { ...codex, id: "gemini", name: "Gemini CLI", state: "failed", says: "It stopped." }]} does={does} />);
    const used = within(screen.getByRole("region", { name: "In use" }));
    expect(used.getByText("It works. It last drew here just now.")).toBeVisible();
    await userEvent.click(used.getByRole("button", { name: "High" }));
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "claude-code", thinking: "high" });
    expect(screen.getByText("Not tested yet")).toBeVisible();
    expect(screen.getByText("It stopped.")).toBeVisible();
    expect(screen.getByText("You can add 1 more")).toBeVisible();
    expect(screen.getByRole("link", { name: /Get it/, hidden: true })).toHaveAttribute("href", "https://example.com/goose");
    does.change.mockClear();
    await userEvent.click(screen.getByRole("button", { name: "Use" }));
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "codex" });
    await waitFor(() => expect(does.test).toHaveBeenCalledExactlyOnceWith("codex"));
  });

  it("take a key in a field that hides it, and test it", async () => {
    render(<YourAI ais={[key]} does={does} />);
    expect(screen.queryByLabelText("Key from Anthropic")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Add a key" }));
    const field = screen.getByLabelText("Key from Anthropic");
    expect(field).toHaveAttribute("type", "password");
    await userEvent.type(field, "sk-test{Enter}");
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "api-key", api_key: "sk-test" });
    await waitFor(() => expect(does.test).toHaveBeenCalledExactlyOnceWith("api-key"));
    expect(screen.queryByLabelText("Key from Anthropic")).toBeNull();
  });
});

it("keeps the colour of each design", () => {
  paint("tray-1", "#c0392b");
  expect([colourOf("tray-1"), colourOf("tray-2"), colourOf(null)]).toEqual(["#c0392b", "#7fb8ad", "#7fb8ad"]);
});

it("says times and sizes in plain words", () => {
  const now = new Date("2026-12-24T12:00:00Z").getTime();
  expect([ago("2026-12-24T11:59:30Z", now), ago("2026-12-24T09:00:00Z", now), ago("2026-12-20T09:00:00Z", now)]).toEqual(["just now", "3 hours ago", "20 December"]);
  expect(measures([40, 20.04, 9.96])).toBe("40 × 20 × 10 mm");
});
