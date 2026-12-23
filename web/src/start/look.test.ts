import { afterEach, describe, expect, it, vi } from "vitest";
import { applyLook, chooseLook, chosenLook, isDark } from "./look";

const computer = (dark: boolean) => vi.stubGlobal("matchMedia", () => ({ matches: dark, addEventListener: vi.fn() }));

describe("light and dark", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  it("is as the computer has it, until somebody chooses", () => {
    computer(true);
    applyLook();
    expect([chosenLook(), isDark()]).toEqual(["auto", true]);
    chooseLook("light");
    expect([chosenLook(), isDark()]).toEqual(["light", false]);
    chooseLook("auto");
    expect(isDark()).toBe(true);
  });
});
