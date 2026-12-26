import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import listed from "../../../../open_maker/marketplace/.claude-plugin/marketplace.json?raw";
import type { Health, Plugin } from "../../api/types";
import { Box, type BoxProps } from "../../components/Box";
import { fitting, isCalled } from "./fits";
import { Offer, isSent, justSent } from "./Offer";

interface Listed { name: string; displayName?: string; mcpServers?: unknown; metadata: { when: string[]; needs_a_computer?: boolean } }
const ours = (JSON.parse(listed) as { plugins: Listed[] }).plugins;
const card = (name: string, more: Partial<Plugin> = {}): Plugin => ({
  name, title: name, kind: "make", description: "Screw threads that print.", says: "", wish: "", stars: null, needs: [], when: ["thread"], needs_a_computer: false, note: "", version: "1", by: "Somebody", license: "MIT",
  from: "https://github.com/a/b", link: "https://github.com/a/b", commit: "0".repeat(40), mark: "checked", mark_says: "", listed: true, built_in: false, from_the_start: false, comes_along: false, installed: false, on: false, newer: false,
  sign: "screw", tried: "", teaches: "", pages: ["SKILL.md"], words: 10, programs: [], programs_allowed: false, job: null, ...more,
});
/** Our real list, with nothing on it added yet. */
const all = ours.map((one) => card(one.name, { when: one.metadata.when, needs_a_computer: one.metadata.needs_a_computer === true }));
const fits = (words: string, own = true) => fitting(all, words, own)?.name ?? null;

