import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Health } from "./api/types";
import { App } from "./App";
import { Start } from "./components/Start";
import { BEFORE } from "./lib/first";
import { setHosted } from "./lib/hosted";
import { highOf, SMALL } from "./lib/small";

vi.mock("./viewer/Stage", () => ({ Stage: () => null })); // jsdom has no WebGL

/** On a phone a question of the AI has all the room until it is answered. Everywhere else it stands in the chat, above the box. */
const health = { ...BEFORE, version: "0.1.6", left: { share: 1 }, examples: [{ name: "cactus", title: "Cactus", colour: "", pictures: { day: "/d", night: "/n", shade: "/s" } }] } as Health;
const design = { id: "a-hook", title: "A hook", versions: [], made_at: 1, unsaved: {} };
const questions = [{ question: "How wide is it?", unit: "mm", suggestion: "40" }, { question: "Which colour?", suggestion: "Black" }];
const talk = [{ who: "you", text: "A hook" }, { who: "ai", text: "", questions }];
const box = () => screen.queryByRole("textbox", { name: "Your message" });
const chat = () => screen.queryByRole("region", { name: "Chat" });

const phone = (is: boolean) => vi.stubGlobal("matchMedia", (query: string) => ({ matches: is && query.includes("699px"), addEventListener: vi.fn(), removeEventListener: vi.fn() }));
function opens(more: Partial<Health> = {}) {
  const sent: string[] = [];
  vi.stubGlobal("fetch", vi.fn((path: string, how?: RequestInit) => {
    const says = (data: unknown) => Promise.resolve(new Response(JSON.stringify({ ok: true, data })));
    if (path === "/api/health") return says({ ...health, ...more });
    if (path === "/api/say") {
      sent.push((JSON.parse(how?.body as string) as { message: string }).message);
      return new Promise(() => undefined); // the AI is at work
    }
    if (path === "/api/designs/a-hook") return says({ design, version: null, talk, busy: false, permission: null });
    return says({ ais: health.ais, designs: [], roots: [], deleted_ones: 0, reading: false, files: [] });
  }));
  window.localStorage.setItem("open-maker.design", "a-hook");
  render(<App />);
  return sent;
}
beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} }); // jsdom has none
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  act(() => setHosted(false));
  vi.unstubAllGlobals();
});

describe("a question on a phone", () => {
  it("opens the chat by itself, as high as it goes, and nothing else is in the way", async () => {
    phone(true);
    const sent = opens();
    expect(await screen.findByLabelText(/How wide is it/)).toHaveValue("40");
    const sheet = screen.getByRole("region", { name: "Adjust and Chat" });
    expect([sheet.dataset["open"], sheet.style.getPropertyValue("--high")]).toEqual(["chat", `${highOf(0, 0, true)}px`]);
    expect(box()).toBeNull();
    await userEvent.type(screen.getByLabelText(/How wide is it/), "{Enter}"); // "return" goes to the next one, and sends nothing yet
    expect(screen.getByLabelText(/Which colour/)).toHaveFocus();
    expect(sent).toEqual([]);
    await userEvent.keyboard("{Enter}");
    await waitFor(() => expect(sent).toEqual(["How wide is it? 40 mm\nWhich colour? Black"]));
    expect(chat()).toBeNull(); // the design has the room while the AI is at work
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
  });

  it("can be put away and stays away, and leaves the box to whoever wants to write something else", async () => {
    phone(true);
    opens();
    await screen.findByLabelText(/How wide is it/);
    await userEvent.click(screen.getByRole("button", { name: "Put it away" }));
    expect(chat()).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Chat" }));
    await userEvent.click(screen.getByRole("button", { name: "Write something else" }));
    expect(box()).not.toBeNull();
    expect(screen.getByLabelText(/How wide is it/)).toBeInTheDocument();
  });

  it("leaves the box where it says that nothing is left", async () => {
    phone(true);
    opens({ left: { share: 0 } });
    expect(await screen.findByText(/You’ve used all of your credits/)).toBeInTheDocument();
    expect(screen.getByLabelText(/How wide is it/)).toBeInTheDocument();
  });

  it("keeps the field in sight that somebody types in, when the keyboard comes", async () => {
    phone(true);
    const seen = Object.assign(new EventTarget(), { height: 664, scale: 1, offsetTop: 0 });
    vi.stubGlobal("visualViewport", seen);
    opens();
    const field = await screen.findByLabelText(/Which colour/);
    act(() => field.focus());
    await act(() => new Promise((next) => window.requestAnimationFrame(next)));
    vi.mocked(field.closest("label")!.scrollIntoView).mockClear();
    act(() => void seen.dispatchEvent(new Event("resize")));
    await waitFor(() => expect(field.closest("label")!.scrollIntoView).toHaveBeenCalledWith({ block: "nearest" }));
  });

  it("changes nothing on a computer: the box is there, and return sends all answers", async () => {
    phone(false);
    vi.stubGlobal("innerWidth", 1440);
    const sent = opens();
    fireEvent.submit((await screen.findByLabelText(/How wide is it/)).closest("form")!);
    expect(screen.queryByRole("button", { name: "Write something else" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Adjust and Chat" })).toBeNull();
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(box()).not.toBeNull();
  });
});

describe("the line for phones", () => {
  const does = { look: vi.fn(), change: vi.fn(), test: vi.fn() };
  const start = (its: Health) => render(<Start health={its} does={does as never} onExample={vi.fn()} onMore={vi.fn()} onSettings={vi.fn()} onSend={vi.fn()} />);
  const line = () => screen.queryByText("Best on a computer. The phone version is still being worked on.");

  it("stands there until somebody presses its cross, and then never again", async () => {
    phone(true);
    const { unmount } = start(health);
    expect(line()).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(line()).toBeNull();
    unmount();
    start(health);
    expect(line()).toBeNull();
  });

  it("isn't there on a computer, and not in the app", () => {
    phone(false);
    start(health).unmount();
    expect(line()).toBeNull();
    phone(true);
    start({ ...health, hosted: undefined });
    expect(line()).toBeNull();
    expect(SMALL).toContain("699px");
  });
});
