import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import type { BuiltRevision, Mesh } from "../api/types";
import { size } from "../lib/sizes";
import { massOf } from "./mass";
import { asOne, piecesOf } from "./pieces";
import type { SceneProps } from "./Scene";
import { cornersAs, placed, spreadAs, waysToStand } from "./skin";
import { both, box, cone, cup, lamp, phoneStand, washer } from "./testing/shapes";
import { thingsFor, type Kind } from "./things";
import { answer, bodyOf, DESK, easiest, type Ground, type Thing } from "./tip";
import { useTryIt, type Given } from "./useTryIt";
import { printedIn, weigh } from "./weight";
import { helps, result, type Push } from "./words";

/** All of it, as the page does it, pushed at the top to where it tips most easily. */
function tried(mesh: Mesh, { kind, share = 1, towards, ground = DESK }: { kind?: Kind; share?: number; towards?: number; ground?: Ground } = {}) {
  const pose = waysToStand(mesh)[0]!;
  const { grams, centre } = weigh(mesh);
  const things: Thing[] = kind ? [thingsFor(mesh, pose)[kind]!] : [];
  const body = bodyOf({ corners: cornersAs(mesh, pose), grams, centre: placed(centre, pose), spread: spreadAs(massOf(mesh).spread, pose) }, things);
  const easy = easiest(body);
  const at = [body.centre[0], body.centre[1], share * body.top] as const;
  const push: Push = { answer: answer(body, ground, at, towards ?? easy.towards), at, towards: towards ?? easy.towards, any: easy.any && towards === undefined };
  return { body, things, push, says: result(push, body, things), help: helps(push, body, things) };
}

const block = (wide: number, foot = wide) => both(box(foot, 60, 4, [-foot / 2, -30, 0]), box(wide, 60, 96, [-wide / 2, -30, 4.0001]));

describe("the words", () => {
  it("say what a push does, where and with how much", () => {
    expect(tried(lamp()).says).toMatch(/^It tips to the right when you push the top with about \d+ g\.$/);
    expect(tried(lamp(), { towards: Math.PI / 2 }).says).toMatch(/^It tips to the back when you push the top/);
    expect(tried(cone(20, 80)).says).toMatch(/^It tips when you push the top with about \d+ g\.$/); // to every side alike
    expect(tried(block(20)).says).toMatch(/^It tips to the (left|right) when/);
    expect(tried(box(40, 40, 40)).says).toMatch(/^It slides away before it tips, when you push the top with about 8 g\.$/); // 20.6 g · 0.4
    expect(tried(block(20), { share: 0.2 }).says).toMatch(/^It slides away before it tips, when you push it low down/);
    expect(tried(lamp(400)).says).toBe("It falls over by itself, to the right, because its weight lies beyond its foot.");
    expect(tried(phoneStand(), { kind: "phone" }).says).toMatch(/^With a phone on it, it tips to the back when you push the top with about \d+ g\.$/);
  });

  it("say what would help, and that much it helps", () => {
    const { help, push } = tried(block(20));
    expect(help?.says).toBe("A foot 20 mm wider would take about twice as much.");
    expect(help?.wish).toBe("Make its foot 20 mm wider, half of it on the left and half on the right, so that it doesn’t tip over so easily. Leave everything else as it is.");
    const wider = tried(block(20, 40)).push.answer.over / push.answer.over;
    expect(wider).toBeGreaterThan(1.7);
    expect(wider).toBeLessThan(2.4);
    expect(tried(lamp()).help?.says).toMatch(/^A foot \d+ mm longer to the right would/);
    expect(tried(lamp(400)).help?.says).toMatch(/^A foot \d+ mm longer to the right would keep it standing\.$/);
    expect(tried(phoneStand(), { kind: "phone" }).help?.wish).toContain("so easily with a phone on it.");
    expect(tried(washer(40, 30, 10)).help).toBeNull(); // it slides anyway
  });

  it("never say what it carries, whether it breaks, or that it is safe", () => {
    for (const mesh of [lamp(), lamp(300), lamp(400), cone(20, 80), cup(70, 95, 3), phoneStand(), block(20), washer(40, 30, 10)]) {
      for (const share of [1, 0.5, 0.1]) {
        for (const towards of [undefined, 0, 1, 2.5, 4]) {
          for (const ground of [DESK, { friction: 3 }]) {
            const { says, help } = tried(mesh, { share, ground, ...(towards === undefined ? {} : { towards }) });
            expect(`${says} ${help?.says} ${help?.wish}`).not.toMatch(/carr(y|ies)|holds?\b|bear|break|bend|snap|strong|strength|safe|secure|sturdy|load|NaN|Infinity/i);
          }
        }
      }
    }
  });
});

