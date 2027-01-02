import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AboutAI, Health } from "./api/types";
import { api } from "./api/client";
import { App } from "./App";
import { Box } from "./components/Box";
import { Start } from "./components/Start";
import { below } from "./lib/below";
import { setHosted } from "./lib/hosted";
import { forgetMe } from "./lib/me";
import { AccountRow } from "./shell/Account";
import { IncludedAI } from "./shell/Hosted";
import { Settings } from "./shell/Settings";
import { Sidebar } from "./shell/Sidebar";
import { FOLDERS } from "./test/folders";

vi.mock("./viewer/Stage", () => ({ Stage: () => null })); // jsdom has no WebGL

/** Open Maker on a server: `open_maker/hosted.py` says so in `/api/health`, and the page speaks and looks accordingly. */
const OF_A_COMPUTER = /this computer|your computer|Finder|Explorer|Terminal|Updates|Another agent|website/i;
const model = (id: string, name: string) => ({ id, name, about: "", older: false, thinking: ["low", "medium", "high"] });
const ai: AboutAI = { included: true, id: "api-key", name: "Open Maker", chosen: true, state: "ready", says: "It is included.", model: "", thinking: "medium", models: [model("", "Claude One"), model("one", "Claude One")] };
const theirs: AboutAI = { ...ai, included: false, name: "Your own API key", can_forget: true, get: "https://example.com/keys" };
const health = {
  hosted: true, own_key: false, account: { out: "/design/-/you" }, left: { share: 0.62, pots: [{ name: "Claude", left: 62, of: 100 }], over: [] }, ais: [ai], facings: {}, version: "0.1.6", source: "https://example.com/code", draws: true, why_not: null, designs_folder: "", knows: "", knows_chars: 2000, message_chars: 4000,
  designs: { folder: "", there: true, count: 0, moving: null, note: null }, takes: { files: 8, bytes: {}, kinds: {}, folder: false }, print_page: null, examples: [], examples_state: "missing", examples_on: true,
  update: { possible: false, on: true, version: null, what: [], passed: null, looked: null, looking: false, state: "", says: "" },
} as Health;
const does = { look: vi.fn(() => Promise.resolve()), change: vi.fn(() => Promise.resolve()), test: vi.fn(() => Promise.resolve()) };
const box = (more: Partial<Health> = {}, onSend = vi.fn(() => Promise.resolve(true)), onSettings = vi.fn(), large = false) => {
  render(<Box large={large} health={{ ...health, ...more }} does={does} working={false} placeholder="Say it" spot={null} onSpot={vi.fn()} onSettings={onSettings} onSend={onSend} onStop={vi.fn()} />);
  return { onSend, onSettings };
};
beforeEach(() => {
  vi.clearAllMocks();
  window.localStorage.clear();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); // jsdom has none
  setHosted(true);
});
afterEach(() => {
  act(() => setHosted(false));
  delete document.documentElement.dataset.below;
  vi.unstubAllGlobals();
});

