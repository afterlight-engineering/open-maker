import { build } from "vite";

/** What stands in the files of `npm run build:try`. */
it("has no server behind it, and takes everything from its own address", async () => {
  const made = await build({ root: ".", configFile: "vite.try.config.js", base: "/open-maker/try/", logLevel: "silent", build: { write: false } });
  const files = (made as unknown as { output: { fileName: string; code?: string; source?: string | Uint8Array }[] }).output;
  const text = (ending: string) => files.filter(({ fileName }) => fileName.endsWith(ending)).map(({ code, source }) => String(code ?? source)).join("\n");
  const [page, code] = [text(".html"), text(".js")];
  expect(code).not.toMatch(/["'`]\/api\//);
  expect(code).not.toMatch(/\beval\(|new Function\(|WebAssembly/);
  expect(page.match(/(?:src|href)="(?!data:)[^"]*"/g)?.filter((one) => !/"\/open-maker\/try(\/|")/.test(one))).toEqual([]);
  expect(page).not.toMatch(/<script(?![^>]*src=)/);
  expect(page).toContain('<a href="/open-maker/try">Load it again</a>');
  expect(page).toMatch(/src="\/open-maker\/try\/old\.js"/);
  expect(files.map(({ fileName }) => fileName)).toEqual(expect.arrayContaining(["designs.json", "old.js"]));
}, 60_000);
