import { render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Notices, useNotices } from "./notices";
import type { Listed } from "./useShell";

const tray: Listed = { id: "tray-1", title: "Tray 1", versions: 1, shown: 1, busy: false, changed_at: "", root: "first", path: "", archived: false, size_mm: null, news: false };

beforeEach(() => window.localStorage.clear());
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("a notice", () => {
  const notices: [string, string | undefined][] = [];
  const allow = (permission: string) =>
    vi.stubGlobal("Notification", class {
      static permission = permission;
      static requestPermission = () => Promise.resolve(permission);
      constructor(title: string, more?: { body?: string }) {
        notices.push([title, more?.body]);
      }
    });
  const watch = () => renderHook((given: Listed[]) => useNotices(given, vi.fn()), { initialProps: [{ ...tray, busy: true }] });
  beforeEach(() => void (notices.length = 0));

  it("comes once, when a design is ready and the window isn't in front", () => {
    allow("granted");
    window.localStorage.setItem("open-maker.notices", "yes");
    vi.spyOn(document, "hasFocus").mockReturnValue(false);
    const { rerender } = watch();
    expect(notices).toEqual([]);
    rerender([{ ...tray, busy: false, versions: 2 }]);
    rerender([{ ...tray, busy: false, versions: 2 }]);
    expect(notices).toEqual([["Tray 1", "Version 2 is ready."]]);
    rerender([{ ...tray, busy: true, versions: 2 }]);
    rerender([{ ...tray, busy: false, versions: 2 }]);
    expect(notices.at(-1)).toEqual(["Tray 1", "Your AI is done, without a new version."]);
  });

  it("doesn't come to somebody who is looking, or who never asked for it", () => {
    allow("granted");
    const focus = vi.spyOn(document, "hasFocus").mockReturnValue(false);
    watch().rerender([{ ...tray, versions: 2 }]);
    window.localStorage.setItem("open-maker.notices", "yes");
    focus.mockReturnValue(true);
    watch().rerender([{ ...tray, versions: 2 }]);
    expect(notices).toEqual([]);
  });

  it("is only switched on when the computer allows it", async () => {
    allow("denied");
    render(<Notices />);
    const box = screen.getByRole("checkbox", { name: /Tell me when a design is ready/ });
    await userEvent.click(box);
    expect(await screen.findByText(/are not allowed on this computer/)).toBeVisible();
    expect(box).not.toBeChecked();
  });
});