describe("Your AI, where it is included", () => {
  it("says what is left of each kind, where there are several", () => {
    render(<IncludedAI health={{ ...health, left: { share: 1, pots: [{ name: "Claude", left: 0, of: 50 }, { name: "Other models", left: 70, of: 70 }, { name: "Any model", left: 1234, of: 5000 }], over: ["one"] } }} does={does} onChanged={vi.fn()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Your credits75% used1,234 of 5,000 leftFree credits70 credits left");
  });

  it("offers nothing else, unless the server allows a key of one's own", () => {
    const { container, rerender } = render(<IncludedAI health={health} does={does} onChanged={vi.fn()} />);
    expect(container).toHaveTextContent("Free credits62 credits left");
    expect(screen.queryAllByRole("button")).toEqual([]);
    rerender(<IncludedAI health={{ ...health, own_key: true, left: undefined }} does={does} onChanged={vi.fn()} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(container).not.toHaveTextContent("62 of 100");
  });

  it("takes a key, tries it, and gives it back", async () => {
    const onChanged = vi.fn();
    const { rerender } = render(<IncludedAI health={{ ...health, own_key: true }} does={does} onChanged={onChanged} />);
    await userEvent.click(screen.getByRole("button", { name: "Add a key" }));
    await userEvent.type(screen.getByLabelText("Key from Anthropic"), "sk-ant-mine{Enter}");
    await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
    expect(does.change).toHaveBeenCalledWith({ api_key: "sk-ant-mine" });
    expect(does.test).toHaveBeenCalledWith("api-key");
    rerender(<IncludedAI health={{ ...health, own_key: true, ais: [theirs] }} does={does} onChanged={onChanged} />);
    expect(screen.queryByText(/62 of 100/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(does.change).toHaveBeenLastCalledWith({ api_key: "" });
  });
});

describe("the web", () => {
  const settings = (its: Partial<Health>, onChanged = vi.fn()) => (
    <>
      <IncludedAI health={{ ...health, ...its }} does={does} onChanged={onChanged} />
      <Settings health={{ ...health, ...its }} section="leaves" onSection={vi.fn()} ai={null} onChanged={vi.fn()} onFolder={vi.fn()} onClose={vi.fn()} />
    </>
  );

  it("isn't spoken of where the server lets no AI search", () => {
    const { container } = render(settings({ ais: [{ ...ai, looks_up: true }] }));
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(container).not.toHaveTextContent(/the web|search/i);
  });

  it("has its switch where the server does", async () => {
    const [looksUp, onChanged] = [vi.spyOn(api, "looksUp").mockResolvedValue({ on: false }), vi.fn()];
    const { container, rerender } = render(settings({ looks_up: true, ais: [{ ...ai, looks_up: true }] }, onChanged));
    expect(screen.getByRole("checkbox", { name: /Let it look things up on the web/ })).toBeChecked();
    expect(container).not.toHaveTextContent(/US cent|bills you/); // it is included
    await userEvent.click(screen.getByRole("checkbox"));
    expect(looksUp).toHaveBeenCalledExactlyOnceWith(false);
    await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
    rerender(settings({ looks_up: false }));
    expect(screen.getByText("Nothing. It’s switched off under Usage.")).toBeVisible();
    rerender(settings({ looks_up: true }));
    expect(screen.getByText(/This model can’t search the web right now/, { selector: ".hint" })).toBeVisible(); // the server says that it does, and has just refused
    rerender(settings({ looks_up: true, own_key: true, ais: [{ ...theirs, looks_up: true }] }));
    expect(screen.getAllByText(/bills you one US cent for each/)).toHaveLength(2);
  });
});

describe("the settings", () => {
  const show = (section: "ai" | "leaves", its: Health) => render(<Settings health={its} section={section} onSection={vi.fn()} ai={null} onChanged={vi.fn()} onFolder={vi.fn()} onClose={vi.fn()} />);

  it("have no part about a computer of one's own", () => {
    show("leaves", health);
    expect(within(screen.getByRole("navigation")).getAllByRole("button").map((one) => one.textContent?.trim())).toEqual(["Usage", "My workshop", "Themes", "Notifications", "Keyboard", "Storage", "About"]);
    expect(screen.getByRole("heading", { level: 1, name: "Storage" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Account" })).toHaveAttribute("href", "/design/-/you");
  });

  it("are as they were everywhere else", () => {
    show("leaves", { ...health, hosted: undefined, account: undefined });
    expect(within(screen.getByRole("navigation")).getAllByRole("button")).toHaveLength(10);
    expect(screen.getByRole("heading", { level: 1, name: "What leaves this computer" })).toBeInTheDocument();
  });
});

describe("the account", () => {
  const calls: { path: string; init?: RequestInit }[] = [];
  const goes = vi.fn();
  const ANAYA = { address: "anaya@example.com", name: "Anaya Rao", called: "Anaya", picture: "", plan: "", sells: true, again: "" };
  let me: object = ANAYA;
  const says = (data: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify({ ok: status === 200, data }), { status }));
  beforeEach(() => {
    calls.length = 0;
    me = { ...ANAYA, credits: [{ name: "Claude", left: 34, of: 50, until: Date.parse("2027-01-06T12:00:00Z") / 1000, free: true }] };
    vi.setSystemTime(new Date("2026-12-25T18:00:00Z"));
    forgetMe();
    document.documentElement.dataset.me = "/-/me";
    vi.stubGlobal("location", { assign: goes });
    vi.stubGlobal("fetch", vi.fn((path: string, init?: RequestInit) => {
      calls.push({ path, ...(init ? { init } : {}) });
      return path === "/-/me" ? says(me) : says({ step: "out" });
    }));
  });
  afterEach(() => {
    delete document.documentElement.dataset.me;
    forgetMe();
  });
  const its = { ...health, account: { out: "/account" }, left: { share: 0.5, pots: [{ name: "Claude", left: 34, of: 50 }], over: [] } };
  const row = (health_ = its) => {
    const [onSettings, onGone] = [vi.fn(), vi.fn()];
    render(<AccountRow health={health_} onSettings={onSettings} onGone={onGone} />);
    return { onSettings, onGone };
  };
  const there = () => screen.findByText("Anaya").then(() => screen.getByRole("button", { name: "Your account" }));

  it("stands at the end of the list, and all that one does with it goes upwards from there", async () => {
    const { onSettings, onGone } = row();
    const sign = await there();
    expect(sign).toHaveTextContent("A Anaya · Free");
    expect(screen.queryByRole("img", { name: "34 credits left" })).toBeNull();
    expect(calls.map(({ path }) => path)).toEqual(["/-/me"]); // whoever gives the page is asked, and not the Open Maker behind it
    await userEvent.click(sign);
    expect(screen.getByRole("group", { name: "Your account" })).toHaveTextContent("anaya@example.com Settings Account Usage34 credits left Help Send feedback Get the appMac, Windows and Linux Log out");
    expect(screen.getByRole("link", { name: "Account" })).toHaveAttribute("href", "/account");
    const download = screen.getByRole("link", { name: /Get the app.*Mac, Windows and Linux/ });
    expect(download).toHaveAttribute("href", "https://open-maker.app/home");
    expect(within(download).getByText("Get the app").closest(".two-lines")).toContainElement(within(download).getByText("Mac, Windows and Linux"));
    expect(screen.queryByRole("link", { name: "Buy credits" })).toBeNull();
    expect(screen.getByRole("link", { name: "Upgrade" })).toHaveAttribute("href", "/pricing");
    await userEvent.click(screen.getByRole("button", { name: /Usage/ }));
    expect(onSettings).toHaveBeenCalledWith("ai");
    expect(onGone).toHaveBeenCalledOnce();
    await userEvent.click(sign);
    await userEvent.click(screen.getByRole("button", { name: "Log out" }));
    expect(calls.at(-1)?.path).toBe("/account/sign-out");
    expect(calls.at(-1)?.init).toMatchObject({ method: "POST", headers: { "X-Open-Maker": "page" }, body: "" });
    await waitFor(() => expect(goes).toHaveBeenCalledWith("/"));
  });

  it("leads with Upgrade plan in empty chat and keeps both pricing links outside the design", async () => {
    box({ left: { share: 0 } });
    const chat = within(screen.getByRole("status"));
    const upgrade = await chat.findByRole("link", { name: "Upgrade plan" });
    const buy = chat.getByRole("link", { name: "Buy credits" });
    expect(chat.getAllByRole("link")).toEqual([upgrade, buy]);
    const field = screen.getByRole("textbox");
    expect(buy.compareDocumentPosition(field) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(field.compareDocumentPosition(screen.getByRole("link", { name: "Get the free app" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(upgrade).toHaveClass("strong");
    expect(buy).not.toHaveClass("strong");
    for (const link of [upgrade, buy]) {
      expect(link).toHaveAttribute("href", "/pricing");
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
    }
  });

  it("offers credit packs as the primary action on the largest plan", async () => {
    me = { ...ANAYA, plan: "Pro", largest: true };
    box({ left: { share: 0 } });
    expect(await screen.findByRole("link", { name: "Buy credits" })).toHaveClass("strong");
    expect(screen.queryByRole("link", { name: "Upgrade plan" })).toBeNull();
  });

  it("keeps the free option when the account cannot buy", async () => {
    me = { ...ANAYA, sells: false };
    box({ left: { share: 0 } });
    await act(async () => {});
    expect(calls.map(({ path }) => path)).toEqual(["/-/me"]);
    expect(screen.getAllByRole("link").map((link) => link.textContent)).toEqual(["Get the free app"]);
  });

  it("whoever has a plan sees its name, and only the largest one has nothing to upgrade to", async () => {
    me = { ...me, plan: "Plus", picture: "/account/picture", credits: [{ name: "Monthly plan", left: 41, of: 60, until: 1, free: false }] };
    row();
    const sign = await there();
    expect(sign).toHaveTextContent("Anaya · Plus");
    expect(sign.querySelector("img")).toHaveAttribute("src", "/account/picture");
    await userEvent.click(sign);
    expect(screen.getByRole("link", { name: "Upgrade" })).toHaveAttribute("href", "/pricing");
  });

  it("the largest plan is there to manage", async () => {
    me = { ...me, plan: "Plus", largest: true, credits: [{ name: "Monthly plan", left: 41, of: 60, until: 1, free: false }] };
    row();
    await userEvent.click(await there());
    expect(screen.getByRole("link", { name: "Manage plan" })).toHaveAttribute("href", "/account/billing");
    expect(screen.queryByText(/Upgrade/)).toBeNull();
  });

  it("help has three ways, and one of them is an email", async () => {
    row();
    await userEvent.click(await there());
    await userEvent.click(screen.getByRole("button", { name: "Help" }));
    expect(["Guide", "Questions", "Contact us"].map((name) => screen.getByRole("link", { name }).getAttribute("href"))).toEqual([expect.stringContaining("github.com"), expect.stringContaining("/issues"), "mailto:hello@afterlight.engineering"]);
  });

  it("the settings have no account of their own, and usage in the place of an AI of one's own", async () => {
    const change = vi.fn(() => Promise.resolve());
    const models = [{ id: "auto", name: "Auto", about: "Chooses the best model for each design · about 2 to 9 credits", older: false, thinking: [], takes: 9 }, { id: "two", name: "Claude Two", maker: "Anthropic", about: "x", good_for: "Best for ideas.", older: false, thinking: [], takes: 9 }, { id: "juno", name: "Juno", maker: "Sample", about: "x", good_for: "Playful.", sign: "Open", older: false, thinking: [], takes: 8 }];
    const its_ = { ...its, ais: [{ ...ai, model: "auto", models }], left: { ...its.left, away: { juno: "back tomorrow" } } };
    render(<Settings health={its_} section="ai" onSection={vi.fn()} ai={<IncludedAI health={its_} does={{ change } as never} onChanged={vi.fn()} />} onChanged={vi.fn()} onFolder={vi.fn()} onClose={vi.fn()} />);
    const names = within(screen.getByRole("navigation")).getAllByRole("button").map((one) => one.textContent);
    expect(names[0]?.trim()).toBe("Usage");
    expect(names.join()).not.toMatch(/Account|Your AI/);
    expect(await screen.findByText("Until 6 January")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Free credits34 credits leftUntil 6 January");
    expect(screen.getByRole("link", { name: "Billing" })).toHaveAttribute("href", "/account/billing");
    expect(screen.getByText("What does a design take?").nextElementSibling).toHaveTextContent("Claude Twoabout 9 creditsJunoabout 8 credits");
    expect(screen.queryByRole("button", { name: /Claude Two|Juno|Auto/ })).toBeNull(); // which one draws is chosen beside the box, and not twice
  });

  it("says so when it didn't work, and stays", async () => {
    goes.mockClear();
    row();
    const sign = await there();
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("offline"))));
    await userEvent.click(sign);
    await userEvent.click(screen.getByRole("button", { name: "Log out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong");
    expect(goes).not.toHaveBeenCalled();
  });

  const list = { shell: { folded: false, over: false, onFold: vi.fn() }, place: "make" as const, designs: [], folders: FOLDERS, does: {} as never, open: null, onNew: vi.fn(), onOpen: vi.fn(), onGo: vi.fn(), onSettings: vi.fn() };
  const end = () => [...document.querySelectorAll(".end button, .end a")].map((one) => one.className);

  it("keeps sign-in below Settings in the account area, only on a signed-out local app", () => {
    const local = { ...health, hosted: undefined, account: undefined };
    const { rerender } = render(<Sidebar {...list} health={local} />);
    const button = screen.getByRole("button", { name: "Sign in for credits" });
    expect(button.closest(".end")?.lastElementChild).toBe(button);
    expect(button.previousElementSibling).toHaveTextContent("Settings");
    rerender(<Sidebar {...list} health={{ ...local, hosted: true }} />);
    expect(screen.queryByRole("button", { name: "Sign in for credits" })).toBeNull();
    rerender(<Sidebar {...list} health={{ ...local, account: { out: "https://open-maker.app/account" } }} />);
    expect(screen.queryByRole("button", { name: "Sign in for credits" })).toBeNull();
  });

  it("has its place from the first moment, and nothing else stands there until the answer comes", async () => {
    render(<Sidebar {...list} health={its} />);
    expect(end()).toEqual(["me-row"]);
    expect(screen.getByRole("button", { name: "Your account" })).toBeDisabled();
    expect(await screen.findByText("Anaya")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upgrade" })).toHaveAttribute("href", "/pricing");
    expect(end()).toEqual(["me-row", "me-up"]);
    expect(document.querySelector(".end")).not.toHaveTextContent(/credits left|Buy credits/);
    expect(document.querySelector(".places")).not.toHaveTextContent(/Upgrade|Buy credits/);
    expect(screen.queryByRole("button", { name: "Settings" })).toBeNull();
  });

  it("keeps billing beside the account and out of the center while credits remain", async () => {
    render(<Sidebar {...list} health={its} />);
    box({}, undefined, undefined, true);
    await there();
    const link = screen.getByRole("link", { name: "Upgrade" });
    expect(link.parentElement).toBe(screen.getByRole("button", { name: "Your account" }).parentElement);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByRole("link", { name: "Buy credits" })).toBeNull();
    expect(document.querySelector(".box")).not.toHaveTextContent(/credits left|Upgrade plan|Buy credits/);
  });

  it("is there at once when the page brings it along, and nobody is asked", () => {
    document.documentElement.dataset.who = JSON.stringify(me);
    forgetMe();
    render(<Sidebar {...list} health={{ ...its, left: undefined }} />);
    expect(screen.getByRole("button", { name: "Your account" })).toHaveTextContent("Anaya · Free");
    expect(screen.queryByRole("img", { name: "34 credits left" })).toBeNull();
    expect(calls).toEqual([]);
    delete document.documentElement.dataset.who;
  });

  it("when nobody can say who it is, the settings are there all the same", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("offline"))));
    render(<Sidebar {...list} health={its} />);
    expect(await screen.findByRole("button", { name: "Settings" })).toBeInTheDocument();
  });

  it("isn't there where nobody can be asked: the list leads to its page then", () => {
    delete document.documentElement.dataset.me;
    row();
    expect(screen.queryByRole("button")).toBeNull();
    expect(calls).toEqual([]);
  });
});

describe("the box", () => {
  it("has no choice of an AI, and of a model only when there are several", () => {
    box();
    expect(screen.queryByRole("button", { name: /Your AI/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /The model/ })).toBeNull();
    expect(screen.getByRole("button", { name: /Thinking/ })).toHaveTextContent("medium");
  });

  it("offers the models when there are several, in the place of Your AI, and thinking beside it", async () => {
    box({ ais: [{ ...ai, model: "one", models: [...ai.models!, model("two", "Claude Two")] }] });
    expect(screen.queryByRole("button", { name: /The model/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Thinking" })).toHaveTextContent("medium");
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    expect(does.look).toHaveBeenCalledOnce(); // and what is left is asked anew
    expect(screen.getByRole("button", { name: /Claude One/, pressed: true })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Claude Two/ }));
    expect(does.change).toHaveBeenCalledWith({ id: "api-key", model: "two" });
  });

  const several = [{ ...ai, model: "one", models: [...ai.models!, { ...model("three", "Brio"), maker: "Example", about: "Quick" }, { ...model("two", "Claude Two"), maker: "Anthropic" }] }];
  const pots = (claude: number, others: number, over: string[]) => ({ share: Math.max(claude, others), pots: [{ name: "Claude", left: Math.ceil(50 * claude), of: 50 }, { name: "Other models", left: 70 * others, of: 70 }], over });

  it("says who made each, a few words about it, and what is left of each kind", async () => {
    box({ ais: several, left: pots(0.62, 1, []) });
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    const list = screen.getByRole("group", { name: "Your AI" });
    expect(within(list).getAllByRole("button").map((one) => one.textContent)).toEqual(["Claude One", "Brio ExampleQuick", "Claude Two Anthropic"]);
    expect(list).toHaveTextContent("Free credits101 credits left");
    expect(list).not.toHaveTextContent(/Upgrade plan|Buy credits/);
  });

  it("marks paid models separately from models that ran out of credits", async () => {
    box({ ais: several, left: { ...pots(0, 1, ["one", "two"]), paid: ["two"] } });
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    const paid = screen.getByRole("button", { name: /Claude Two.*Paid/ });
    expect(paid).toBeDisabled();
    expect(within(paid).getByText("Paid")).toBeVisible();
    expect(screen.getByRole("button", { name: /Claude One/ })).toHaveTextContent("No credits left");
    expect(screen.getByRole("button", { name: /Brio/ })).toBeEnabled();
  });

  it("shows who answers when there is too little left for the chosen one", async () => {
    box({ ais: several, left: pots(0.04, 0.5, ["one", "two"]) });
    expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent("Brio");
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    expect(screen.getByRole("button", { name: /Claude One/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Claude One/ })).toHaveTextContent("No credits left");
    expect(screen.getByRole("button", { name: /Brio/, pressed: true })).toBeEnabled();
    expect(screen.getByRole("group", { name: "Your AI" })).toHaveTextContent("Free credits37 credits left");
  });

  const withAuto = (model: string) => [{ ...ai, model, models: [{ ...ai.models![0]!, name: "Auto" }, { ...ai.models![1]!, id: "auto", name: "Auto", about: "Picks one" }, { ...several[0]!.models[2]!, good_for: "quick, good for exact sizes." }, several[0]!.models[3]!] }];

  it("begins with Auto, and says what a model is good for only to whoever has chosen it", async () => {
    box({ ais: withAuto("auto"), left: pots(1, 1, []) }, undefined, undefined, true);
    expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent("Auto");
    expect(screen.queryByText(/good for/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    expect(screen.getByRole("button", { name: /Auto.*Picks one/, pressed: true })).toBeInTheDocument();
    cleanup();
    box({ ais: withAuto("three"), left: pots(1, 1, []) }, undefined, undefined, true);
    expect(screen.getAllByText("Brio: quick, good for exact sizes.")).toHaveLength(1);
    cleanup();
    box({ ais: withAuto("two"), left: pots(0, 1, ["two"]) }, undefined, undefined, true); // nothing is left for the chosen one: the next best goes on, and not Auto
    expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent("Brio");
    cleanup();
    box({ ais: withAuto("auto"), left: pots(0, 1, ["two"]) }, undefined, undefined, true);
    expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent("Auto");
  });

  it("keeps a model that nobody can use in the list, says when it's back, and goes on with Auto", async () => {
    const auto = withAuto("two");
    box({ ais: auto, left: { ...pots(1, 1, []), away: { two: "back tomorrow", three: "" } } }, undefined, undefined, true);
    expect(screen.getByRole("button", { name: "Your AI" })).toHaveTextContent("Auto");
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    expect(screen.getByRole("button", { name: /Claude Two/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Claude Two/ })).toHaveTextContent("Unavailable right now, back tomorrow");
    expect(screen.getByRole("button", { name: /Brio/ })).toHaveTextContent(/Unavailable right now$/);
    expect(screen.getByRole("group", { name: "Your AI" })).toHaveTextContent("Free credits120 credits left"); // nobody loses theirs by it
  });

  it("says before one sends that this may take the last credits, and only then", async () => {
    const takes = (model: string) => [{ ...ai, model, models: several[0]!.models.map((one) => ({ ...one, takes: 15, pot: one.id === "three" ? "Other models" : "Claude" })) }];
    const last = /This may use your last 10 credits. It will be finished in any case./;
    box({ ais: takes("two"), left: pots(0.2, 1, []) });
    expect(screen.queryByText(last)).toBeNull();
    await userEvent.type(screen.getByRole("textbox"), "A tray");
    expect(screen.getByText(last)).toBeVisible();
    cleanup();
    box({ ais: takes("three"), left: pots(0.2, 1, []) });
    await userEvent.type(screen.getByRole("textbox"), "A tray");
    expect(screen.queryByText(last)).toBeNull(); // the others have enough
    cleanup();
    box({ ais: takes("two"), left: { ...pots(0.2, 1, []), pots: [{ name: "Claude", left: 10, of: 50 }, { name: "Any model", left: 50, of: 50 }] } });
    await userEvent.type(screen.getByRole("textbox"), "A tray");
    expect(screen.queryByText(last)).toBeNull(); // and what is bought counts, too
  });

  it("offers a key of one's own its models as the app does", () => {
    box({ ais: [{ ...theirs, models: several[0]!.models }] });
    expect(screen.getByRole("button", { name: /The model/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Your AI" })).toBeNull();
  });

  it("keeps the words when the free use is up, and says how one goes on", async () => {
    const { onSend } = box({ left: { share: 0 } }, vi.fn(() => Promise.resolve(false)));
    await userEvent.type(screen.getByRole("textbox"), "A tray{Enter}");
    expect(onSend).toHaveBeenCalledOnce();
    await waitFor(() => expect(screen.getByRole("textbox")).toHaveValue("A tray"));
    expect(screen.getByRole("status")).toHaveTextContent("You’ve used all of your credits. Your text stays here.");
    expect(screen.getByRole("link", { name: "Get the free app" })).toHaveAttribute("href", "https://open-maker.app/home");
    expect(screen.queryByRole("button", { name: "Use your own API key" })).toBeNull();
  });

  it("says on a full day that it is full, and not that somebody has used up theirs", () => {
    box({ left: { share: 0, full: "So many people have designed here today that it’s full. It goes on tomorrow." } });
    expect(screen.getByRole("status")).toHaveTextContent("So many people have designed here today that it’s full. It goes on tomorrow. Your text stays here.");
    expect(screen.queryByText(/used up/)).toBeNull();
  });

  it("leads to a key of one's own where that is allowed", async () => {
    const { onSettings } = box({ left: { share: 0 }, own_key: true });
    await userEvent.click(screen.getByRole("button", { name: "Use your own API key" }));
    expect(onSettings).toHaveBeenCalledOnce();
  });
});

it("the start page says nothing of an AI, a website or being online, also with an empty shelf", () => {
  const { container } = render(<Start health={health} does={does} onExample={vi.fn()} onMore={vi.fn()} onSettings={vi.fn()} onSend={vi.fn()} />);
  expect(container.querySelectorAll(".quiet")).toHaveLength(0);
  expect(container).not.toHaveTextContent(/online|AI of yours/);
});

it("the list ends with the account, in the same tab, and without one it isn't there", () => {
  const list = { shell: { folded: false, over: false, onFold: vi.fn() }, place: "make" as const, designs: [], folders: FOLDERS, does: {} as never, open: null, onNew: vi.fn(), onOpen: vi.fn(), onGo: vi.fn(), onSettings: vi.fn() };
  const { rerender } = render(<Sidebar {...list} health={health} />);
  const account = screen.getByRole("link", { name: "Account" });
  expect(account).toHaveAttribute("href", "/design/-/you");
  expect(account).not.toHaveAttribute("target");
  rerender(<Sidebar {...list} health={{ ...health, account: undefined }} />);
  expect(screen.queryByRole("link", { name: "Account" })).toBeNull();
});

describe("the whole window", () => {
  const answer = (data: unknown) => Promise.resolve(new Response(JSON.stringify({ ok: true, data })));
  const plugin = { name: "screws", title: "Screws", kind: "make", description: "Sizes.", note: "", version: "1", by: "Ana", license: "MIT", from: "https://github.com/a/b", link: "https://github.com/a/b", commit: "", listed: true, built_in: false, from_the_start: false, comes_along: false, installed: true, on: true, newer: true, sign: "", tried: "", says: "", wish: "", stars: null, needs: [], when: [], needs_a_computer: false, teaches: "", pages: ["SKILL.md"], words: 10, programs: [{ name: "p", starts: "p" }], programs_allowed: false, job: null };

  it("speaks of no computer, asks below its address, and offers no plugin that isn't there", async () => {
    document.documentElement.dataset.below = "/design";
    vi.stubGlobal("innerWidth", 1440); // or the list is folded away
    const asked: string[] = [];
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      asked.push(path);
      if (path.endsWith("/health")) return answer(health);
      if (path.endsWith("/ai/look")) return answer({ ais: health.ais });
      if (path.endsWith("/plugins")) return answer({ plugins: [plugin, { ...plugin, name: "away", title: "Away", installed: false }] });
      return answer({ designs: [], roots: [{ id: "first", name: "Open Maker", shown: "/data", there: true }], deleted_ones: 0, reading: false, folders: [] });
    }));
    render(<App />);
    await userEvent.click(await screen.findByRole("link", { name: "Account" }).then(() => screen.getByRole("button", { name: "Plugins" })));
    await userEvent.click(await screen.findByRole("button", { name: "Screws" }));
    const all = () => [document.body.textContent, ...[...document.querySelectorAll("*")].flatMap((one) => ["data-hint", "data-more", "aria-label", "placeholder"].map((name) => one.getAttribute(name) ?? ""))].join("\n").replaceAll("Our website, in your browser", "");
    expect(screen.getByRole("dialog")).toHaveTextContent("It also has programs of its own, and those don’t run here.");
    expect(all()).not.toMatch(OF_A_COMPUTER);
    for (const name of ["Remove", "Allow it", "Add one from GitHub", "Update Screws"]) expect(screen.queryByRole("button", { name })).toBeNull();
    expect(screen.queryByText("Away")).toBeNull();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByRole("button", { name: "My projects" }));
    expect(await screen.findByRole("button", { name: "Icons" })).toBeInTheDocument();
    expect(all()).not.toMatch(OF_A_COMPUTER);
    expect(screen.queryByRole("button", { name: "Add folder" })).toBeNull();
    expect(asked.length).toBeGreaterThan(3);
    expect(asked.filter((path) => !path.startsWith("/design/api/"))).toEqual([]);
  });

  it("keeps plugins added by the server under Added when the list refreshes", async () => {
    vi.stubGlobal("innerWidth", 1440);
    const away = { ...plugin, name: "mill", title: "Mill", needs_a_computer: true, installed: false, on: false };
    let available = false;
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      if (path.endsWith("/health")) return answer(health);
      if (path.endsWith("/ai/look")) return answer({ ais: health.ais });
      if (path.endsWith("/plugins")) return answer({ plugins: available ? [plugin, away] : [away] });
      return answer({ designs: [], roots: [{ id: "first", name: "Open Maker", shown: "/data", there: true }], deleted_ones: 0, reading: false, folders: [] });
    }));
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Plugins" }));
    await screen.findByRole("article", { name: "Mill" });
    available = true;
    await act(async () => { window.dispatchEvent(new Event("focus")); });
    const toggle = await screen.findByRole("switch", { name: "Screws" });
    expect(toggle.closest("section")).toHaveAttribute("aria-label", "Added");
    expect(screen.getByRole("article", { name: "Mill" }).closest("section")).toHaveAttribute("aria-label", "In the app");
  });

  it("shows the plugins that need a computer after the others, and each of them only leads to the app", async () => {
    vi.stubGlobal("innerWidth", 1440);
    const away = { ...plugin, name: "mill", title: "Mill", description: "Connects your AI to a mill.", by: "Bo", needs_a_computer: true, installed: false, on: false, newer: false };
    const asked: string[] = [];
    vi.stubGlobal("fetch", vi.fn((path: string) => {
      asked.push(path);
      if (path.endsWith("/health")) return answer(health);
      if (path.endsWith("/ai/look")) return answer({ ais: health.ais });
      if (path.endsWith("/plugins")) return answer({ plugins: [plugin, away] });
      return answer({ designs: [], roots: [{ id: "first", name: "Open Maker", shown: "/data", there: true }], deleted_ones: 0, reading: false, folders: [] });
    }));
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Plugins" }));
    const card = await screen.findByRole("article", { name: "Mill" });
    expect([...document.querySelectorAll(".plugins section")].map((one) => one.getAttribute("aria-label"))).toEqual(["Added", "In the app"]);
    const leads = (where: HTMLElement) => {
      expect(where).toHaveTextContent("Works in the app");
      expect(within(where).getByRole("link", { name: "Get the app for Mill" })).toHaveAttribute("href", "https://open-maker.app/home");
      expect(within(where).getByRole("link", { name: "Get the app for Mill" })).toHaveAttribute("target", "_blank");
      expect(within(where).queryByRole("switch")).toBeNull();
      for (const name of [/^Add/, /^Allow/, "Remove"]) expect(within(where).queryByRole("button", { name })).toBeNull();
    };
    leads(card);
    expect(within(screen.getByRole("article", { name: "Screws" })).getByRole("switch")).toBeChecked();
    await userEvent.click(within(card).getByRole("button", { name: "Mill" }));
    leads(screen.getByRole("dialog"));
    expect(screen.getByRole("dialog")).not.toHaveTextContent("What it may do");
    expect(asked.filter((path) => /plugins\/./.test(path))).toEqual([]);
  });

  it("asks once more before it says that nothing is left, and sends nothing then", async () => {
    const asked: string[] = [];
    const looks: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => {
      if (path.endsWith("/ai/look")) looks.push(how?.body);
      asked.push(path);
      return path.endsWith("/health") ? answer({ ...health, left: { share: 0 } }) : answer({ ais: health.ais, designs: [], roots: [], deleted_ones: 0, reading: false });
    }));
    render(<App />);
    await screen.findByText(/^You’ve used all of your credits/);
    const before = asked.length;
    await userEvent.type(screen.getByRole("textbox", { name: "Your message" }), "A lamp{Enter}");
    await waitFor(() => expect(asked.slice(before)).toEqual(expect.arrayContaining(["/api/ai/look", "/api/health"])));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Your message" })).toHaveValue("A lamp"));
    expect(asked).not.toContain("/api/say");
    expect(looks.at(-1)).toBe(JSON.stringify({ credits: true }));
  });
});

describe("what somebody typed before they signed in", () => {
  const design = { id: "a-hook", title: "A hook", versions: [], made_at: 1, unsaved: {} };
  /** Whoever stands in front gives it once. */
  function there(words: string | null, more: Partial<Health> = {}) {
    const asked: [string, string | undefined][] = [];
    let kept = words;
    vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => {
      asked.push([path, how?.body as string | undefined]);
      const says = (data: unknown) => Promise.resolve(new Response(JSON.stringify({ ok: true, data })));
      if (path === "/-/typed") {
        const gives = kept;
        kept = null;
        return says({ words: gives });
      }
      if (path === "/api/health") return says({ ...health, typed: "/-/typed", ...more });
      if (path === "/api/say") return Promise.resolve(new Response(`event: begun\ndata: ${JSON.stringify({ design })}\n\nevent: over\ndata: ${JSON.stringify({ design, seconds: 1 })}\n\n`, { headers: { "Content-Type": "text/event-stream" } }));
      if (path === "/api/designs/the-last-one") return says({ design: { ...design, id: "the-last-one" }, version: null, talk: [], busy: false, permission: null });
      return says({ ais: health.ais, designs: [], roots: [], deleted_ones: 0, reading: false, files: [] });
    }));
    const sent = () => asked.filter(([path]) => path === "/api/say").map(([, body]) => JSON.parse(body ?? "{}") as object);
    return { asked, sent };
  }

  it("is sent by itself, once, and as a new design", async () => {
    window.localStorage.setItem("open-maker.design", "the-last-one");
    const { asked, sent } = there("A hook for my headphones");
    render(<App />);
    await waitFor(() => expect(sent()).toEqual([{ message: "A hook for my headphones" }]));
    expect(await screen.findByText("A hook for my headphones")).toBeInTheDocument();
    expect(asked.filter(([path]) => path === "/-/typed")).toHaveLength(1);
    expect(asked.some(([path]) => path.includes("the-last-one"))).toBe(false);
    await new Promise((later) => setTimeout(later, 50));
    expect(sent()).toHaveLength(1);
  });

  it("waits in the box when nothing can be made", async () => {
    const { sent } = there("A hook", { left: { share: 0 } });
    render(<App />);
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Your message" })).toHaveValue("A hook"));
    expect(sent()).toEqual([]);
  });

  it("is nothing most of the time, and then the last design opens as ever", async () => {
    window.localStorage.setItem("open-maker.design", "the-last-one");
    const { asked, sent } = there(null);
    render(<App />);
    await waitFor(() => expect(asked.map(([path]) => path)).toContain("/api/designs/the-last-one"));
    expect(sent()).toEqual([]);
  });

  it("is asked for only where somebody stands in front", async () => {
    const { asked, sent } = there("A hook", { typed: undefined });
    render(<App />);
    await waitFor(() => expect(asked.map(([path]) => path)).toContain("/api/designs"));
    expect(asked.map(([path]) => path)).not.toContain("/-/typed");
    expect(sent()).toEqual([]);
  });
});

describe("below another address", () => {
  it("every address of ours goes through one place", () => {
    const sources = import.meta.glob<string>(["./**/*.{ts,tsx}", "!./**/*.test.{ts,tsx}", "!./test/**"], { eager: true, query: "?raw", import: "default" });
    expect(Object.keys(sources).length).toBeGreaterThan(100);
    const bare = Object.entries(sources).flatMap(([file, text]) => [...text.replace(/\/\*[\s\S]*?\*\/|(?<!:)\/\/.*$/gm, "").matchAll(/^(.*?)["'`]\/(?:api\/|assets\/|licences)|(?:src|href)="\//gm)].filter(([, before]) => !/(?:below|ask(?:<.*>)?)\($/.test(before ?? "")).map(([found]) => `${file}: ${found}`));
    expect(bare).toEqual([]);
  });

  it("nothing is different without one", async () => {
    const fetched = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ ok: true, data: { hosted: false } }))));
    vi.stubGlobal("fetch", fetched);
    await api.health();
    document.documentElement.dataset.below = "/design";
    await api.health();
    expect(fetched.mock.calls.map(([path]: unknown[]) => path)).toEqual(["/api/health", "/design/api/health"]);
    expect(below("/")).toBe("/design/");
  });
});
