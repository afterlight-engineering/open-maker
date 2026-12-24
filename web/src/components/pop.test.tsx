import { act, fireEvent, render, screen } from "@testing-library/react";
import { Pop } from "./Pop";

it("is still there when a row is pressed in Safari, which gives the focus to what is around the row", () => {
  const onRow = vi.fn();
  render(<section tabIndex={-1}><Pop button="More" label="More">{() => <button type="button" onClick={onRow}>Archive</button>}</Pop></section>);
  fireEvent.click(screen.getByRole("button", { name: "More" }));
  const row = screen.getByRole("button", { name: "Archive" });
  act(() => row.parentElement!.closest<HTMLElement>("[tabindex]")!.focus());
  fireEvent.click(screen.getByRole("button", { name: "Archive" }));
  expect(onRow).toHaveBeenCalledOnce();
});
