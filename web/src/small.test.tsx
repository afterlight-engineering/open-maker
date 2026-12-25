import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Sheet } from "./components/Sheet";
import { alone } from "./lib/folding";
import { HALF, highOf, roomInSmall, shareOf, SIDEWAYS, SMALL, useKeyboard, useSmall } from "./lib/small";
import { roomBeside } from "./parts";
import { Window } from "./shell";
import sizes from "./sizes.css?raw";
import css from "./small.css?raw";
import { roomForSteps } from "./steps";

const width = (wide: number, high: number) => Object.assign(window, { innerWidth: wide, innerHeight: high });
afterEach(() => {
  vi.unstubAllGlobals();
  width(1024, 768);
});

describe("when the window is that of a phone", () => {
  it("say the page and its stylesheets with the same words, and never from 1024 pixels on", () => {
    expect(css).toContain(`@media ${SMALL} {`);
    expect(css).toContain(`@media ${SIDEWAYS} {`);
    expect(sizes).toContain(`@media ${SMALL} {`);
    expect([...SMALL.matchAll(/max-width: (\d+)px/g)].map(([, most]) => Number(most)).every((most) => most < 1024)).toBe(true);
    expect(css.replace(/\/\*[\s\S]*?\*\//g, "").trim().startsWith("@media")).toBe(true); // nothing stands outside
    expect(css.trimEnd().endsWith("\n}")).toBe(true);
  });

  it("follows when it is turned", () => {
    let matches = [SMALL];
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: matches.includes(query), addEventListener: vi.fn(), removeEventListener: vi.fn() }));
    const { result } = renderHook(useSmall);
    expect(result.current).toBe("below");
    matches = [SMALL, SIDEWAYS];
    act(() => void window.dispatchEvent(new Event("resize")));
    expect(result.current).toBe("beside");
    matches = [];
    act(() => void window.dispatchEvent(new Event("resize")));
    expect(result.current).toBeNull();
  });
});

describe("the room for the design", () => {
  it("is what the sheet leaves, and never less than a quarter", () => {
    width(390, 844);
    const high = highOf(HALF, 0);
    expect(roomInSmall("below", true, high, 0)).toMatchObject({ left: 0, right: 0 });
    expect(roomInSmall("below", true, high, 0).bottom).toBeGreaterThan(high);
    expect(shareOf(5000, 0)).toBe(0.75);
    expect(shareOf(60, 0)).toBeNull(); // away with it
    expect(roomInSmall("beside", true, high, 0).right).toBeGreaterThan(roomInSmall("beside", false, high, 0).right);
  });

  it("ends above the keyboard", () => {
    width(390, 844);
    expect(roomInSmall("below", true, highOf(HALF, 300), 300).bottom).toBeGreaterThan(300 + highOf(HALF, 300));
  });

  it("lets the list of parts begin folded, also on a wide tablet, and puts the steps below", () => {
    width(1000, 1180);
    const room = roomInSmall("below", false, 0, 0);
    expect(roomBeside(room, 1000, true).narrow).toBe(true);
    expect(roomBeside({ ...room, held: undefined! }, 1000, true).narrow).toBe(false);
    expect(roomForSteps(room, 1000)).toMatchObject({ right: 0 });
    expect(roomForSteps(room, 1000).bottom).toBeGreaterThan(0.44 * 1180);
  });
});

it("ends the window above a keyboard that a browser only lays over it, and takes a bar that goes for no keyboard", () => {
  const seen = Object.assign(new EventTarget(), { height: 844, scale: 1, offsetTop: 0 });
  vi.stubGlobal("visualViewport", seen);
  vi.spyOn(document.documentElement, "clientHeight", "get").mockReturnValue(844);
  const says = (more: Partial<typeof seen>) => act(() => { Object.assign(seen, more); seen.dispatchEvent(new Event("resize")); });
  const { result, unmount } = renderHook(() => useKeyboard("below"));
  says({ height: 790 });
  expect(result.current).toBe(0);
  says({ height: 508, offsetTop: 40 });
  expect([result.current, document.documentElement.style.getPropertyValue("--keys"), document.documentElement.style.getPropertyValue("--pan")]).toEqual([336, "336px", "40px"]);
  says({ height: 422, scale: 2 }); // two fingers, and no keyboard
  expect(result.current).toBe(0);
  says({ height: 508, scale: 1 });
  unmount();
  expect(document.documentElement.style.getPropertyValue("--keys")).toBe("0px");
  vi.restoreAllMocks();
});

