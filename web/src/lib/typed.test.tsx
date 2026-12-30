import { fireEvent, render, renderHook, screen } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, expect, it, vi } from "vitest";

const KEY = "open-maker.typed";

let before: (() => void) | null = null;
/** The page, loaded anew: what it remembers comes from the storage alone. */
async function page() {
  vi.resetModules();
  if (before) window.removeEventListener("pagehide", before); // that page is gone, and with it what it had in mind
  const { keepTyped, useTyped } = await import("./typed");
  before = keepTyped;
  return function Field({ of, usual = "" }: { of: string; usual?: string }) {
    const [words, setWords] = useState(usual);
    useTyped(of, words, setWords, usual);
    return <input aria-label="Words" value={words} onChange={(event) => setWords(event.target.value)} />;
  };
}
const field = () => screen.getByRole("textbox", { name: "Words" });
const goes = () => window.dispatchEvent(new Event("pagehide"));

beforeEach(() => window.localStorage.clear());

it("brings back what was typed, once, and only into its own field", async () => {
  let Field = await page();
  const first = render(<Field of="box:tray" />);
  fireEvent.change(field(), { target: { value: "Make it wider" } });
  goes();
  first.unmount();
  Field = await page();
  expect(window.localStorage.getItem(KEY)).toBeNull();
  const other = render(<Field of="box:cup" />);
  expect(field()).toHaveValue("");
  other.rerender(<Field of="box:tray" />);
  expect(field()).toHaveValue("Make it wider");
  other.unmount(); // it goes without having been sent
  const later = render(<Field of="box:tray" />);
  expect(field()).toHaveValue("Make it wider");
  fireEvent.change(field(), { target: { value: "" } }); // sent
  later.unmount();
  render(<Field of="box:tray" />);
  expect(field()).toHaveValue("");
});

it("keeps nothing that stood there by itself, was sent, or is long ago", async () => {
  let Field = await page();
  const first = render(<Field of="code:tray/1" usual="Box(1, 2, 3)" />);
  goes();
  expect(window.localStorage.getItem(KEY)).toBeNull();
  fireEvent.change(field(), { target: { value: "Box(4, 5, 6)" } });
  fireEvent.change(field(), { target: { value: "Box(1, 2, 3)" } });
  goes();
  expect(window.localStorage.getItem(KEY)).toBeNull();
  first.unmount();
  window.localStorage.setItem(KEY, JSON.stringify({ at: Date.now() - 2 * 60 * 60_000, words: [["box:tray", "old"]] }));
  Field = await page();
  render(<Field of="box:tray" />);
  expect(field()).toHaveValue("");
});

it("keeps the words of a field that goes in the moment in which it gets them back", async () => {
  await page();
  const { giveBack, useTyped } = await import("./typed");
  giveBack("box:tray", "half a message");
  renderHook(() => useTyped("box:tray", "", () => undefined)).unmount(); // the page is laid out anew before the field is drawn with its words
  const set = vi.fn();
  const { result, unmount } = renderHook(() => useTyped("box:tray", "", set));
  expect(set).toHaveBeenCalledWith("half a message");
  result.current(); // sent, and then it goes
  unmount();
  const later = vi.fn();
  renderHook(() => useTyped("box:tray", "", later));
  expect(later).not.toHaveBeenCalled();
});

it("keeps a newer draft when an earlier message comes back, even after switching designs", async () => {
  const Field = await page();
  const { giveBack } = await import("./typed");
  const open = render(<Field of="box:tray" />);
  fireEvent.change(field(), { target: { value: "New draft" } });
  giveBack("box:tray", "Earlier message");
  expect(field()).toHaveValue("New draft");
  open.unmount();
  giveBack("box:tray", "Earlier message");
  render(<Field of="box:tray" />);
  expect(field()).toHaveValue("New draft");
});
