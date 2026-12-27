import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Health } from "./api/types";
import { App } from "./App";
import { asleep } from "./lib/awake";
import { BEFORE } from "./lib/first";
import { setHosted } from "./lib/hosted";
import first from "../public/first.js?raw";

vi.mock("./viewer/Stage", () => ({ Stage: () => null })); // jsdom has no WebGL

/** On a server the page is there before its Open Maker. What it shows then, and what becomes of what somebody writes. */
const root = document.documentElement;
const health = { ...BEFORE, version: "0.1.6", left: { share: 0.6 }, account: { out: "/account" }, typed: "/-/typed", examples: [{ name: "cactus", title: "Cactus pen holder", colour: "", pictures: { day: "/d", night: "/n", shade: "/s" } }], examples_state: "here" } as Health;
const design = { id: "a-hook", title: "A hook", versions: [], made_at: 1, unsaved: {} };
const old = { id: "the-last-one", title: "The last one", versions: [], made_at: 1, unsaved: {} };

interface Over {
  /** What Open Maker says until `wakes` is called. Each time in turn, and the last one again and again. */
  until?: object[];
  words?: string | null;
  version?: string;
  /** Nobody answers, and then the page goes. */
  silent?: boolean;
}
let wakes = () => undefined as void;
function there({ until = [{ code: "waking" }], words = null, version = "v1", silent = false }: Over = {}) {
  const asked: [string, string | undefined][] = [];
  let [here, kept, turn] = [false, words, 0];
  wakes = () => void (here = true);
  vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => {
    asked.push([path, how?.body as string | undefined]);
    const says = (data: unknown, more: Record<string, string> = {}) => Promise.resolve(new Response(JSON.stringify({ ok: true, data }), { headers: more }));
    if (path === "/-/typed") {
      const gives = kept;
      kept = null;
      return says({ words: gives });
    }
    if (silent) return new Promise(() => undefined);
    if (!here) return Promise.resolve(new Response(JSON.stringify({ ok: false, data: null, error: until[Math.min(turn++, until.length - 1)] }), { status: 503 }));
    if (path === "/api/health") return says(health, { "X-Door-Version": version });
    if (path === "/api/say") return Promise.resolve(new Response(`event: begun\ndata: ${JSON.stringify({ design })}\n\nevent: over\ndata: ${JSON.stringify({ design, seconds: 1 })}\n\n`));
    if (path === "/api/designs/the-last-one") return says({ design: old, version: null, talk: [{ who: "you", text: "Make a boat" }], busy: false, permission: null });
    return says({ ais: health.ais, designs: [], roots: [], deleted_ones: 0, reading: false, files: [] });
  }));
  const sent = () => asked.filter(([path]) => path === "/api/say").map(([, body]) => JSON.parse(body ?? "{}") as object);
  return { asked, sent, api: () => asked.filter(([path]) => path.startsWith("/api/")).length };
}
const later = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
const box = () => screen.getByRole("textbox", { name: "Your message" });
const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });

const real = window.location;
const reload = vi.fn();
beforeEach(() => {
  reload.mockClear();
  vi.stubGlobal("location", { ...window.location, reload });
  vi.useFakeTimers({ shouldAdvanceTime: true });
  window.localStorage.clear();
  window.sessionStorage.clear();
  asleep();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); // jsdom has none
  Object.assign(root.dataset, { hosted: "", version: "v1", keeps: "/-/look", account: "/account" });
  setHosted(true);
});
afterEach(() => {
  act(() => setHosted(false));
  for (const name of ["account", "hosted", "version", "keeps", "typed", "kept", "look", "opens", "theme"]) delete root.dataset[name];
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("while Open Maker wakes up", () => {
  it("the start page stands there at once, and only one question asks for all", async () => {
    const { api } = there();
    render(<App />);
    expect(screen.getByRole("heading", { name: "What should we make?" })).toBeInTheDocument();
    expect(box()).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Show the list" }));
    expect(screen.getByRole("link", { name: "Account" })).toHaveAttribute("href", "/account");
    await later(3000);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(/getting ready/)).toBeNull();
    expect(api()).toBeLessThan(13); // one question, about each 300 ms
    wakes();
    await later(400);
    expect(await screen.findByRole("button", { name: /Cactus pen holder/ })).toBeInTheDocument();
  });

  it("one quiet line says so when it takes long, and goes when it is there", async () => {
    there();
    render(<App />);
    await later(7500);
    expect(screen.queryByText(/still getting ready/)).toBeNull();
    await later(1000);
    expect(screen.getByRole("status", { name: "" })).toHaveTextContent("Open Maker is still getting ready");
    wakes();
    await later(500);
    expect(screen.queryByText(/still getting ready/)).toBeNull();
  });

  it("what somebody writes becomes the bubble at once, and runs once when it is there", async () => {
    const { sent } = there();
    render(<App />);
    await user.type(box(), "A hook for my bag{Enter}");
    expect(screen.getByText("A hook for my bag")).toBeInTheDocument();
    expect(document.querySelector(".chat .doing")).toHaveTextContent("Getting ready");
    expect(sent()).toEqual([]);
    wakes();
    await later(1000);
    expect(sent()).toEqual([{ message: "A hook for my bag" }]);
    await later(5000);
    expect(sent()).toHaveLength(1);
    expect(screen.getAllByText("A hook for my bag")).toHaveLength(1);
  });

  it("it is not lost when the page is loaded again meanwhile, and not sent twice when an AI has begun", async () => {
    const first = there({ silent: true });
    const { unmount } = render(<App />);
    await user.type(box(), "A hook{Enter}");
    unmount();
    asleep();
    const second = there();
    render(<App />);
    expect(screen.getByText("A hook")).toBeInTheDocument();
    wakes();
    await later(1000);
    expect([first.sent(), second.sent()]).toEqual([[], [{ message: "A hook" }]]);
    expect(window.sessionStorage.getItem("open-maker.unsent")).toBeNull();
  });

  it("Stop gives the words back", async () => {
    const { sent } = there();
    render(<App />);
    await user.type(box(), "A hook{Enter}");
    await later(500);
    await user.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(box()).toHaveValue("A hook"));
    expect(screen.queryByRole("alert")).toBeNull();
    wakes();
    await later(1000);
    expect(sent()).toEqual([]);
  });
});

