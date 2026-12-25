import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Box3, Vector3 } from "three";
import type { BuiltRevision, Filament } from "../api/types";
import type { Parts } from "../parts";
import { asText, boughtIn, calledInWords, needsOf } from "./needs";
import type { Said, Step } from "./said";
import { StepLine } from "./StepLine";
import { StepsCard } from "./StepsCard";
import { useSteps } from "./useSteps";
import { turned } from "../parts";
import { lasts, standing, Walk } from "./walk";

const step = (more: Partial<Step>): Step => ({ do: "put", parts: [0], from: null, says: "", careful: "", needs: [], ...more });
const block = (low: [number, number, number], high: [number, number, number]) => new Box3(new Vector3(...low), new Vector3(...high));
const screws = (number: number) => ({ what: "Screw", size: "M3 × 12", number, tool: false });
const key = { what: "Hex key", size: "", number: 1, tool: true };

/** A foot at z = 4, a post that comes from above, a knob that is screwed in from the right, and a sole under all of it. */
const boxes = [block([0, 0, 4], [40, 40, 10]), block([10, 10, 8], [20, 20, 50]), block([20, 10, 30], [30, 20, 40]), block([0, 0, 0], [40, 40, 4])];
const STEPS = [
  step({ says: "Stand the foot on the table." }),
  step({ do: "slide", parts: [1], from: [0, 0, 30], says: "Slide the post in." }),
  step({ do: "screw", parts: [2], from: [20, 0, 0], says: "Turn the knob in.", careful: "Not too tight.", needs: [screws(1), key] }),
  step({ do: "fasten", parts: [1], says: "Fix the post.", needs: [screws(4), key] }),
  step({ do: "glue", parts: [3], from: [0, 0, -25], says: "Glue the sole under it." }),
];
const corner = (at: number, part: number, still = false) => new Vector3().applyMatrix4(standing(STEPS, boxes, 0, at, still).poses[part]!).toArray().map((one) => Math.round(one * 100) / 100 + 0);
const during = (now: number, seconds: number) => now + seconds / lasts(STEPS[now]!);

describe("where the parts are", () => {
  it("lets what is there stand on the table, and shows only what has come", () => {
    expect(standing(STEPS, boxes, 0, 1).there).toEqual([true, false, false, false]);
    expect(corner(1, 0)).toEqual([0, 0, -4]); // its sole is still missing
    expect(standing(STEPS, boxes, 0, 3).there).toEqual([true, true, true, false]);
    expect([0, 1, 2, 3].map((part) => corner(5, part))).toEqual(Array(4).fill([0, 0, 0]));
  });

  it("shows a part beside the design first, and then it goes to its place", () => {
    expect([0.1, 0.5].map((seconds) => corner(during(1, seconds), 1)[2])).toEqual([26, 26]);
    expect(corner(during(1, 1.25), 1)[2]).toBe(11); // halfway
    expect(corner(during(1, 2), 1)[2]).toBe(-4);
    expect(corner(during(1, 0.1), 1, true)[2]).toBe(-4); // for whoever wants nothing to move it is there at once
  });

  it("turns what is screwed in, around its own middle", () => {
    const middle = boxes[2]!.getCenter(new Vector3());
    const pose = standing(STEPS, boxes, 0, during(2, 0.8)).poses[2]!;
    const there = middle.clone().applyMatrix4(pose);
    expect([there.y, there.z]).toEqual([expect.closeTo(middle.y), expect.closeTo(middle.z - 4)]);
    expect(new Vector3(0, 0, 1).transformDirection(pose).z).toBeLessThan(0.99);
  });

  it("brings a part in along the slant it goes in at", () => {
    const slanted = [step({ says: "Stand the lamp on the table." }), step({ do: "press", parts: [1], from: [30, 10, 0], says: "Press the holder in." })];
    const sides = [block([0, 0, 0], [40, 40, 10]), block([36, 10, 2], [46, 20, 8])];
    const at = (seconds: number) => new Vector3().applyMatrix4(standing(slanted, sides, 0, 1 + seconds / lasts(slanted[1]!)).poses[1]!).toArray().map((one) => Math.round(one * 100) / 100 + 0);
    expect([at(0.1), at(1.25), at(2.4)]).toEqual([[30, 10, 0], [15, 5, 0], [0, 0, 0]]); // halfway it is halfway along the line
  });

  it("lifts the design while something comes from below, and nothing comes up through the table", () => {
    const early = standing(STEPS, boxes, 0, during(4, 0.2));
    expect([early.there[3], corner(during(4, 0.2), 0)[2]! > -4]).toEqual([false, true]);
    expect([standing(STEPS, boxes, 0, during(4, 0.5)).there[3], corner(during(4, 0.5), 0), corner(during(4, 0.5), 3)]).toEqual([true, [0, 0, 25], [0, 0, 0]]);
    expect(corner(during(4, 2), 3)).toEqual([0, 0, 25]);
    expect(corner(5, 0)).toEqual([0, 0, 0]);
  });
});