describe("what stands on it", () => {
  it("a phone leans in its stand, and in nothing without a slot", () => {
    const { things } = tried(phoneStand(), { kind: "phone" });
    expect(Math.min(...things[0]!.corners.map(([, , z]) => z))).toBeGreaterThan(7); // the slot begins at 8 mm
    for (const mesh of [cup(70, 95, 3), box(40, 40, 40), lamp()]) expect(thingsFor(mesh, waysToStand(mesh)[0]!).phone).toBeUndefined();
  });

  it("makes a stand heavier, and easier to tip", () => {
    const [alone, both] = [tried(phoneStand()), tried(phoneStand(), { kind: "phone" })];
    expect(both.body.grams - alone.body.grams).toBeCloseTo(177, 6);
    expect(both.push.answer.over / both.body.grams).toBeLessThan((0.8 * alone.push.answer.over) / alone.body.grams);
  });

  it("pens stand in what is deep, and a pot is full of soil up to its rim", () => {
    const pot = cup(80, 60, 5);
    const found = thingsFor(pot, waysToStand(pot)[0]!);
    expect(found.pens).toMatchObject({ says: "three pens in it", grams: 3 * 5.6 });
    const full = Math.PI * 3.5 ** 2 * 5.5 * 0.81; // cm³ · g per cm³
    expect(found.plant!.grams).toBeGreaterThan(0.7 * full);
    expect(found.plant!.grams).toBeLessThan(1.15 * full);
    expect(thingsFor(washer(40, 30, 10), waysToStand(washer(40, 30, 10))[0]!)).toEqual({});
  });
});

/** Two blocks over each other. The upper one is on a hinge at the right edge of the lower one. */
const hinged = (): Mesh => {
  const mesh = both(box(40, 40, 20, [-20, -20, 0]), box(40, 40, 20, [-20, -20, 20]));
  const part = { triangles: 24 / 2, size_mm: [40, 40, 20], lies_on: "bottom", opens: null };
  const each = mesh.indices.length / 6;
  return { ...mesh, parts: [{ ...part, name: "Box", triangles: each }, { ...part, name: "Lid", triangles: each, on: "Box", bends: { label: "Lid", round: [[20, 0, 20], [20, 10, 20]], from: 0, to: 180, at: 0 } }] };
};

describe("a design in several parts", () => {
  it("moves as one, with its joints as they are", () => {
    const shut = massOf(asOne(piecesOf(hinged(), [0, 0])));
    expect(shut.centre.map(Math.round)).toEqual([0, 0, 20]);
    expect(shut.volume).toBeCloseTo(2 * 32000, 3);
    const open = massOf(asOne(piecesOf(hinged(), [0, 180]))); // the lid lies beside it, upside down
    expect(open.centre.map(Math.round)).toEqual([20, 0, 10]);
  });

  it("is as heavy as what each part is printed in", () => {
    const parts = [{ name: "Box" }, { name: "Lid" }];
    expect(printedIn(parts, { material: "PLA", parts: { Lid: { material: "PETG", density: 1.3 } } })).toEqual({ dense: "1.24 1.3", called: "" });
    expect(printedIn(parts, { material: "PETG" })).toEqual({ dense: "1.27 1.27", called: " in PETG" });
    expect(printedIn(undefined, {})).toEqual({ dense: "1.24", called: " in PLA" });
  });
});

