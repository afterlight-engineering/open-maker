import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Choices, linesOf } from "./Choices";

const SIDES = ["None", "Pens", "Cards and pens", "Phone", "MagSafe", "MagSafe big"];
const GROUPS = { Holders: [1, 2], "Phone stands": [3, 4, 5] };

describe("a choice", () => {
  it("of a few is a row of buttons", async () => {
    const chosen: number[] = [];
    render(<Choices label="Size" choices={["Small", "Medium"]} value={0} onChoose={(at) => chosen.push(at)} />);
    await userEvent.click(screen.getByRole("button", { name: "Medium" }));
    expect(screen.queryByRole("radiogroup")).toBeNull();
    expect(chosen).toEqual([1]);
  });

  it("of many, or under headings, shows every choice at once, each heading above its own, with nothing to open", async () => {
    const chosen: number[] = [];
    render(<Choices label="Left side" choices={SIDES} groups={GROUPS} value={4} onChoose={(at) => chosen.push(at)} />);
    const all = screen.getByRole("radiogroup", { name: "Left side" });
    expect(within(all).getAllByRole("radio").map((one) => one.textContent)).toEqual(SIDES);
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(screen.queryByRole("button", { expanded: false })).toBeNull();
    expect(within(all).getByRole("group", { name: "Phone stands" })).toContainElement(within(all).getByRole("radio", { name: "MagSafe big" }));
    expect(within(all).getByRole("group", { name: "Holders" })).toContainElement(within(all).getByRole("radio", { name: "Pens" }));
    expect(within(all).getByRole("radio", { name: "MagSafe" })).toHaveAttribute("aria-checked", "true");
    expect(within(all).getByRole("radio", { name: "Pens" })).toHaveAttribute("aria-checked", "false");
    await userEvent.click(within(all).getByRole("radio", { name: "Cards and pens" }));
    expect(chosen).toEqual([2]);
  });

  it("is one stop for Tab: the arrows go from choice to choice across the headings, and Enter or Space chooses", async () => {
    const chosen: number[] = [];
    render(
      <>
        <button type="button">Before</button>
        <Choices label="Right side" choices={SIDES} groups={GROUPS} value={1} onChoose={(at) => chosen.push(at)} />
        <button type="button">After</button>
      </>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Before" }));
    await userEvent.tab();
    expect(screen.getByRole("radio", { name: "Pens" })).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}{ArrowDown}");
    expect(screen.getByRole("radio", { name: "Phone" })).toHaveFocus();
    expect(chosen).toEqual([]);
    await userEvent.keyboard("{Enter}");
    expect(chosen).toEqual([3]);
    await userEvent.keyboard("{End} ");
    expect(chosen).toEqual([3, 5]);
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("radio", { name: "None" })).toHaveFocus();
    await userEvent.tab();
    expect(screen.getByRole("button", { name: "After" })).toHaveFocus();
  });

  it("doesn't choose again what is chosen already, and nothing while it waits", async () => {
    const chosen: number[] = [];
    const { rerender } = render(<Choices label="Left side" choices={SIDES} groups={GROUPS} value={4} onChoose={(at) => chosen.push(at)} />);
    await userEvent.click(screen.getByRole("radio", { name: "MagSafe" }));
    rerender(<Choices label="Left side" choices={SIDES} groups={GROUPS} value={4} disabled onChoose={(at) => chosen.push(at)} />);
    await userEvent.click(screen.getByRole("radio", { name: "Pens" }));
    expect(chosen).toEqual([]);
  });

  it("puts the choices under no heading first", () => {
    expect(linesOf(SIDES, GROUPS)).toEqual([{ heading: null, ats: [0] }, { heading: "Holders", ats: [1, 2] }, { heading: "Phone stands", ats: [3, 4, 5] }]);
    expect(linesOf(["A", "B", "C", "D"], undefined)).toEqual([{ heading: null, ats: [0, 1, 2, 3] }]);
  });
});
