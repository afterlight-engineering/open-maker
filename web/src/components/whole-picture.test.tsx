import { act, fireEvent, render, screen } from "@testing-library/react";
import type { Card } from "../bring/api";
import { Sent } from "../bring/Sent";
import { OnShow } from "../start/OnShow";
import { WholePicture } from "./WholePicture";

const all = () => [...document.querySelectorAll("img")];
const seen = () => all().filter((one) => one.dataset["whole"] !== "no").map((one) => one.getAttribute("src"));
const later = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const comes = (src: string) => act(async () => void fireEvent.load(all().find((one) => one.getAttribute("src") === src && one.dataset["whole"] === "no")!));

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

/** A server that has too much to do: it refuses every third question. `asked` is what it was asked, in its order. */
function busy() {
  const asked: string[] = [];
  const answered = new WeakSet<HTMLImageElement>();
  const serve = async () => {
    for (const one of all().filter((one) => !answered.has(one) && one.dataset["whole"] === "no")) {
      answered.add(one);
      asked.push(one.getAttribute("src")!);
      await act(async () => void (asked.length % 3 ? fireEvent.load(one) : fireEvent.error(one)));
    }
  };
  return { asked, serve };
}

it("with a server that refuses every third picture, all of them come, and never one that is missing", async () => {
  const names = Array.from({ length: 12 }, (_, at) => `design-${at}`);
  const { asked, serve } = busy();
  render(<>{names.map((one) => <OnShow key={one} pictures={{ day: `/${one}/day`, night: `/${one}/night`, shade: `/${one}/shade` }} />)}</>);
  expect(seen()).toEqual([]);
  for (let second = 0; second < 14; second += 1) {
    await serve();
    for (const one of names) if (seen().includes(`/${one}/shade`)) expect(seen()).toContain(`/${one}/day`); // no shadow without its design
    await later(1000);
  }
  await serve();
  expect(seen().sort()).toEqual(names.flatMap((one) => [`/${one}/day`, `/${one}/shade`]).sort());
  expect(asked.length).toBeGreaterThan(24);
  expect(document.querySelector("svg")).toBeNull();
});

it("one that fails is asked for again after 1, 3 and 8 seconds, and then something else stands there", async () => {
  const onGone = vi.fn();
  render(<WholePicture src="/a" onGone={onGone} />);
  for (const after of [1000, 3000, 8000]) {
    const before = all()[0]!;
    fireEvent.error(before);
    await later(after - 1);
    expect(all()).toEqual([before]);
    await later(1);
    expect(all()).toHaveLength(1);
    expect(all()[0]).not.toBe(before); // a new one, so that the browser asks anew
    expect(seen()).toEqual([]);
  }
  expect(onGone).not.toHaveBeenCalled();
  fireEvent.error(all()[0]!);
  expect(onGone).toHaveBeenCalledOnce();
});

it("a design whose picture never comes has our sign, and no shadow", async () => {
  render(<OnShow pictures={{ day: "/x/day", night: "/x/night", shade: "/x/shade" }} />);
  await comes("/x/shade");
  expect(seen()).toEqual([]);
  for (const after of [1000, 3000, 8000, 0]) {
    fireEvent.error(all().find((one) => one.getAttribute("src") === "/x/day")!);
    await later(after);
  }
  expect(all()).toEqual([]);
  expect(document.querySelector(".stands svg")).toBeInTheDocument();
});

it("the one before stays until the next is whole, and one that was seen before is there at once", async () => {
  const { rerender, unmount } = render(<WholePicture src="/one" />);
  await comes("/one");
  expect(all()[0]).toHaveAttribute("data-whole", "yes"); // it comes softly
  const one = all()[0];
  rerender(<WholePicture src="/two" />);
  expect(all()).toHaveLength(2);
  expect(all()[0]).toBe(one);
  expect(seen()).toEqual(["/one"]);
  await comes("/two");
  expect([all().length, seen()]).toEqual([1, ["/two"]]);
  unmount();
  render(<WholePicture src="/one" />);
  await comes("/one");
  expect(all()[0]).toHaveAttribute("data-whole", "at-once");
});

it("one far below the window isn't asked for until it comes near", async () => {
  let comesNear!: () => void;
  const watched: Element[] = [];
  vi.stubGlobal("IntersectionObserver", class {
    constructor(tell: (those: { isIntersecting: boolean }[]) => void) { comesNear = () => tell([{ isIntersecting: true }]); }
    observe(one: Element) { watched.push(one); }
    disconnect() {}
  });
  render(<WholePicture src="/far-below" />);
  expect(watched).toEqual(all());
  expect(all()[0]).not.toHaveAttribute("src");
  act(() => comesNear());
  expect(all()[0]).toHaveAttribute("src", "/far-below");
  vi.unstubAllGlobals();
});

it("a photo in the chat is not given up at the first failure", async () => {
  const card = { id: "p1", name: "hook.jpg", kind: "picture", picture: true, says: "", trouble: "" } as unknown as Card;
  render(<Sent files={[card]} design="tray" />);
  fireEvent.error(all()[0]!);
  await later(1000);
  expect(all()).toHaveLength(1);
  await act(async () => void fireEvent.load(all()[0]!));
  expect(seen()).toHaveLength(1);
  expect(screen.queryByText(/isn’t there any more/)).toBeNull();
});
