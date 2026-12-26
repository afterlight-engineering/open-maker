import { act, renderHook } from "@testing-library/react";
import { forgetLightIt, lightIt, useLightIt } from "./lightIt";

describe("Light it", () => {
  afterEach(forgetLightIt);

  it("is off until somebody turns it on, photo or not, and the same in the bar and in Adjust", () => {
    const bar = renderHook(() => useLightIt("lamp-1"));
    const adjust = renderHook(() => useLightIt("lamp-1"));
    const another = renderHook(() => useLightIt("lamp-2"));
    expect([bar.result.current, adjust.result.current]).toEqual([false, false]); // white plastic, as it comes off the printer
    act(() => lightIt("lamp-1", true));
    expect([bar.result.current, adjust.result.current, another.result.current]).toEqual([true, true, false]); // only that design
    act(() => lightIt("lamp-1", false));
    expect(adjust.result.current).toBe(false);
    expect(renderHook(() => useLightIt(null)).result.current).toBe(false);
  });
});