describe("the page is loaded once", () => {
  it.each([["the start page", null], ["a design", "the-last-one"]])("also when %s waits for minutes", async (_, last) => {
    if (last) window.localStorage.setItem("open-maker.design", last);
    const { asked } = there();
    render(<App />);
    await later(90_000);
    wakes();
    await later(10_000);
    expect(reload).not.toHaveBeenCalled();
    expect(asked.filter(([path]) => path === "/api/health").length).toBeLessThan(310); // one that asks for all, and none beside it
  });

  it("and a sentence is on its way only once", async () => {
    root.dataset.typed = "A hook";
    const { sent } = there({ words: "A hook" });
    render(<App />);
    await later(30_000);
    wakes();
    await later(10_000);
    expect(reload).not.toHaveBeenCalled();
    expect(sent()).toHaveLength(1);
  });
});

describe("a sentence from the home page", () => {
  it("stands in the chat with the first picture, and is sent once", async () => {
    root.dataset.typed = "A hook\n12 cm wide";
    window.localStorage.setItem("open-maker.design", "the-last-one");
    const { asked, sent } = there({ words: "A hook\n12 cm wide" });
    render(<App />);
    expect(document.querySelector(".chat .you")).toHaveTextContent("A hook 12 cm wide");
    expect(screen.queryByRole("heading", { name: "What should we make?" })).toBeNull();
    wakes();
    await later(1500);
    expect(sent()).toEqual([{ message: "A hook\n12 cm wide" }]);
    expect(asked.filter(([path]) => path === "/-/typed")).toHaveLength(1);
    expect(asked.some(([path]) => path.includes("the-last-one"))).toBe(false);
    expect(document.querySelectorAll(".chat .you")).toHaveLength(1);
  });

  it("is left alone when another tab was quicker", async () => {
    root.dataset.typed = "A hook";
    const { sent } = there({ words: null });
    render(<App />);
    await later(100);
    expect(screen.getByRole("heading", { name: "What should we make?" })).toBeInTheDocument();
    wakes();
    await later(1000);
    expect(sent()).toEqual([]);
  });
});

