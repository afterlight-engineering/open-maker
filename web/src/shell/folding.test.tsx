import { act, fireEvent, render, screen } from "@testing-library/react";
import { useState, type ReactNode, type Ref } from "react";
import { describe, expect, it, vi } from "vitest";
import { Window } from "./Window";

/** What the border tells about the list's width. A test says when, because a busy computer tells it late. */
let tells: (width: number) => void = () => undefined;
vi.mock("react-resizable-panels", () => ({
  Group: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  Separator: () => <div />,
  Panel: ({ children, onResize, panelRef }: { children: ReactNode; onResize?: (size: { inPixels: number }) => void; panelRef?: Ref<unknown> }) => {
    if (onResize) tells = (inPixels) => onResize({ inPixels });
    if (panelRef && "current" in panelRef) panelRef.current = { collapse: () => undefined, resize: () => undefined };
    return <div>{children}</div>;
  },
}));

const nothing = () => undefined;
function Shown() {
  const [folded, setFolded] = useState(false);
  return <Window shell={{ folded, over: false, onFold: () => setFolded((is) => !is) }} bar={null} list={<p>The list</p>} designOpen={false} onNew={nothing} onDesigns={nothing} onSettings={nothing}><p>The page</p></Window>;
}

describe("the list", () => {
  it("stays open when its width is told late", () => {
    vi.useFakeTimers({ toFake: ["performance"] });
    render(<Shown />);
    const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
    act(() => tells(264));
    press("Fold the list away");
    press("Show the list");
    vi.advanceTimersByTime(900); // the computer is busy
    act(() => tells(0)); // from when it was away
    expect(screen.getByRole("button", { name: "Fold the list away" })).toBeVisible();
    act(() => tells(264));
    act(() => tells(0)); // and now somebody draws it shut
    expect(screen.getByRole("button", { name: "Show the list" })).toBeVisible();
    vi.useRealTimers();
  });
});
