import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Version } from "../api/types";
import { paintedKey, picturesOf } from "./Adjust";
import { Choices, linesOf, offeredAt } from "./Choices";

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

  it("that picks parts has a small picture of what each choice brings, and an empty tile for one that brings nothing", () => {
    render(<Choices label="Beside it" choices={["Nothing", "A cup", "A peg"]} value={1} pictureOf={(at) => `/pictures/${at}.png`} onChoose={() => undefined} />);
    const all = screen.getByRole("radiogroup", { name: "Beside it" }); // three, and still tiles: a row of buttons has no room for pictures
    const tiles = within(all).getAllByRole("radio");
    expect(tiles.map((one) => one.textContent)).toEqual(["Nothing", "A cup", "A peg"]);
    expect(tiles.map((one) => one.querySelector("img")?.getAttribute("src"))).toEqual(["/pictures/0.png", "/pictures/1.png", "/pictures/2.png"]);
    fireEvent.error(tiles[0]!.querySelector("img")!); // nothing came back for it
    expect(tiles[0]!.querySelector(".picture")).toBeEmptyDOMElement();
    expect(tiles[1]!.querySelector("img")).not.toBeNull();
  });

  it("draws its pictures again with the sizes that aren't saved yet, but never with the choices that only pick parts", () => {
    const version = {
      design: "lamp-1", number: 3, sizes: { size: 0, side: 1, words: "Hi" },
      schema: { size: { label: "Size", value: 0, choices: ["Small", "Large"] }, side: { label: "Side", value: 1, choices: ["None", "Pens"], picks: true }, words: { label: "Words", value: "Hi", text: true } },
    } as unknown as Version;
    expect(picturesOf(version, version.sizes)("side")(1)).toBe("/api/designs/lamp-1/3/choices/side/1.png");
    expect(picturesOf(version, { size: 1, side: 0, words: "Hi there" })("side")(0)).toBe("/api/designs/lamp-1/3/choices/side/0.png?size=1&words=Hi+there");
    expect(picturesOf(version, version.sizes, "k3x")("side")(1)).toBe("/api/designs/lamp-1/3/choices/side/1.png?-colours=k3x"); // drawn again in other colours
  });

  it("with pictures stands three in a row in its order, without headings: the pictures say what they would", () => {
    render(<Choices label="Left side" choices={SIDES} groups={GROUPS} value={4} pictureOf={(at) => `/pictures/${at}.png`} onChoose={() => undefined} />);
    const all = screen.getByRole("radiogroup", { name: "Left side" });
    expect(within(all).getAllByRole("radio").map((one) => one.textContent)).toEqual(SIDES);
    expect(within(all).queryByRole("group", { name: "Holders" })).toBeNull();
    expect(all.querySelectorAll(".tiles.pictured")).toHaveLength(1);
  });

  it("hides a choice that isn't offered with the other sizes, and where one that isn't goes", () => {
    const side = { only: { "5": { size: [0] } } };
    expect([0, 1, 2, 3, 4, 5].filter(offeredAt(side, { size: 1 }).offered)).toEqual([0, 1, 2, 3, 4]);
    expect(offeredAt(side, { size: 1 }).moved(5)).toBe(4);
    expect(offeredAt(side, { size: 0 }).moved(5)).toBe(5);
    expect(offeredAt({}, { size: 1 }).moved(5)).toBe(5);
    const { offered, moved } = offeredAt(side, { size: 1 });
    render(<Choices label="Left side" choices={SIDES} value={moved(5)} pictureOf={(at) => `/pictures/${at}.png`} offered={offered} onChoose={() => undefined} />);
    expect(screen.getAllByRole("radio").map((one) => one.textContent)).toEqual(SIDES.slice(0, 5));
    expect(screen.getByRole("radio", { name: "MagSafe" })).toHaveAttribute("aria-checked", "true");
  });

  it("knows what the parts are printed in by a few letters, which change with any colour", () => {
    const silver = { hexes: ["#8b97a3"] }, white = { hexes: ["#ffffff"] };
    const one = paintedKey(silver, { Lithophane: white });
    expect(paintedKey(silver, { Lithophane: white })).toBe(one);
    expect(new Set([one, paintedKey(white, { Lithophane: white }), paintedKey(silver, { Lithophane: silver }), paintedKey(silver, undefined), paintedKey(undefined, undefined)]).size).toBe(5);
    expect(one).toMatch(/^[0-9a-z]{1,8}$/);
  });
});
