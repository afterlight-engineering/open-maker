import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, expect, it, vi } from "vitest";

const KEY = "open-maker.typed";

/** The page, loaded anew: what it remembers comes from the storage alone. */
async function page() {
  vi.resetModules();
  const { useTyped } = await import("./typed");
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
  other.unmount();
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
