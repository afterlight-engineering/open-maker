import { act, renderHook } from "@testing-library/react";
import { useDragResolution } from "./useDragResolution";

it("lowers detail only after sustained slow frames, then restores it on release", () => {
  let next: FrameRequestCallback | undefined;
  const request = vi.spyOn(window, "requestAnimationFrame").mockImplementation((call) => {
    next = call;
    return 1;
  });
  const cancel = vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => { next = undefined; });
  try {
    const { result, rerender, unmount } = renderHook((held) => useDragResolution(held, true), { initialProps: true });
    const frames = (...times: number[]) => act(() => { for (const t of times) { const frame = next; next = undefined; frame?.(t); } });
    frames(0, 90, 106, 122, 138, 154, 170);
    expect(result.current).toEqual({ resolution: 0.65, slow: false });
    frames(220, 270, 320, 370, 420, 470);
    expect(result.current).toEqual({ resolution: 0.5, slow: true });
    rerender(false);
    expect(result.current).toEqual({ resolution: [1, 2], slow: false });
    rerender(true);
    expect(result.current).toEqual({ resolution: 0.65, slow: false });
    // A client at 40 frames/s still needs help even if a few frames are quick.
    frames(500, 525, 550, 566, 591, 616, 641);
    expect(result.current).toEqual({ resolution: 0.5, slow: true });
    unmount();
    expect(next).toBeUndefined();
  } finally {
    request.mockRestore();
    cancel.mockRestore();
  }
});

it.each([[1440, 0.4], [390, 0.5]])("bounds the severe slowdown setting on a %ipx screen", (width, resolution) => {
  let next: FrameRequestCallback | undefined;
  const request = vi.spyOn(window, "requestAnimationFrame").mockImplementation((fn) => { next = fn; return 1; });
  vi.stubGlobal("innerWidth", width);
  const { result, rerender, unmount } = renderHook((held) => useDragResolution(held, true), { initialProps: true });
  try {
    act(() => { for (const time of [0, 80, 160, 240, 320]) next?.(time); });
    expect(result.current).toEqual({ resolution, slow: true });
    expect(request).toHaveBeenCalledTimes(5);
    rerender(false);
    expect(result.current).toEqual({ resolution: [1, 2], slow: false });
  } finally {
    unmount();
    request.mockRestore();
    vi.unstubAllGlobals();
  }
});

it("can respond to sustained contention that begins after an initial downshift", () => {
  let next: FrameRequestCallback | undefined;
  const request = vi.spyOn(window, "requestAnimationFrame").mockImplementation((fn) => { next = fn; return 1; });
  vi.stubGlobal("innerWidth", 1440);
  const { result, rerender, unmount } = renderHook((held) => useDragResolution(held, true), { initialProps: true });
  try {
    const tick = (...times: number[]) => act(() => { for (const t of times) { const frame = next; next = undefined; frame?.(t); } });
    tick(0, 25, 50, 75, 100);
    expect(result.current.resolution).toBe(0.5);
    tick(240, 256, 272, 288);
    expect(result.current.resolution).toBe(0.5);
    tick(360, 440, 520, 600);
    expect(result.current.resolution).toBe(0.4);
    rerender(false);
    expect(result.current).toEqual({ resolution: [1, 2], slow: false });
  } finally {
    unmount();
    request.mockRestore();
    vi.unstubAllGlobals();
  }
});

it("can reduce shading work on a wide count preview below 30 Hz without affecting settlement", () => {
  let next: FrameRequestCallback | undefined;
  const request = vi.spyOn(window, "requestAnimationFrame").mockImplementation((fn) => { next = fn; return 1; });
  vi.stubGlobal("innerWidth", 1440);
  const { result, rerender, unmount } = renderHook((held) => useDragResolution(held, true, true), { initialProps: true });
  try {
    act(() => { for (const time of [0, 36, 72, 108, 144]) next?.(time); });
    expect(result.current).toEqual({ resolution: 0.4, slow: true });
    rerender(false);
    expect(result.current).toEqual({ resolution: [1, 2], slow: false });
  } finally {
    unmount();
    request.mockRestore();
    vi.unstubAllGlobals();
  }
});

it.each([[1440, 0.4], [390, 0.5]])("avoids mid-drag canvas resizes for assemblies at %ipx", (width, resolution) => {
  vi.stubGlobal("innerWidth", width);
  const { result, rerender, unmount } = renderHook(({ held, dense }) => useDragResolution(held, dense, true), { initialProps: { held: true, dense: false } });
  try {
    expect(result.current).toEqual({ resolution, slow: true });
    rerender({ held: true, dense: true });
    expect(result.current).toEqual({ resolution, slow: true });
    rerender({ held: false, dense: true });
    expect(result.current).toEqual({ resolution: [1, 2], slow: false });
  } finally {
    unmount();
    vi.unstubAllGlobals();
  }
});
