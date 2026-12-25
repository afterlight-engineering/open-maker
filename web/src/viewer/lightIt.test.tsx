import { act, renderHook } from "@testing-library/react";
import type { Size, Version } from "../api/types";
import { forgetLightIt, lightIt, photoIn, useLightIt } from "./lightIt";

const size = (more: Partial<Size>): Size => ({ value: 0, min: 0, max: 1, step: 1, label: "", ...more });
const lamp = (photo: string): Pick<Version, "schema" | "sizes"> => ({ schema: { photo: size({ value: "", lithophane: "Lithophane" }), size: size({}) }, sizes: { photo, size: 1 } });

describe("Light it", () => {
  afterEach(forgetLightIt);

  it("knows a photo is in a lamp by its photo size, and that a box without one has none", () => {
    expect(photoIn(lamp("bbbbbbbbbbbb"))).toBe(true);
    expect(photoIn(lamp(""))).toBe(false);
    expect(photoIn({ schema: { size: size({}) }, sizes: { size: 1 } })).toBe(false);
    expect(photoIn(null)).toBe(false);
  });

  it("is lit while a photo is in it, until somebody turns it off, and the same in the bar and in Adjust", () => {
    const bar = renderHook(({ photo }) => useLightIt("lamp-1", photo), { initialProps: { photo: true } });
    const adjust = renderHook(() => useLightIt("lamp-1", true));
    const another = renderHook(() => useLightIt("lamp-2", true));
    expect([bar.result.current, adjust.result.current]).toEqual([true, true]);
    act(() => lightIt("lamp-1", false));
    expect([bar.result.current, adjust.result.current, another.result.current]).toEqual([false, false, true]); // only that design
    act(() => lightIt("lamp-1", true));
    expect(adjust.result.current).toBe(true);
    const plain = renderHook(() => useLightIt("lamp-3", false));
    expect(plain.result.current).toBe(false); // the plain panel: nothing to see lit until asked
  });
});
