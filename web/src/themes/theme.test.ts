import { describe, expect, it } from "vitest";
import { READY } from "./ready";
import { asFile, fileName, isName, MAX_BYTES, NoTheme, readFile, readTheme, themeOrNot } from "./theme";

const six = { ground: "#E4EBDA", paper: "#f9fcf3", text: "#1e2a22", accent: "#2a6a45", light: "#f5b82e", grid: "#bccbad" };
const theme = { name: " Dune ", by: "Somebody", light: six, dark: six };
const file = (content: unknown) => new Blob([typeof content === "string" ? content : JSON.stringify(content)]);

// The same rules as in `open_maker/themes.py`, and its tests: `tests/test_themes.py`.
describe("a file with a theme", () => {
  it("is read, and comes out as it went in", async () => {
    const read = await readFile(file(theme));
    expect([read.name, read.by, read.light.ground]).toEqual(["Dune", "Somebody", "#e4ebda"]);
    expect(await readFile(file(asFile(read)))).toEqual(read);
    for (const one of Object.values(READY)) {
      expect(await readFile(file(asFile(one)))).toEqual(one);
      expect(asFile(one).length).toBeLessThan(MAX_BYTES);
    }
  });

  it.each([
    [`${JSON.stringify(theme)}${" ".repeat(MAX_BYTES)}`, /larger than 4 kB/],
    ["", /not readable/],
    ["{", /not readable/],
    ["[]", /has to hold/],
    ["null", /has to hold/],
    [{ ...theme, by: undefined }, /no “by”/],
    [{ ...theme, css: "body{}" }, /may hold only/],
    [{ ...theme, name: "" }, /up to 40/],
    [{ ...theme, name: "x".repeat(41) }, /up to 40/],
    [{ ...theme, name: "<b>Dune</b>" }, /plain words/],
    [{ ...theme, name: "&lt;b&gt;" }, /plain words/],
    [{ ...theme, by: "\u202egnireenignE" }, /plain words/],
    [{ ...theme, light: null }, /has to hold/],
    [{ ...theme, light: { ...six, grid: undefined } }, /no “grid”/],
    [{ ...theme, dark: { ...six, shadow: "#000000" } }, /may hold only/],
    [{ ...theme, dark: { ...six, ground: "red" } }, /not a colour/],
    [{ ...theme, dark: { ...six, ground: "#fff" } }, /not a colour/],
    [{ ...theme, dark: { ...six, ground: "#ffffff\n" } }, /not a colour/],
    [{ ...theme, dark: { ...six, ground: "url(https://example.com)" } }, /not a colour/],
    [{ ...theme, dark: { ...six, ground: ["#ffffff"] } }, /not a colour/],
  ])("is refused when it is anything else: %j", async (content, why) => {
    await expect(readFile(file(content))).rejects.toThrow(why);
    await expect(readFile(file(content))).rejects.toBeInstanceOf(NoTheme);
  });

  it("can't bring fields from elsewhere", () => {
    expect(themeOrNot(JSON.parse(`{"__proto__": ${JSON.stringify(theme)}}`))).toBeNull();
    expect(themeOrNot("Dune")).toBeNull();
    expect(readTheme({ ...theme, name: "Black & White" }).name).toBe("Black & White");
  });

  it("gets a name that a computer takes", () => {
    const called = (name: string) => fileName({ ...READY.clay!, name });
    expect([called("Dune at 7 / 8"), called("Pläne"), called("../.."), called("夕方")]).toEqual(["dune-at-7-8.theme.json", "pla-ne.theme.json", "theme.theme.json", "夕方.theme.json"]);
    expect([isName(" "), isName("Dune"), isName("<i>")]).toEqual([false, true, false]);
  });
});
