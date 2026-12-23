import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { applyLook } from "../start/look";
import { inWords, LookSettings } from "./LookSettings";
import { onIn, readAgain } from "./on";
import { hexFrom } from "./Picker";
import { READY } from "./ready";
import { asFile, readTheme } from "./theme";

let plugins: unknown[] = [];
const file = (content: string, name = "dune.theme.json") => new File([content], name, { type: "application/json" });
const dune = asFile({ ...READY.clay!, name: "Dune", by: "Somebody" });
const ground = () => document.documentElement.style.getPropertyValue("--ground");

beforeEach(() => {
  plugins = [];
  window.localStorage.setItem("open-maker.look", "light");
  applyLook();
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ ok: true, data: { plugins }, error: null })))));
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
  readAgain();
  applyLook();
});

describe("the look, in the settings", () => {
  it("chooses light and dark, and one of the eight", async () => {
    render(<LookSettings />);
    expect(screen.getAllByRole("radio")).toHaveLength(8);
    expect(screen.getByRole("radio", { name: "Morning" })).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: "Garden" }));
    expect(screen.getByRole("radio", { name: "Garden" })).toBeChecked();
    expect(ground()).toBe(READY.garden!.light.ground);
    await userEvent.click(screen.getByRole("button", { name: "Dark" }));
    expect(ground()).toBe(READY.garden!.dark.ground);
    await userEvent.click(screen.getByRole("button", { name: "Only in dark" }));
    expect(screen.getByText(/Morning in light, Garden in dark/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Garden in both" }));
    expect(onIn("light").id).toBe("garden");
    await userEvent.click(screen.getByRole("button", { name: "As the computer" }));
    expect(screen.getByRole("button", { name: "As the computer" })).toHaveAttribute("aria-pressed", "true");
  });

  it("makes one's own: picked, undone, named and saved", async () => {
    render(<LookSettings />);
    await userEvent.click(screen.getByRole("button", { name: "Make your own" }));
    const own = within(screen.getByRole("region", { name: "Your own theme" }));
    expect(own.getByRole("button", { name: "Undo" })).toBeDisabled();
    expect(own.getByRole("button", { name: "Save as a theme" })).toBeDisabled();

    const number = own.getByRole("textbox", { name: "Number of the colour" });
    await userEvent.clear(number);
    await userEvent.type(number, "#0a5c8f");
    expect(onIn("light").theme.light.accent).toBe("#0a5c8f");
    const knob = own.getByRole("slider", { name: "Strength and lightness" });
    fireEvent.keyDown(knob, { key: "ArrowDown", shiftKey: true });
    fireEvent.keyDown(knob, { key: "ArrowDown", shiftKey: true });
    fireEvent.keyUp(knob, { key: "ArrowDown" });
    const darker = onIn("light").theme.light.accent;
    expect(darker).not.toBe("#0a5c8f");
    fireEvent.change(own.getByRole("slider", { name: "Hue" }), { target: { value: "0" } });
    fireEvent.keyUp(own.getByRole("slider", { name: "Hue" }));
    expect(onIn("light").theme.light.accent).not.toBe(darker);
    await userEvent.click(own.getByRole("button", { name: "Undo" }));
    expect(onIn("light").theme.light.accent).toBe(darker);
    await userEvent.click(own.getByRole("button", { name: "Undo" })); // two steps with the arrow were one press
    expect(onIn("light").theme.light.accent).toBe("#0a5c8f");

    await userEvent.type(own.getByRole("textbox", { name: "Its name" }), "Harbour{Enter}");
    expect(screen.getByRole("radio", { name: "Harbour" })).toBeChecked();
    expect(screen.queryByRole("region", { name: "Your own theme" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Throw “Harbour” away" }));
    expect(screen.getByRole("radio", { name: "Morning" })).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Bring it back" }));
    expect(screen.getByRole("radio", { name: "Harbour" })).toBeChecked();
  });

  it("says so when a colour had to be moved", async () => {
    render(<LookSettings />);
    await userEvent.click(screen.getByRole("button", { name: "Make your own" }));
    await userEvent.click(screen.getByRole("button", { name: /^Text/ }));
    const number = screen.getByRole("textbox", { name: "Number of the colour" });
    await userEvent.clear(number);
    await userEvent.type(number, "#dddddd");
    expect(screen.getByText("The text is a little darker than chosen, so that everything can be read.")).toBeVisible();
    expect(inWords({ ground: "lighter", text: "darker", accent: "darker" })).toBe("The background is a little lighter, and the text and the accent a little darker than chosen, so that everything can be read.");
    expect(inWords({})).toBe("");
  });

  it("keeps the hue of a grey, and takes numbers as people write them", async () => {
    render(<LookSettings />);
    await userEvent.click(screen.getByRole("button", { name: "Make your own" }));
    fireEvent.change(screen.getByRole("slider", { name: "Hue" }), { target: { value: "210" } });
    const knob = screen.getByRole("slider", { name: "Strength and lightness" });
    for (let step = 0; step < 11; step += 1) fireEvent.keyDown(knob, { key: "ArrowLeft", shiftKey: true });
    expect(screen.getByRole("slider", { name: "Hue" })).toHaveValue("210");
    expect([hexFrom("ABC"), hexFrom(" #a1b2c3 "), hexFrom("red"), hexFrom("#12345")]).toEqual(["#aabbcc", "#a1b2c3", null, null]);
  });

  it("takes a file in, by hand or dropped, and says what is wrong with another one", async () => {
    const { container } = render(<LookSettings />);
    fireEvent.drop(container.firstElementChild!, { dataTransfer: { files: [file(dune)] } });
    expect(await screen.findByRole("radio", { name: "Dune by Somebody" })).toBeChecked();
    expect(screen.getByText("“Dune” is here, and it is on.")).toBeVisible();
    await userEvent.upload(screen.getByLabelText("A file with a theme"), file('{"name": "Dune"}'));
    expect(await screen.findByText(/This is not a theme that Open Maker can use. The file has no “by”/)).toBeVisible();
    expect(screen.getAllByRole("radio")).toHaveLength(9);
  });

  it("gives the theme as a file", async () => {
    let given: Blob | undefined;
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: (blob: Blob) => ((given = blob), "blob:x"), revokeObjectURL: () => undefined }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { expect(this.download).toBe("morning.theme.json"); });
    render(<LookSettings />);
    await userEvent.click(screen.getByRole("button", { name: "Take this one with you" }));
    expect(click).toHaveBeenCalled();
    expect(readTheme(JSON.parse(await given!.text()))).toEqual(READY.morning);
    click.mockRestore();
  });

  it("shows what a plugin brings", async () => {
    plugins = [{ name: "dunes", installed: true, theme: JSON.parse(dune) }, { name: "threads", installed: true }];
    render(<LookSettings />);
    await userEvent.click(await screen.findByRole("radio", { name: "Dune by Somebody" }));
    await waitFor(() => expect(ground()).toBe(READY.clay!.light.ground));
  });
});