describe("the design of the last time", () => {
  it("opens without the start page before it, and hears what was written meanwhile", async () => {
    window.localStorage.setItem("open-maker.design", "the-last-one");
    const { sent } = there();
    render(<App />);
    expect(screen.queryByRole("heading", { name: "What should we make?" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Rounder edges" })).toBeNull(); // there is nothing yet that could get them
    expect(document.querySelector(".chat .doing")).toHaveTextContent("Getting ready");
    await user.type(box(), "Make it red{Enter}");
    expect(screen.getByText("Make it red")).toBeInTheDocument();
    wakes();
    await later(2000);
    expect(screen.getByText("Make a boat")).toBeInTheDocument();
    expect(sent()).toEqual([{ message: "Make it red", design: "the-last-one" }]);
  });
});

describe("each design has an address of its own, where whoever gives the page says so", () => {
  const at = () => window.location.pathname;
  const starts = () => screen.queryByRole("heading", { name: "What should we make?" });
  beforeEach(() => {
    vi.stubGlobal("location", real);
    root.dataset.page = "/build";
  });
  afterEach(() => {
    delete root.dataset.page;
    window.history.replaceState(null, "", "/");
  });

  it("opens the one in the address, also when another one was open last", async () => {
    window.history.replaceState(null, "", "/build/the-last-one");
    window.localStorage.setItem("open-maker.design", "another-one");
    const { asked } = there();
    render(<App />);
    expect(starts()).toBeNull();
    wakes();
    await later(2000);
    expect(screen.getByText("Make a boat")).toBeInTheDocument();
    expect(at()).toBe("/build/the-last-one");
    expect(asked.some(([path]) => path.includes("another-one"))).toBe(false);
  });

  it("begins with the start page without one, and goes back and forth", async () => {
    window.history.replaceState(null, "", "/build");
    window.localStorage.setItem("open-maker.design", "the-last-one");
    there();
    wakes();
    render(<App />);
    await later(1000);
    expect(starts()).toBeInTheDocument();
    await user.type(box(), "Make a boat{Enter}");
    await later(1500);
    expect(at()).toBe(`/build/${design.id}`);
    await act(async () => { window.history.replaceState(null, "", "/build"); window.dispatchEvent(new PopStateEvent("popstate")); });
    await later(500);
    expect(starts()).toBeInTheDocument();
    await act(async () => { window.history.replaceState(null, "", "/build/the-last-one"); window.dispatchEvent(new PopStateEvent("popstate")); });
    await later(1000);
    expect(starts()).toBeNull();
    expect(at()).toBe("/build/the-last-one");
  });

  it("goes to the start page when the design isn't there, and forgets that address", async () => {
    window.history.replaceState(null, "", "/build/somebody-elses");
    const { asked } = there();
    const fetches = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => (path.includes("somebody-elses") ? Promise.resolve(new Response(JSON.stringify({ ok: false, error: { code: "not_found", message: "x" } }), { status: 404 })) : fetches(path, how))));
    render(<App />);
    wakes();
    await later(2000);
    expect(starts()).toBeInTheDocument();
    expect(at()).toBe("/build");
    expect(asked.length).toBeGreaterThan(0);
  });

  it("changes no address in the app", async () => {
    delete root.dataset.page;
    window.history.replaceState(null, "", "/");
    window.localStorage.setItem("open-maker.design", "the-last-one");
    there();
    render(<App />);
    wakes();
    await later(2000);
    expect(screen.getByText("Make a boat")).toBeInTheDocument();
    expect(at()).toBe("/");
  });
});

describe("when there is no room, or something goes wrong", () => {
  it("says one's place in the line, asks again by itself, and names the free app", async () => {
    const { sent } = there({ until: [{ code: "full", place: 3 }, { code: "full", place: 1 }] });
    render(<App />);
    await user.type(box(), "A hook{Enter}");
    await later(100);
    expect(document.querySelector(".chat .used-up")).toHaveTextContent("A lot of people are designing right now. You’re number 3 in line, and it starts automatically.");
    expect(screen.getByRole("link", { name: "Get the free app" })).toHaveAttribute("href", "https://open-maker.app/home");
    expect(document.querySelector(".chat .doing")).toHaveTextContent("Waiting in line");
    await later(8100);
    expect(document.querySelector(".chat .used-up")).toHaveTextContent("You’re next in line");
    wakes();
    await later(9000);
    expect(sent()).toEqual([{ message: "A hook" }]);
    expect(document.querySelector(".chat .used-up")).toBeNull();
  });

  it("says it in one sentence when it doesn't start, and tries again when somebody presses", async () => {
    const { sent, api } = there({ until: [{ code: "failed" }] });
    render(<App />);
    await user.type(box(), "A hook{Enter}");
    await later(200);
    expect(screen.getByRole("alert")).toHaveTextContent("Open Maker couldn’t start. Try again");
    const before = api();
    await later(20_000);
    expect(api()).toBe(before); // nobody asks behind one's back
    wakes();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await later(1000);
    expect(sent()).toEqual([{ message: "A hook" }]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("comes anew when Open Maker has become another one meanwhile", async () => {
    there({ version: "v2" });
    render(<App />);
    wakes();
    await later(1000);
    expect(reload).toHaveBeenCalled();
  });
});

describe("the look before the first picture", () => {
  const begins = (dark: boolean) => {
    vi.stubGlobal("matchMedia", () => ({ matches: dark, addEventListener: vi.fn() }));
    new Function(first)();
    return root.dataset.look;
  };

  it("is light on a server until somebody chooses, whatever the computer says", () => {
    expect(begins(true)).toBe("light");
    window.localStorage.setItem("open-maker.look", "auto");
    expect(begins(true)).toBe("dark");
    window.localStorage.clear();
    delete root.dataset.hosted;
    expect(begins(true)).toBe("dark"); // on one's own computer it is as the computer has it
  });

  it("is the one that somebody chose before, also in another browser", () => {
    root.dataset.kept = JSON.stringify({ "open-maker.look": "dark", "open-maker.theme-first": JSON.stringify({ dark: { "--ground": "#112233" } }), "open-maker.design": "x" });
    expect(begins(false)).toBe("dark");
    expect(root.style.getPropertyValue("--ground")).toBe("#112233");
    expect(window.localStorage.getItem("open-maker.design")).toBeNull(); // only looks are taken from there
    root.style.removeProperty("--ground");
  });

  it("is told to the server when somebody chooses one", async () => {
    const { asked } = there();
    const { chooseLook } = await import("./start/look");
    act(() => chooseLook("dark"));
    await later(500);
    expect(asked.filter(([path]) => path === "/-/look").map(([, body]) => JSON.parse(body ?? "{}") as object)).toEqual([{ "open-maker.look": "dark" }]);
  });
});