describe("going along the steps", () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance"] }));
  afterEach(() => vi.useRealTimers());
  const pass = (seconds: number) => act(() => void vi.advanceTimersByTime(seconds * 1000));
  const total = STEPS.slice(1).reduce((sum, one) => sum + lasts(one), 0);

  it("shows one step once, or all of them to the end, and stops where one says", () => {
    const walk = new Walk(STEPS, false);
    walk.enter();
    pass(1);
    expect([walk.at, walk.seen]).toEqual([1, 1]);
    walk.onward(1);
    pass(1);
    expect(walk.at).toBeGreaterThan(1.2);
    pass(5);
    expect(walk.at).toBe(2);
    walk.play();
    walk.onward(1); // it goes on playing from there
    pass(total + 2);
    expect(walk.at).toBe(5);
    walk.play(); // from the beginning again
    pass(1);
    walk.pause();
    const rests = walk.at;
    pass(5);
    expect([walk.at, rests > 1 && rests < 2]).toEqual([rests, true]);
    walk.onward(-1);
    expect(walk.at).toBe(1);
    walk.stop();
  });

  it("takes its time for a long sentence, and goes at once where nothing should move", () => {
    expect(lasts(step({ says: "word ".repeat(20) }))).toBeGreaterThan(5);
    const walk = new Walk(STEPS, true);
    walk.enter();
    walk.go(3);
    expect(walk.at).toBe(3);
    walk.stop();
  });

  it("lights up what something bought holds, only while that is done", () => {
    const walk = new Walk(STEPS, false);
    walk.pull(3.5);
    expect(walk.holds).toBe(1);
    walk.pull(4);
    expect(walk.holds).toBeNull();
    walk.stop();
  });

  it("says from which side a part comes while it comes, and not from above or below", () => {
    const walk = new Walk(STEPS, false);
    expect(walk.faces).toBeNull(); // the foot stands there
    walk.pull(1.5);
    expect(walk.faces).toBeNull(); // the post comes from above
    walk.pull(2.5);
    expect(walk.faces?.toArray()).toEqual([20, 0, 0]); // the knob from the right
    walk.pull(3);
    expect(walk.faces).toBeNull(); // in its place
    walk.stop();
  });

  it("turns the eye round to a side that it doesn't see, softly, and leaves it there", () => {
    const at = new Vector3(0, 0, 0);
    const eye = new Vector3(0, 0, 100); // in front
    const behind = new Vector3(10, 0, -10);
    expect(turned(at, eye.clone(), new Vector3(30, 0, 10), 0.016)).toBe(false); // a side it sees
    expect(turned(at, eye.clone(), new Vector3(0, 30, 0), 0.016)).toBe(false); // from above
    let frames = 0;
    while (turned(at, eye, behind, 0.016) && frames < 1000) frames += 1;
    const looks = new Vector3(eye.x, 0, eye.z).normalize();
    expect([frames > 10, Math.round((Math.acos(looks.dot(behind.clone().normalize())) * 180) / Math.PI), Math.round(eye.length())]).toEqual([true, 35, 100]);
    expect(turned(at, eye, behind, 0.016)).toBe(false); // there it stays
    const still = new Vector3(0, 0, 100);
    expect([turned(at, still, behind, 0.016, true), turned(at, still, behind, 0.016, true)]).toEqual([true, false]); // at once
  });

  it("steps back as far as the parts come from, once and softly", () => {
    const whole = boxes.reduce((sum, box) => sum.union(box), new Box3());
    const walk = new Walk(STEPS, false);
    expect(walk.stand(boxes, whole).far).toBe(1);
    walk.enter();
    pass(1);
    const far = walk.stand(boxes, whole).far;
    walk.pull(3.4);
    expect([far > 1.1, walk.stand(boxes, whole).far]).toEqual([true, far]);
    walk.leave();
    pass(1);
    expect([walk.at, walk.stand(boxes, whole).far]).toEqual([5, 1]);
  });

  it("goes with the line and its buttons, and with the arrows", async () => {
    const walk = new Walk(STEPS, true);
    render(<StepLine walk={walk} onDone={vi.fn()} />);
    const line = screen.getByRole("slider", { name: "Where you are" });
    expect(screen.getByRole("button", { name: "One step back" })).toBeDisabled();
    act(() => screen.getByRole("button", { name: "One step on" }).click());
    expect(line).toHaveAttribute("aria-valuetext", "Step 2 of 5");
    act(() => line.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true })));
    expect(line).toHaveValue("3");
    act(() => walk.play());
    expect(screen.getByRole("button", { name: "Pause" })).toBeEnabled();
    act(() => walk.stop());
  });
});

