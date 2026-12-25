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
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(chosen).toEqual([1]);
  });

  it("of many, or under headings, opens a list from one line: one choice on each line, the headings above theirs", async () => {
    const chosen: number[] = [];
    render(<Choices label="Left side" choices={SIDES} groups={GROUPS} value={4} onChoose={(at) => chosen.push(at)} />);
    const line = screen.getByRole("button", { name: "Left side MagSafe" });
    expect(line).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(line);
    const list = screen.getByRole("listbox", { name: "Left side" });
    expect(within(list).getAllByRole("option").map((one) => one.textContent)).toEqual(SIDES);
    expect(within(list).getByRole("group", { name: "Phone stands" })).toContainElement(within(list).getByRole("option", { name: "MagSafe big" }));
    expect(within(list).getByRole("option", { name: "MagSafe" })).toHaveAttribute("aria-selected", "true");
    expect(within(list).getByRole("option", { name: "MagSafe" })).toHaveFocus();
    await userEvent.click(within(list).getByRole("option", { name: "Cards and pens" }));
    expect(chosen).toEqual([2]);
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("is chosen with the keyboard too, and Escape closes the list without choosing", async () => {
    const chosen: number[] = [];
    render(<Choices label="Right side" choices={SIDES} groups={GROUPS} value={1} onChoose={(at) => chosen.push(at)} />);
    await userEvent.click(screen.getByRole("button", { name: "Right side Pens" }));
    await userEvent.keyboard("{ArrowDown}{ArrowDown}");
    expect(screen.getByRole("option", { name: "Phone" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(screen.getByRole("button", { name: "Right side Pens" })).toHaveFocus();
    await userEvent.keyboard("{Enter}{End}{Enter}");
    expect(chosen).toEqual([5]);
  });

  it("puts the choices under no heading first", () => {
    expect(linesOf(SIDES, GROUPS)).toEqual([{ heading: null, ats: [0] }, { heading: "Holders", ats: [1, 2] }, { heading: "Phone stands", ats: [3, 4, 5] }]);
    expect(linesOf(["A", "B", "C", "D"], undefined)).toEqual([{ heading: null, ats: [0, 1, 2, 3] }]);
  });
});