describe("the card", () => {
  const ROOM = { left: 0, right: 0, top: 44, bottom: 80 };
  const built = (mesh: Mesh, number = 1): BuiltRevision => ({ kind: "one", revision: `one/${number}`, mesh });
  function Bar({ of, onRoom, ...given }: { of: BuiltRevision; onRoom?: (bottom: number, moved: boolean) => void } & Partial<Given>) {
    const { open, card, button, room, moved } = useTryIt(of, { room: ROOM, ...given });
    onRoom?.(room.bottom, moved !== null);
    return <>{open ? card : button}</>;
  }
  const start = () => userEvent.click(screen.getByRole("button", { name: "Push it" }));
  const card = () => screen.queryByRole("region", { name: "Push it" });

  it("takes the place of the bar, says it is an estimate, and goes with Escape", async () => {
    const seen = vi.fn();
    render(<Bar of={built(block(20))} onRoom={seen} />);
    expect(seen).toHaveBeenLastCalledWith(80, false);
    await start();
    expect(card()).toHaveFocus();
    expect(card()).toHaveTextContent(/It tips when|It tips to the/);
    expect(card()).toHaveTextContent(/It weighs about \d+ to \d+ g in PLA\. Our estimate, not a test\./);
    expect(seen).toHaveBeenLastCalledWith(80 + 3 * size("--tool"), true);
    await userEvent.keyboard("{Escape}");
    expect(card()).toBeNull();
    expect(screen.getByRole("button", { name: "Push it" })).toHaveFocus();
    expect(seen).toHaveBeenLastCalledWith(80, false);
  });

  it("asks for what would help, and says how it is once that is there", async () => {
    const ask = vi.fn();
    const { rerender } = render(<Bar of={built(block(20))} onAsk={ask} />);
    await start();
    await userEvent.click(screen.getByRole("button", { name: "Ask for it" }));
    expect(ask).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/^Make its foot 20 mm wider/));
    rerender(<Bar of={built(block(20))} rests />);
    expect(card()).toBeNull();
    expect(screen.getByRole("button", { name: "Push it" })).toBeDisabled();
    rerender(<Bar of={built(box(80, 80, 40), 2)} onAsk={ask} />);
    expect(card()).toHaveTextContent(/It slides away before it tips/);
    expect(screen.queryByRole("button", { name: "Ask for it" })).toBeNull();
  });

  it("stays while a size is moved, and goes with another design and when the parts are pulled apart", async () => {
    const one = built(block(20));
    const { rerender } = render(<Bar of={one} />);
    await start();
    rerender(<Bar of={one} seen={null} />);
    expect(card()).toBeVisible();
    rerender(<Bar of={{ ...one, kind: "two" }} />);
    expect(card()).toBeNull();
    rerender(<Bar of={one} />);
    expect(card()).toBeNull(); // it doesn't come back by itself
    const parts = { bent: [0], apartOrOpen: true, close: vi.fn() };
    rerender(<Bar of={one} parts={parts} />);
    await start();
    expect(parts.close).toHaveBeenCalled();
    expect(card()).toBeNull();
  });

  it("offers what finds a place, puts a phone on its stand by itself, and never turns a design unasked", async () => {
    vi.useFakeTimers();
    const press = (name: string) => act(() => screen.getByRole("button", { name }).click());
    const wait = () => act(() => vi.advanceTimersByTime(600));
    const { unmount } = render(<Bar of={built(phoneStand())} />);
    press("Push it");
    wait();
    expect(screen.getByRole("button", { name: "A phone" })).toHaveAttribute("aria-pressed", "true");
    expect(card()).toHaveTextContent("With a phone on it, it tips");
    press("A phone");
    expect(card()).not.toHaveTextContent("With a phone");
    unmount();
    const { vertices, indices } = phoneStand();
    const lying = { vertices: vertices.map((_, at) => (at % 3 === 0 ? vertices[at + 2]! : at % 3 === 1 ? vertices[at]! : -vertices[at - 2]!)), indices };
    render(<Bar of={built(lying)} />);
    press("Push it");
    wait();
    expect(screen.getByRole("button", { name: "A phone" })).toHaveAttribute("aria-pressed", "false");
    press("A phone");
    wait();
    expect(screen.getByRole("button", { name: "A phone" })).toHaveAttribute("aria-pressed", "true");
    vi.useRealTimers();
  });

  it("reckons with the ground and the things that a room brings", async () => {
    const things: Thing[] = [{ id: "mug", says: "a mug on it", grams: 300, centre: [0, 0, 120], corners: [[0, 0, 140]] }];
    const smooth: Ground = { friction: 0.05 };
    render(<Bar of={built(block(20))} things={things} ground={smooth} />);
    await start();
    expect(card()).toHaveTextContent(/With a mug on it, it slides away before it tips/);
    expect(screen.queryByRole("button", { name: "Pens" })).toBeNull();
  });

  it("says on its button and on its card what it is for, with the mouse or with a finger", async () => {
    render(<Bar of={built(block(20))} />);
    expect(screen.getByRole("button", { name: "Push it" })).toHaveAttribute("data-hint", "See if it tips over");
    await start();
    expect(card()).toHaveTextContent("See if it tips over: hold it with the mouse and push.");
    await userEvent.keyboard("{Escape}");
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query === "(pointer: coarse)", addEventListener: vi.fn(), removeEventListener: vi.fn() }));
    await start();
    expect(card()).toHaveTextContent("See if it tips over: push it with your finger.");
    vi.unstubAllGlobals();
  });

  it("a hand shows each time how it goes, once, until somebody has pushed one", () => {
    vi.useFakeTimers();
    window.localStorage.clear();
    let scene: SceneProps | undefined;
    function Shows() {
      const { open, card, button, scene: seen } = useTryIt(one, { room: ROOM });
      scene = (seen as ReactElement<SceneProps> | null)?.props;
      return <>{open ? card : button}</>;
    }
    const one = built(block(20));
    const press = (name: string) => act(() => screen.getByRole("button", { name }).click());
    const wait = () => act(() => vi.advanceTimersByTime(600));
    render(<Shows />);
    for (const already of [false, true]) {
      press("Push it");
      expect(scene!.shows).toBe(already); // at first it still looks for what may stand on it
      wait();
      expect(scene!.shows).toBe(true);
      act(() => scene!.onShown());
      expect(scene!.shows).toBe(false);
      expect(card()).toHaveTextContent("See if it tips over"); // it was not a push of theirs
      press("Done");
    }
    press("Push it");
    wait();
    act(() => scene!.onPushed(1, 0));
    expect(scene!.shows).toBe(false);
    expect(card()).not.toHaveTextContent("See if it tips over");
    press("Done");
    press("Push it");
    wait();
    expect(scene!.shows).toBe(false);
    window.localStorage.clear();
    vi.useRealTimers();
  });
});