describe("what one needs", () => {
  const lilac = { maker: "Bambu Lab", line: "PLA Matte", name: "Lilac" } as Filament;
  const groups = needsOf(STEPS, [{ name: "Foot" }, { name: "Post" }], (part) => (part === "Foot" ? lilac : undefined));

  it("counts together what several steps use, a tool once, and says of what each part is", () => {
    expect(groups).toEqual([["To buy", ["5 × Screw, M3 × 12"]], ["Tools", ["Hex key"]], ["To print", ["Foot: Bambu Lab · PLA Matte · Lilac", "Post"]]]);
    expect(needsOf([step({})], [{ name: "Foot" }], () => undefined).map(([says]) => says)).toEqual(["To print"]);
  });

  it("has what is bought among what one buys, once, and not among what one prints", () => {
    const light = { name: "Light", bought: "Battery LED puck light, 71 mm" };
    expect(needsOf(STEPS, [{ name: "Foot" }, light, { name: "Post" }], () => lilac)).toEqual([
      ["To buy", ["1 × Battery LED puck light, 71 mm", "5 × Screw, M3 × 12"]],
      ["Tools", ["Hex key"]],
      ["To print", ["Foot: Bambu Lab · PLA Matte · Lilac", "Post: Bambu Lab · PLA Matte · Lilac"]],
    ]);
    const said = [step({ needs: [{ what: "Battery LED puck light, 71 mm", size: "", number: 1, tool: false }] })];
    expect(needsOf(said, [light], () => undefined)).toEqual([["To buy", ["1 × Battery LED puck light, 71 mm"]]]); // the AI named it as well
  });

  it("counts what is bought twice", () => {
    const charger = (name: string) => ({ name, bought: "Apple MagSafe charger" });
    expect(needsOf([step({})], [{ name: "Base" }, charger("Left: MagSafe charger"), charger("Right: MagSafe charger")], () => undefined)[0]).toEqual(["To buy", ["2 × Apple MagSafe charger"]]);
  });

  it("is a text that one can take along", () => {
    expect(asText("Lamp", 2, groups)).toBe("What you need for Lamp, version 2\n\nTo buy\n5 × Screw, M3 × 12\n\nTools\nHex key\n\nTo print\nFoot: Bambu Lab · PLA Matte · Lilac\nPost\n");
  });
});

