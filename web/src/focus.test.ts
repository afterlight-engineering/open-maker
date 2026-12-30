import { expect, it } from "vitest";
import styles from "./open-maker.css?raw";
import adjust from "./components/adjust.css?raw";

it("marks keyboard focus without drawing rings around controls", () => {
  const sheets = import.meta.glob("./**/*.css", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
  for (const [path, css] of Object.entries(sheets)) {
    const rules = css.match(/[^{}]*:focus[^{}]*\{[^}]*\}/g) ?? [];
    for (const rule of rules) {
      expect(rule, path).not.toMatch(/outline:(?!\s*(?:none|0|2px solid Highlight))|box-shadow:\s*0 0 0 /);
    }
  }
  expect(styles).not.toMatch(/:focus-visible[^{}]*\{[^}]*box-shadow:\s*inset 0 -/);
  expect(styles).toMatch(/button:focus-visible[^{}]*\{[^}]*background-color:/);
  expect(adjust).toMatch(/\.slide:has\([^)]*:focus-visible[^)]*\) > i \{[^}]*scale:/);
});

it("keeps a system focus indicator when forced colours hide shadows", () => {
  expect(styles).toMatch(/@media \(forced-colors: active\)\s*\{[^}]*:focus-visible[^}]*Highlight/);
});
