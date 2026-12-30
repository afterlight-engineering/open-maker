import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Choice } from "./Choice";
import { Pop } from "./Pop";

afterEach(cleanup);

test("changing a search starts at the first result even after scrolling to the end", async () => {
  const user = userEvent.setup();
  const options = Array.from({ length: 80 }, (_, i) => ({ value: String(i), name: "Brand " + i }));
  render(<Choice label="Brand" value="79" options={options} choose={vi.fn()} search="Find brand" />);
  await user.click(screen.getByRole("button", { name: "Brand" }));
  const search = screen.getByRole("searchbox");
  const results = screen.getByRole("button", { name: "Brand 79" }).parentElement!;
  expect(results).not.toContainElement(search);
  results.scrollTop = 600;
  await user.keyboard("brand 1");
  expect(screen.getByRole("button", { name: "Brand 1" }).parentElement!.scrollTop).toBe(0);
  expect(search).toHaveFocus();
});

test("a searchable choice filters, resets and restores keyboard focus without changing the active option", async () => {
  const user = userEvent.setup();
  const choose = vi.fn();
  render(<Choice label="Brand" value="a" options={[{ name: "Apple", value: "a" }, { name: "Berry", value: "b" }]} choose={choose} search="Find brand" />);
  const opener = screen.getByRole("button", { name: "Brand" });
  await user.click(opener);
  expect(screen.getByRole("searchbox")).toHaveFocus();
  await user.keyboard("missing");
  expect(screen.queryByRole("button", { name: "Apple" })).toBeNull();
  await user.keyboard("{Escape}");
  expect(opener).toHaveFocus();
  await user.click(opener);
  await user.click(screen.getByRole("button", { name: "Apple", pressed: true }));
  expect(choose).not.toHaveBeenCalled();
  await user.click(opener);
  await user.keyboard("ber{ArrowDown}{Enter}");
  expect(choose).toHaveBeenCalledWith("b");
  expect(opener).toHaveFocus();
});

test("a bottom toolbar opens the menu above the slider, even when its button is in the second row", async () => {
  const user = userEvent.setup();
  render(<div role="toolbar"><Pop anchor="toolbar" label="View" button="View">{() => <button>Top</button>}</Pop></div>);
  const bar = screen.getByRole("toolbar");
  bar.getBoundingClientRect = () => new DOMRect(0, window.innerHeight - 112, 310, 104);
  const button = screen.getByRole("button", { name: "View" });
  button.getBoundingClientRect = () => new DOMRect(90, window.innerHeight - 52, 72, 36);
  await user.click(button);
  expect(parseFloat(screen.getByRole("group").style.top)).toBeLessThan(bar.getBoundingClientRect().top);
});
