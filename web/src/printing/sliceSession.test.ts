import { standard } from "./SliceSettings";
import { clearDesignSlices, completeSlice, forgetSavedSlice, pendingSlice, rememberSlice, type SliceSession } from "./sliceSession";

function job(design: string, version: number, ticket: string): SliceSession {
  const preset = standard[0]!;
  return {
    design, version, ticket, reviewKey: undefined, inputs: "setup", expected: undefined,
    printer: "A1", target: "A1", slicer: "OrcaSlicer", nozzle: 0.4, material: "PLA", brand: "",
    filament: undefined, picked: null, plateType: undefined, plate: undefined, layout: undefined,
    plan: { preset, process: preset.settings, supports: false, brim: undefined },
  };
}

afterEach(() => {
  localStorage.clear();
  sessionStorage.clear();
});

test("jobs on different projects and versions can finish in any order", () => {
  const tray = job("tray", 1, "first");
  const newer = job("tray", 2, "second");
  const vase = job("vase", 1, "third");
  rememberSlice(tray);
  rememberSlice(newer);
  rememberSlice(vase);
  expect(pendingSlice("tray", 1)?.ticket).toBe("first");
  expect(pendingSlice("tray", 2)?.ticket).toBe("second");
  completeSlice(newer, "two");
  completeSlice(tray, "one");
  expect(pendingSlice("tray", 1)?.saved).toBe("one");
  expect(pendingSlice("tray", 2)?.saved).toBe("two");
  rememberSlice(job("tray", 2, "next"));
  clearDesignSlices("tray");
  expect(pendingSlice("tray", 1)).toBeUndefined();
  expect(pendingSlice("tray", 2)).toBeUndefined();
  expect(pendingSlice("vase", 1)?.ticket).toBe("third");
});

test("a late result cannot replace a newer slice of the same version", () => {
  const first = job("tray", 1, "first");
  const next = job("tray", 1, "next");
  rememberSlice(first);
  rememberSlice(next);
  completeSlice(first, "late");
  expect(pendingSlice("tray", 1)?.ticket).toBe("next");
  completeSlice(next, "latest");
  completeSlice(first, "late");
  forgetSavedSlice({ ...first, saved: "old" });
  expect(pendingSlice("tray", 1)?.saved).toBe("latest");
});

test("a tab opened before the update can still finish its original slice", async () => {
  const tray = job("tray", 1, "older-tab");
  sessionStorage.setItem("open-maker.slicing.v1", JSON.stringify(tray));
  vi.resetModules();
  const reloaded = await import("./sliceSession");
  expect(reloaded.pendingSlice("tray", 1)?.ticket).toBe("older-tab");
  reloaded.completeSlice(tray, "file");
  expect(reloaded.pendingSlice("tray", 1)?.saved).toBe("file");
  expect(sessionStorage.getItem("open-maker.slicing.v1")).toBeNull();
});
