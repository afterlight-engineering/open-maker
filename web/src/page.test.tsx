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
import { besideTheSwitch, onTheWeb } from "./shell/words";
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

  it("puts what a search brought back to the search, and takes no other line away", () => {
    const now = hear({ kind: "line", says: "Web search: “a”", status: "done", links: [] }, { kind: "line", says: "Web search: “b”", status: "done", links: [] }, { kind: "line", says: "Version 1", status: "done" }, { kind: "line", says: "Web search: “a”", status: "done", links: ["https://a.example/"] });
    expect(now.talk[1]?.lines).toEqual([{ says: "Web search: “b”", status: "done", links: [] }, { says: "Version 1", status: "done" }, { says: "Web search: “a”", status: "done", links: ["https://a.example/"] }]);
  });

  it("keeps both questions to one page", () => {
    const line = { kind: "line" as const, says: "Web page: https://a.example/", status: "done" as const, links: ["https://a.example/"] };
    expect(hear({ ...line, asks: "How wide?" }, { ...line, asks: "How deep?" }).talk[1]?.lines).toHaveLength(2);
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
const health = { facings: {}, version: "", source: "", draws: true, why_not: null, designs_folder: "", designs: { folder: "~/Open Maker", there: true, count: 0, moving: null, note: null }, knows: "", knows_chars: 4000, ais: [ai, codex], message_chars: 100, takes: { files: 10, bytes: {}, kinds: {}, folder: true }, print_page: null, update, examples: [{ name: "pen-cup", title: "Pen cup", colour: "Orange", pictures: { day: "/d", night: "/n", shade: "/s" } }], examples_state: "here", examples_on: true, looks_up: true } satisfies Health;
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

  it("asks an OpenAI-compatible API for its models the moment its list is opened, and nobody else", async () => {
    const ones = [model("", "Llama Swap/Model One"), model("llama-swap/one", "Llama Swap/Model One"), model("llama-swap/two", "Llama Swap/Model Two")];
    const own = { ...ai, id: "openai", name: "OpenAI-compatible API", models: ones };
    const { rerender } = render(<Box {...nothing} health={{ ...health, ais: [own, codex] }} />);
    await userEvent.click(pickModel());
    expect(does.look).toHaveBeenCalledExactlyOnceWith("openai"); // it asks its base URL once, on this press, and the answer fills the open list
    expect(screen.getByText("The first on its list")).toBeVisible(); // and its maker has recommended nothing
    expect(within(screen.getByRole("button", { name: "Your AI" })).getByText("OpenAI-compatible").tagName).toBe("EM"); // which the narrow chat hides, so that its model can be read
    rerender(<Box {...nothing} health={{ ...health, ais: [{ ...ai, models: ones }, codex] }} />);
    await userEvent.click(pickModel());
    expect(does.look).toHaveBeenCalledExactlyOnceWith("openai"); // another AI writes its own list, so its ten minutes stay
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

  it("says before a page, in a design with files, why it asks", () => {
    const permission = { id: "ask-1", wants: "Web page: https://lights.example/", why: "Files of yours may be in this design, so you’re asked first.", options: [{ id: "yes", says: "Allow it", kind: "allow_once" as const }] };
    render(<Chat {...nothing} working talk={[{ who: "you", text: "x" }, { who: "ai", text: "" }]} permission={permission} />);
    expect(screen.getByText(/so you’re asked first/)).toBeVisible();
    expect(screen.getByText("Waiting for your answer")).toBeVisible();
    expect(screen.queryByText(/something of its own/)).toBeNull();
    expect(screen.getByText("Web page: https://lights.example/").tagName).toBe("P"); // words of people, and no command
  });

  it("still shows the answer when a saved search has damaged links", () => {
    const lines = JSON.parse('[{"says":"Web search: lamps","status":"done","links":"missing"},{"says":"Web page: lamp","status":"done","links":[null,{}, "https://lights.example/a"]}]');
    render(<Chat {...nothing} talk={[{ who: "ai", text: "Here.", lines }]} />);
    expect(screen.getByText("Here.")).toBeVisible();
    expect(screen.getByRole("link", { name: "lights.example" })).toHaveAttribute("href", "https://lights.example/a");
  });

  it("shows each search and each page whole, and not among the steps", () => {
    const words = `R70 bulb ${"long ".repeat(40)}end`;
    const page = "https://www.lights.example/in/r70?size=mm&colour=warm#top";
    const lines = [
      { says: "Drawing", status: "done" as const },
      { says: `Web search: “${words}”`, status: "done" as const, links: [page, "https://shop.example/r70", "javascript:alert(1)", "http://plain.example/"] },
      { says: `Web page: ${page}`, status: "done" as const, links: [page], asks: "How wide is it?" },
      { says: "Web page: javascript:alert(1)", status: "done" as const, links: ["javascript:alert(1)"] },
      { says: "Web page: https://evil.example/?text=x", status: "done" as const, links: [] },
      { says: "Web page: https://home.example/", status: "failed" as const, links: [] },
    ];
    const talk = [{ who: "you" as const, text: "x" }, { who: "ai" as const, text: "Here.", lines }];
    const { rerender } = render(<Chat {...nothing} talk={talk} />);
    const web = within(screen.getByText(/Looked up on the web/).closest("details")!);
    expect(web.getAllByRole("listitem").map((one) => one.textContent)).toEqual([`Web search: “${words}” lights.exampleshop.example`, `Web page:  ${page}It wanted to know: “How wide is it?”`, "Web page: javascript:alert(1) ", "Web page: https://evil.example/?text=x ", "Web page: https://home.example/ It stayed shut, because it doesn’t lead out to the web."]);
    expect(screen.getByText(/Looked up on the web/)).toHaveTextContent("Looked up on the web: 1 search and 4 pages");
    expect(web.getAllByRole("listitem")[0]).not.toBeVisible(); // many fold up behind the answer
    expect(web.getAllByRole("link").map((one) => one.getAttribute("href"))).toEqual([page, "https://shop.example/r70", page]);
    expect(screen.getAllByText(/Web search/)).toHaveLength(1);
    rerender(<Chat {...nothing} working talk={talk} />);
    for (const one of web.getAllByRole("listitem")) expect(one).toBeVisible(); // while it works nobody has to open it first
    expect(screen.getByText("Looking it up")).toBeVisible(); // and it isn't said twice
    rerender(<Chat {...nothing} talk={[talk[0]!, { ...talk[1]!, lines: lines.slice(0, 4) }]} />);
    for (const one of web.getAllByRole("listitem")) expect(one).toBeVisible(); // three stay open, with three links
    const same = ["https://www.phone.example/a", "https://www.phone.example/b"];
    rerender(<Chat {...nothing} talk={[talk[0]!, { ...talk[1]!, lines: [{ says: "Web search: “a”", status: "done", links: [...same, page, "https://shop.example/"] }] }]} />);
    expect(screen.getByText(/Looked up on the web/)).toHaveTextContent("Looked up on the web: 1 search");
    expect(screen.getByText("www.phone.example/b")).not.toBeVisible(); // more than three links fold up, too, and two pages of one website can be told apart
    rerender(<Chat {...nothing} talk={[talk[0]!, { ...talk[1]!, lines: [{ says: "Web search: “a”", status: "failed", links: [] }] }]} />);
    expect(screen.getByText("It brought nothing back.")).toBeVisible();
  });

  it("has one button for the switch, once, where an AI has said that it can’t look something up", async () => {
    const can = { ...health, looks_up: false, ais: [{ ...ai, looks_up: true }] };
    const says = "I can’t look it up while “Let it look things up on the web” is switched off under Settings, Your AI.";
    const talk = [{ who: "you" as const, text: "x" }, { who: "ai" as const, text: "Here." }, { who: "ai" as const, text: says }, { who: "you" as const, text: says }, { who: "ai" as const, text: says }];
    const button = () => screen.queryAllByRole("button", { name: "Open Settings, Your AI" });
    const { rerender } = render(<Chat {...nothing} health={can} talk={talk} />);
    expect(button()).toHaveLength(1);
    expect(screen.getAllByText(says)[0]?.closest(".ai")).toContainElement(button()[0]!);
    await userEvent.click(button()[0]!);
    expect(nothing.onSettings).toHaveBeenCalledOnce();
    for (const other of [{ ...can, looks_up: true }, { ...can, ais: [ai] }, { ...can, ais: [{ ...codex, looks_up: true }, ai] }]) {
      rerender(<Chat {...nothing} health={other} talk={talk} />);
      expect(button()).toHaveLength(0);
    }
    rerender(<Chat {...nothing} health={can} talk={talk.slice(0, 2)} />);
    expect(button()).toHaveLength(0); // nobody has spoken of it
  });

  it("ends an answer with what was made, how long it took, and what one might want next", async () => {
    render(<Chat {...nothing} talk={[{ who: "you", text: "x" }, { who: "ai", text: "Here.", versions: [1], seconds: 34, next: ["Make it wider"] }]} />);
    expect(screen.getByRole("button", { name: /Version 1/ })).toHaveTextContent("Drawn in 34 seconds"); // and by whom only where there are several (hosted.py)
    await userEvent.click(screen.getByRole("button", { name: "Make it wider" }));
    expect(nothing.onSend).toHaveBeenCalledWith("Make it wider");
  });

  it("says under each answer how many credits it took, where they are counted", () => {
    const talk = [{ who: "you", text: "x" }, { who: "ai", text: "Here.", versions: [1], seconds: 34, model: "Brio", credits: 1234 }, { who: "you", text: "y" }, { who: "ai", text: "", trouble: "You stopped it.", model: "Brio", credits: 1 }] as const;
    render(<Chat {...nothing} talk={talk.map((one) => ({ ...one, versions: "versions" in one ? [...one.versions] : undefined }))} />);
    expect(screen.getByRole("button", { name: /Version 1/ })).toHaveTextContent("Brio · 1,234 credits");
    expect(screen.getByText("Brio · 1 credit")).toBeVisible(); // also when somebody stopped it, so that the numbers add up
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
    const button = screen.getByRole("button", { name: "Order a print" });
    await userEvent.click(button);
    expect(onOpen).toHaveBeenCalledOnce();
    expect(screen.queryByRole("link", { name: /Continue/ })).toBeNull(); // nobody gets the sizes of before
    rerender(<Printed {...card} wait={null} />);
    expect(screen.getByRole("heading")).toHaveTextContent("Afterlight Engineering prints it and ships it to you");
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
  const key: AboutAI = { ...codex, id: "api-key", name: "Anthropic API", state: "no_key", says: "Needs a key." };

  it("say of each one what is true, and what one can do", async () => {
    const works: AboutAI = { ...ai, version: "2.1", worked_at: new Date().toISOString(), models: [model("", "Opus 5.6", { thinking: ["low", "high"] })] };
    render(<YourAI health={{ ...health, ais: [works, { ...codex, tried: true }, away, { ...codex, id: "gemini", name: "Gemini CLI", state: "failed", says: "It stopped." }], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />);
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

  it("may look things up on the web, which one can switch off, and it says what goes where", async () => {
    const onLooksUp = vi.fn(async () => undefined);
    const [claude, its] = [{ ...ai, looks_up: true }, { ...codex, looks_up: true }];
    const { rerender } = render(<YourAI health={{ ...health, ais: [claude, its], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={onLooksUp} />);
    const own = screen.getByRole("checkbox", { name: /Let it look things up on the web/ });
    expect(own).toBeChecked();
    expect(screen.getByText(/asked before it searches. What goes where stands under “What leaves this computer”/)).toBeVisible();
    await userEvent.click(own);
    expect(onLooksUp).toHaveBeenCalledExactlyOnceWith(false);
    rerender(<YourAI health={{ ...health, ais: [{ ...claude, chosen: false }, { ...its, chosen: true }], looks_up: false }} does={does} onChanged={vi.fn()} onLooksUp={onLooksUp} />);
    expect(screen.getByRole("checkbox", { name: /Let it look/ })).not.toBeChecked();
    expect(screen.getByText(/programs of a plugin, it doesn’t search/)).toBeVisible();
    rerender(<YourAI health={{ ...health, ais: [{ ...claude, chosen: false }, its, { ...codex, id: "cursor", name: "Cursor", chosen: true }], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={onLooksUp} />);
    expect(screen.getByText(/This switch is for Claude Code, Codex and the Anthropic API. Cursor can have web tools of its own. It asks you before/)).toBeVisible();
    rerender(<YourAI health={{ ...health, ais: [{ ...key, chosen: true }], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={onLooksUp} />);
    expect(screen.getByText(/Anthropic doesn’t let Claude search the web with this key/)).toBeVisible();
    rerender(<YourAI health={{ ...health, ais: [{ ...key, chosen: true, looks_up: true }], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={onLooksUp} />);
    expect(screen.getByText(/bills you one US cent for each search/)).toBeVisible();
    rerender(<YourAI health={{ ...health, ais: [{ ...claude, looks_up: false }], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={onLooksUp} />);
    expect(screen.getByText(/works in another way than Open Maker knows/)).toBeVisible();
  });

  it("take a key in a field that hides it, and test it", async () => {
    render(<YourAI health={{ ...health, ais: [key], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />);
    expect(screen.queryByLabelText("Key from Anthropic")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Add a key" }));
    const field = screen.getByLabelText("Key from Anthropic");
    expect(field).toHaveAttribute("type", "password");
    await userEvent.type(field, "sk-test{Enter}");
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "api-key", api_key: "sk-test" });
    await waitFor(() => expect(does.test).toHaveBeenCalledExactlyOnceWith("api-key"));
    expect(screen.queryByLabelText("Key from Anthropic")).toBeNull();
  });

  const own: AboutAI = { ...codex, id: "openai", name: "OpenAI-compatible API", state: "no_key", base: "" };

  it("take a base URL and its API key together, so that the key goes to no other server", async () => {
    render(<YourAI health={{ ...health, ais: [own], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Set it up" }));
    const field = screen.getByLabelText("Base URL");
    expect(field).toHaveFocus();
    expect(field).toHaveValue(""); // nobody is sent anywhere who didn't say where
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    await userEvent.type(field, "https://ai.example.com/v1");
    expect(screen.getByLabelText("API key")).toHaveAttribute("type", "password");
    await userEvent.type(screen.getByLabelText("API key"), "sk-test{Enter}"); // and nobody pressed Save at the base URL
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "openai", base: "https://ai.example.com/v1", api_key: "sk-test" });
    await waitFor(() => expect(does.test).toHaveBeenCalledExactlyOnceWith("openai"));
    expect(screen.queryByLabelText("API key")).toBeNull();
  });

  it("say beside a base URL why it can't be used, and keep what was typed", async () => {
    does.change.mockRejectedValueOnce(new Error("Begin this base URL with https://."));
    render(<YourAI health={{ ...health, ais: [own], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Set it up" }));
    const field = screen.getByLabelText("Base URL");
    await userEvent.type(field, "http://ai.example.com/v1{Enter}");
    expect(field.closest("form")).toContainElement(await screen.findByRole("alert"));
    expect(field).toHaveValue("http://ai.example.com/v1");
    expect(does.test).not.toHaveBeenCalled();
    await userEvent.type(field, "{Backspace}"); // it was said of another one than stands there now
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it.each([
    ["https://api.openai.com/v1", true], ["https://API.openai.com", true], ["https://eu.api.openai.com/v1", true],
    ["https://api.openai.com.evil.example/v1", false], ["https://openrouter.ai/api/v1", false],
  ])("say below %s whether its models can draw here, and save it all the same", async (base, says) => {
    render(<YourAI health={{ ...health, ais: [own], looks_up: true }} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Set it up" }));
    await userEvent.type(screen.getByLabelText("Base URL"), base);
    expect(Boolean(screen.queryByText(/need a newer API.*Use Codex for OpenAI models/))).toBe(says);
    expect(Boolean(screen.queryByText("Read how"))).toBe(!says);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(does.change).toHaveBeenCalledExactlyOnceWith({ id: "openai", base });
  });

  it("say of an OpenAI-compatible API that it can't search the web here", () => {
    const ais = [{ ...own, state: "ready" as const, chosen: true }];
    for (const says of [besideTheSwitch(ais), onTheWeb(ais)]) {
      expect(says).toContain("no way to search the web");
      expect(says).not.toContain("It asks you");
    }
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