describe("the words that call for a plugin", () => {
  it.each([
    ["Draw a 60 mm bracket in Fusion 360", "autodesk-fusion-mcp"], ["open this in fusion360 please", "autodesk-fusion-mcp"], ["can you do it in SolidWorks?", "solidworks-mcp-python"], ["Loft a vase in Rhino", "rhinomcp"], ["build a workbench from plywood", "design-build-fab"],
    ["write it for OpenSCAD", "openscad-mcp"], ["my FreeCAD file", "freecad-mcp"], ["put it on a desk in Blender", "mcp-for-blender"], ["the print settings for it in Orca Slicer", "orcaslicer-mcp"], ["Look over my KiCad board", "kicad-mcp-pro"],
    ["simulate how the leg walks", "mujoco"], ["a small tscircuit board", "tscircuit"], ["write it in atopile", "atopile"], ["put the firmware on it", "platformio-mcp"], ["a case for my ESP32", "mcu-skills"],
    ["A Gridfinity bin for batteries", "workshop"], ["a shelf that holds 5kg", "vibe-cading"], ["a hook for 2.5 kg", "vibe-cading"], ["a planter for my Bambu Lab A1 mini", "bambu-studio-ai"], ["fix this STL", "mesh-repair-mcp"], ["Use Sculta for it", "sculta"],
  ])("%s", (words, name) => expect(fits(words)).toBe(name));

  it.each(["A rhino for my son's desk", "a lid for my blender", "a keychain for Bob", "a tea infusion holder", "An orca that swims", "A box for paper clips", "make it 5 mm longer", "a grasshopper toy", "a pancake mould", "export it as STL", "",
    "a watertight box for my phone", "a keychain with rhino head", "change the elephant to rhino", "a trolley token for the supermarket", "a tool holder for my workbench", "a knob for my kitchen cabinet", "a bookend for my bookshelf", "doll house furniture", "my cat weighs 4 kg", "the wrong shape, make it rounder"])("nothing for: %s", (words) => expect(fits(words)).toBeNull());

  it("are on our list for every plugin, and its own name is always one of them where people would type it", () => {
    for (const { name, metadata } of ours) {
      expect(metadata.when.length, name).toBeGreaterThan(0);
      for (const when of metadata.when) expect(when, name).toMatch(/^[a-z0-9# ]{3,}$/);
    }
    for (const one of ours) if (one.mcpServers) expect(one.metadata.needs_a_computer, one.name).toBe(true);
  });

  it("offer nothing that is on, that was sent away, or that this AI can't use", () => {
    expect(fits("in Blender", false)).toBeNull();
    expect(fitting([card("a", { on: true, installed: true })], "a thread", true)).toBeNull();
    expect(fitting([card("a")], "a thread", true, ["a"])).toBeNull();
    expect(fitting([card("a", { listed: false })], "a thread", true)).toBeNull();
    expect(fitting([card("a", { installed: true })], "a thread", true)?.name).toBe("a"); // it is there, and switched off
    expect(fitting([card("a"), card("b", { when: ["screw thread"] })], "a screw thread", true)?.name).toBe("b"); // that says more
    expect([isCalled(undefined, "a thread"), isCalled({ a: ["thread"] }, "A THREAD!"), isCalled({ a: ["thread"] }, "threadbare")]).toEqual([false, true, false]);
  });
});

/** `now` is what the server has, `next` what it has once it was asked to do something. */
function server(now: Plugin[]) {
  const state = { now, next: now, asked: [] as [string, unknown][] };
  vi.stubGlobal("fetch", vi.fn((path: string, more?: { body: string }) => {
    if (more) {
      state.asked.push([path, JSON.parse(more.body)]);
      state.now = state.next;
    }
    return Promise.resolve(new Response(JSON.stringify({ ok: true, data: { plugins: state.now } })));
  }));
  return state;
}

describe("an offer beside the box", () => {
  beforeEach(() => window.localStorage.clear());
  afterEach(() => vi.unstubAllGlobals());

  it("says what it is, adds it with one press, and says that it is there", async () => {
    const state = server([card("threads")]);
    const { rerender } = render(<Offer words="a jar with a thread" own />);
    const offer = within(await screen.findByRole("status"));
    expect(offer.getByRole("button", { name: "threads could help here" })).toBeVisible();
    expect(offer.getByText("Screw threads that print.")).toBeVisible();
    state.next = [card("threads", { installed: true, on: true })];
    await userEvent.click(offer.getByRole("button", { name: "Add threads" }));
    expect(state.asked).toEqual([["/api/plugins/install", { name: "threads" }]]);
    expect(await screen.findByText("Your AI has it from your next message on.")).toBeVisible();
    rerender(<Offer words="and a lid with a thread" own />);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("switches on again what is only off", async () => {
    const state = server([card("threads", { installed: true })]);
    render(<Offer words="a thread" own />);
    state.next = [card("threads", { installed: true, on: true })];
    await userEvent.click(await screen.findByRole("button", { name: "Turn it on" }));
    expect(state.asked).toEqual([["/api/plugins/switch", { name: "threads", yes: true }]]);
    expect(await screen.findByText("threads is on")).toBeVisible();
  });

  it("shows for one with a program what it needs first, and adds nothing by itself", async () => {
    const state = server([card("threads", { needs_a_computer: true, needs: ["Install it."], programs: [{ name: "cut", starts: "uvx cut==1.0" }] })]);
    const { rerender } = render(<Offer words="a thread" own />);
    await userEvent.click(await screen.findByRole("button", { name: "See how" }));
    const sheet = within(screen.getByRole("dialog"));
    expect(sheet.getByText("Install it.")).toBeVisible();
    expect(sheet.getByText("uvx cut==1.0")).toBeVisible();
    expect(state.asked).toEqual([]);
    await userEvent.click(sheet.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("status")).toBeVisible();
    rerender(<Offer words="a plain box" own />);
    expect(screen.queryByRole("status")).toBeNull(); // it was only looked at
  });

  it("that is sent away never comes again", async () => {
    server([card("threads")]);
    const { unmount } = render(<Offer words="a thread" own />);
    await userEvent.click(await screen.findByRole("button", { name: "Don’t offer threads again" }));
    expect(screen.queryByRole("status")).toBeNull();
    unmount();
    render(<Offer words="another thread" own />);
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("comes along when the start page goes with its first message", () => {
    expect(justSent()).toBe("");
    isSent("a jar with a thread");
    expect(justSent()).toBe("a jar with a thread");
  });

  const ai = { id: "claude-code", name: "Claude", state: "ready", says: "", chosen: true, models: [], efforts: [] };
  const box = (health: object, more: object = {}) => (
    <Box health={{ version: "1", ais: [ai], ...health } as unknown as Health} does={{} as BoxProps["does"]} working={false} placeholder="Say it" spot={null} onSpot={vi.fn()} onSettings={vi.fn()} onSend={vi.fn().mockResolvedValue(true)} onStop={vi.fn()} {...more} />
  );
  const calls = { plugins_when: { threads: ["thread"] } };

  it("keeps the sheet open for what one still has to allow, although the plugin is on by then", async () => {
    const program = { needs_a_computer: true, needs: ["Install it."], programs: [{ name: "cut", starts: "uvx cut==1.0" }] };
    const state = server([card("threads", program)]);
    const { rerender } = render(box(calls));
    await userEvent.type(screen.getByRole("textbox"), "a jar with a thread");
    await userEvent.click(await screen.findByRole("button", { name: "See how" }));
    state.next = [card("threads", { ...program, installed: true, on: true })];
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Add threads" }));
    rerender(box({ plugins_when: {} })); // so says the next look at the server: no word calls for it any more
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Allow it" })).toBeVisible();
    state.next = [card("threads", { ...program, installed: true, on: true, programs_allowed: true })];
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Allow it" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
    expect(screen.getByText("threads is on")).toBeVisible();
    await userEvent.type(screen.getByRole("textbox"), ", and a lid");
    expect(screen.queryByText("threads is on")).toBeNull();
  });

  it("stays in the design that it was about", async () => {
    server([card("threads")]);
    const { rerender } = render(box(calls, { of: "first" }));
    await userEvent.type(screen.getByRole("textbox"), "a jar with a thread{Enter}");
    expect(await screen.findByText("threads could help here")).toBeVisible();
    rerender(box(calls, { of: "second" }));
    expect(screen.queryByText("threads could help here")).toBeNull();
  });
});