describe("the list", () => {
  const names = ["Foot", "Post", "Knob", "Sole"];
  const card = (version: number | null, steps = STEPS) => {
    const [onAsk, onClose, walk] = [vi.fn(), vi.fn(), new Walk(steps, true)];
    const { rerender } = render(<StepsCard steps={{ open: true, show: vi.fn(), said: { steps, version }, trouble: "", version: 3, names, walk, parts: { list: names.map((name) => ({ name })) } as unknown as Parts }} right={0} rests={false} onClose={onClose} title="Lamp" filament={() => undefined} onAsk={onAsk} />);
    return { onAsk, onClose, walk, rerender };
  };

  it("says each step with its warning and what it takes, and a press shows it", async () => {
    const { walk, onClose } = card(3);
    expect(screen.queryByText(/version/)).toBeNull();
    const row = screen.getByRole("button", { name: /Turn the knob in/ });
    expect(row).toHaveTextContent("3Turn the knob in. Not too tight.1 × Screw, M3 × 12 · Hex key");
    await userEvent.click(row);
    expect([walk.at, row.getAttribute("aria-current")]).toEqual([3, "step"]);
    walk.stop();
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });

  it("says that the steps are from an older version, and one press asks for new ones", async () => {
    const { onAsk } = card(1);
    expect(screen.getByText(/These steps are from version 1/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Bring them up to date" }));
    expect(onAsk).toHaveBeenCalledExactlyOnceWith(expect.stringContaining("Bring the steps for putting it together up to date"));
  });

  it("names the parts where nobody has written anything, and offers to have it written", async () => {
    const { onAsk } = card(null, [step({ parts: [0] }), step({ parts: [1, 2], from: [0, 0, 9] })]);
    expect(screen.getByRole("button", { name: /Post, Knob/ })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Let my AI write it" }));
    expect(onAsk).toHaveBeenCalledOnce();
  });

  it("calls a part by its short label, with its group beside it, and keeps the name for what was written", () => {
    const steps = [step({ parts: [0] }), step({ parts: [1, 2], from: [0, 0, 9] }), step({ parts: [3], from: [9, 0, 0], says: "Slide in Left: MagSafe stand." })];
    const list = [{ name: "Lamp base", group: "Lamp" }, { name: "Left: Phone spacer", label: "Phone spacer", group: "Left side" }, { name: "Right: Phone spacer", label: "Phone spacer", group: "Right side" }, { name: "Left: MagSafe stand, any phone", label: "MagSafe stand", group: "Left side" }];
    render(<StepsCard steps={{ open: true, show: vi.fn(), said: { steps, version: null }, trouble: "", version: 3, names: list.map(({ name }) => name), walk: new Walk(steps, true), parts: { list } as unknown as Parts }} right={0} rests={false} onClose={vi.fn()} title="Lamp" filament={() => undefined} onAsk={vi.fn()} />);
    expect(screen.getByRole("button", { name: /^1/ })).toHaveTextContent(/^1Lamp base$/); // no label, so its own name and no group
    expect(screen.getByRole("button", { name: /^2/ })).toHaveTextContent("2Phone spacer Left side, Phone spacer Right side");
    expect(screen.getByRole("button", { name: /^3/ })).toHaveTextContent("3Slide in Left: MagSafe stand.");
    expect(needsOf([step({})], list, () => undefined)).toEqual([["To print", ["Lamp base", "Phone spacer (Left side)", "Phone spacer (Right side)", "MagSafe stand (Left side)"]]]);
    expect(calledInWords({ name: "Puck light", label: "Puck light" })).toBe("Puck light");
  });

  it("marks what is bought: under a heading, with a cart and what it is, and as a ring on the line", () => {
    const steps = [step({ parts: [0] }), step({ parts: [1], from: [0, 0, 9] }), step({ parts: [2], from: [0, 0, 20] }), step({ parts: [3], from: [9, 0, 0], says: "Press the charger into its pocket." })];
    const list = [{ name: "Base" }, { name: "Stand" }, { name: "Puck light", bought: "Battery LED puck light, 71 mm" }, { name: "Charger", bought: "Apple MagSafe charger" }];
    const walk = new Walk(steps, true);
    render(<StepsCard steps={{ open: true, show: vi.fn(), said: { steps, version: null }, trouble: "", version: 3, names: list.map(({ name }) => name), walk, parts: { list } as unknown as Parts }} right={0} rests={false} onClose={vi.fn()} title="Lamp" filament={() => undefined} onAsk={vi.fn()} />);
    expect(screen.getAllByText("Bought parts")).toHaveLength(1); // once, above both
    expect(screen.getByRole("button", { name: /^3Puck light/ })).toHaveTextContent("3Puck light Bought part: Battery LED puck light, 71 mm");
    expect(screen.getByRole("button", { name: /^4Press the charger/ })).toHaveTextContent("Bought part: Apple MagSafe charger");
    expect(screen.getByRole("button", { name: /^2Stand/ })).not.toHaveTextContent("Bought");
    expect(boughtIn(step({ do: "fasten", parts: [2] }), list)).toEqual([]); // fastening with it moves nothing
    const { container } = render(<StepLine walk={walk} onDone={vi.fn()} bought={steps.map((one) => boughtIn(one, list).length > 0)} />);
    expect([...container.querySelectorAll(".slide > em")].map((one) => one.hasAttribute("data-bought"))).toEqual([false, false, true, true]);
  });

  it("can be copied", async () => {
    const user = userEvent.setup();
    card(3);
    await user.click(screen.getByRole("button", { name: "What you need" }));
    await user.click(screen.getByRole("button", { name: "Copy" }));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeVisible();
    expect(await navigator.clipboard.readText()).toContain("5 × Screw, M3 × 12");
  });
});

describe("the steps of the open design", () => {
  const parts = { list: [{ name: "Foot" }, { name: "Post" }], lit: 1, hidden: new Set([1]), apart: 0.5 } as unknown as Parts;
  const built = (number: number, design = "a") => ({ kind: design, revision: `${design}/${number}`, mesh: { vertices: [], indices: [] }, of: { design, number } }) as unknown as BuiltRevision;
  const answers = (said: Said) => vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify({ ok: true, data: said })));
  afterEach(() => vi.restoreAllMocks());

  it("are asked for when somebody opens them, and again when an AI was at work or the version is another one", async () => {
    const asked = answers({ version: null, steps: [step({}), step({ parts: [1], from: [0, 0, 9] })] });
    const { result, rerender, unmount } = renderHook(({ number, rests, design }) => useSteps(built(number, design), parts, rests), { initialProps: { number: 1, rests: false, design: "a" } });
    expect([asked.mock.calls.length, result.current?.parts]).toEqual([0, parts]);
    act(() => result.current!.show(true));
    await waitFor(() => expect(result.current?.walk).not.toBeNull());
    expect(result.current?.parts).toMatchObject({ walk: result.current!.walk, hidden: new Set(), lit: null, apart: 0, moved: true });
    const walk = result.current!.walk;
    rerender({ number: 1, rests: true, design: "a" });
    rerender({ number: 1, rests: false, design: "a" });
    await waitFor(() => expect(asked).toHaveBeenCalledTimes(3));
    expect(result.current!.walk).toBe(walk); // the same steps: one stays where one is
    answers({ version: 2, steps: [step({ says: "Stand it up.", parts: [0, 1] })] });
    rerender({ number: 2, rests: false, design: "a" });
    expect([result.current!.said, result.current!.parts]).toEqual([null, parts]); // the old ones may be about parts that are gone
    await waitFor(() => expect(result.current!.said?.version).toBe(2));
    rerender({ number: 1, rests: false, design: "b" });
    expect(result.current!.open).toBe(false); // another design doesn't begin with its steps
    unmount();
  });

  it("aren't there for a design in one part", () => {
    expect(renderHook(() => useSteps(built(1), null, false)).result.current).toBeNull();
  });
});
