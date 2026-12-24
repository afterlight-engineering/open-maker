import { act, fireEvent, render, screen } from "@testing-library/react";
import { IconButton } from "../components/Icon";
import { Pop } from "../components/Pop";
import { Hints } from "./Hints";

const after = (ms: number) => act(() => void vi.advanceTimersByTime(ms));
const point = (at: Element, more = {}) => fireEvent.pointerOver(at, { pointerType: "mouse", ...more });
const button = (name: string) => screen.getByRole("button", { name });
const shown = () => {
  const one = document.querySelector(".tooltip[data-shown]");
  return one && [...one.children].map((part) => part.textContent).join(" | ");
};

beforeEach(() => {
  vi.useFakeTimers();
  render(
    <>
      <div data-testid="elsewhere" />
      <IconButton icon="cut" label="Cut through" data-more="See inside" />
      <IconButton icon="undo" label="Undo" data-hotkey="⌘Z" disabled />
      <Pop button="Which" label="The model">{() => <button type="button">One</button>}</Pop>
      <p data-hint="A long sentence that is cut off">A long sentence that is cut off</p>
      <button type="button" data-hint="Only one part">Reset</button>
      <textarea aria-label="Words" data-hint="Say something" />
      <Hints />
    </>,
  );
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("comes after a moment, and then the next one comes at once", () => {
  point(button("Cut through").querySelector("path")!); // the pointer is on the sign in it
  after(250);
  expect(shown()).toBeNull();
  after(100);
  expect(shown()).toBe("Cut through | See inside");
  point(screen.getByTestId("elsewhere"));
  expect(shown()).toBeNull();
  after(200); // the gap between two buttons
  point(button("Undo"));
  expect(shown()).toBe("Undo | ⌘Z");
  point(screen.getByTestId("elsewhere"));
  after(1000);
  point(button("Reset"));
  expect(shown()).toBeNull(); // from here on it takes a moment again
});

it.each([
  ["a press", () => fireEvent.pointerDown(button("Cut through"))],
  ["a key", () => fireEvent.keyDown(document.body, { key: "Escape" })],
  ["dragging", () => fireEvent.dragStart(button("Cut through"))],
  ["scrolling", () => fireEvent.scroll(document.body)],
])("goes with %s, and comes again only after one was elsewhere", (_, does) => {
  point(button("Cut through"));
  after(400);
  expect(shown()).not.toBeNull();
  does();
  expect(shown()).toBeNull();
  point(button("Cut through"));
  after(1000);
  expect(shown()).toBeNull();
  point(screen.getByTestId("elsewhere"));
  point(button("Cut through"));
  after(400);
  expect(shown()).not.toBeNull();
});

it("doesn't come while its menu is open, while something is dragged, or on a touch screen", () => {
  fireEvent.click(button("The model"));
  point(button("The model"));
  after(1000);
  expect(shown()).toBeNull();
  point(button("Cut through"), { buttons: 1 });
  after(1000);
  expect(shown()).toBeNull();
  point(button("Cut through"), { pointerType: "touch" });
  after(1000);
  expect(shown()).toBeNull();
});

it("says a name that can be read anyway only when it is cut off, and then slowly", () => {
  const sentence = screen.getByText("A long sentence that is cut off");
  point(sentence);
  after(2000);
  expect(shown()).toBeNull();
  point(screen.getByTestId("elsewhere"));
  sentence.style.overflow = "hidden";
  Object.defineProperties(sentence, { clientWidth: { value: 80 }, scrollWidth: { value: 200 } });
  point(sentence);
  after(400);
  expect(shown()).toBeNull();
  after(600);
  expect(shown()).toBe("A long sentence that is cut off");
});

it("stays inside the window: under the button, and over it where there is no room", () => {
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(200);
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(50);
  const at = (left: number, top: number) => {
    const one = button("Cut through");
    one.getBoundingClientRect = () => ({ left, top, right: left + 30, bottom: top + 30 }) as DOMRect;
    point(screen.getByTestId("elsewhere"));
    point(one);
    after(400);
    const { style } = document.querySelector<HTMLElement>(".tooltip")!;
    return [style.left, style.top].map((one) => parseInt(one));
  };
  const [wide, high] = [window.innerWidth, window.innerHeight];
  expect(at(400, 100)).toEqual([315, 138]); // in the middle under it
  expect(at(400, high - 40)).toEqual([315, high - 98]);
  expect(at(2, 100)).toEqual([8, 138]);
  expect(at(wide - 32, 100)).toEqual([wide - 208, 138]);
});

it("comes for the keyboard too, and is read aloud without saying the name twice", () => {
  const one = button("Cut through");
  vi.spyOn(one, "matches").mockImplementation((what) => what.startsWith(":focus-visible") || Element.prototype.matches.call(one, what)); // jsdom doesn't know the keyboard from the mouse
  act(() => one.focus());
  expect(one).toHaveAccessibleDescription("See inside"); // before it can be seen
  after(400);
  expect(shown()).toBe("Cut through | See inside");
  act(() => one.blur());
  expect(shown()).toBeNull();
  expect(one).not.toHaveAttribute("aria-describedby");
  act(() => screen.getByRole("textbox").focus()); // whoever writes there needs none
  after(1000);
  expect(shown()).toBeNull();
});