describe("the sheet", () => {
  const does = { onOpen: vi.fn(), onHigh: vi.fn() };
  beforeEach(() => vi.clearAllMocks());
  const sheet = (open: "adjust" | "chat" | null, adjust = true) => render(<Sheet open={open} adjust={adjust} working={false} high={360} {...does}><p>Inside</p></Sheet>);
  const head = () => screen.getByRole("group", { name: "What to show" }).parentElement!;
  const draw = (...ys: number[]) => {
    fireEvent.pointerDown(head(), { clientY: ys[0], isPrimary: true });
    for (const clientY of ys.slice(1)) fireEvent.pointerMove(head(), { clientY });
    fireEvent.pointerUp(head(), { clientY: ys.at(-1) });
  };

  it("opens with a press on its name, and goes with the next one or with its button", async () => {
    const { unmount } = sheet(null);
    expect(screen.queryByRole("button", { name: "Put it away" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Chat" }));
    expect(does.onOpen).toHaveBeenLastCalledWith("chat");
    unmount();
    sheet("chat");
    await userEvent.click(screen.getByRole("button", { name: "Chat" }));
    expect(does.onOpen).toHaveBeenLastCalledWith(null);
    await userEvent.click(screen.getByRole("button", { name: "Put it away" }));
    expect(does.onOpen).toHaveBeenLastCalledWith(null);
  });

  it("is as high as a finger draws it, and a finger that only trembles draws nothing", () => {
    sheet("adjust");
    draw(500, 503, 498);
    expect(does.onHigh).not.toHaveBeenCalled();
    draw(500, 450, 400);
    expect(does.onHigh).toHaveBeenCalledExactlyOnceWith(460);
  });

  it("shows that an AI is at work while the chat is away, and not twice", () => {
    const at = (open: "chat" | null) => <Sheet open={open} adjust working high={360} {...does}>{null}</Sheet>;
    const { container, rerender } = render(at(null));
    expect(container.querySelector(".dots")).not.toBeNull();
    rerender(at("chat"));
    expect(container.querySelector(".dots")).toBeNull();
  });

  it("has nothing to set before something is drawn", () => {
    sheet(null, false);
    expect(screen.queryByRole("button", { name: "Adjust" })).toBeNull();
  });

  it("holds one of both: the one that was just opened", () => {
    expect(alone({ adjust: false, chat: true }, { adjust: false, chat: false })).toEqual({ adjust: true, chat: false });
    expect(alone({ adjust: null, chat: false }, { adjust: false, chat: false })).toEqual({ adjust: false, chat: true });
    expect(alone({ adjust: null, chat: null }, { adjust: null, chat: false })).toEqual({ adjust: null, chat: false });
  });
});

it("leads back to all designs with the first button of the bar, but only on a phone and in a design", async () => {
  vi.stubGlobal("ResizeObserver", class { observe = vi.fn(); unobserve = vi.fn(); disconnect = vi.fn(); });
  const onDesigns = vi.fn();
  const bar = (small: boolean, designOpen: boolean) => <Window shell={{ folded: true, over: true, onFold: vi.fn() }} list={null} designOpen={designOpen} small={small} onNew={vi.fn()} onDesigns={onDesigns} onSettings={vi.fn()}>{null}</Window>;
  const { rerender } = render(bar(true, true));
  await userEvent.click(screen.getByRole("button", { name: "Back to my projects" }));
  expect(onDesigns).toHaveBeenCalledOnce();
  for (const [small, open] of [[true, false], [false, true]] as const) {
    rerender(bar(small, open));
    expect(screen.queryByRole("button", { name: "Back to my projects" })).toBeNull();
    expect(screen.getByRole("button", { name: "Show the list" })).toBeInTheDocument();
  }
});
