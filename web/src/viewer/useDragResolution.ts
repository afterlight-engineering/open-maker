import { useEffect, useState } from "react";

const full: [number, number] = [1, 2];

/** React to missed frames on this machine, irrespective of GPU model or server.
 * Only reduce resolution during a gesture. A settled shape always uses full resolution. */
export function useDragResolution(held: boolean, dense: boolean, assembly = false) {
  const [scale, setScale] = useState(0);
  useEffect(() => {
    if (!held || assembly) return;
    let last: number | undefined;
    let missed = 0, severe = 0, reduced = false;
    function frame(now: number) {
      // A steady 25 ms frame never meets the 60 Hz budget. Let a quick
      // frame pay back one miss so one hitch alone cannot trigger a resize.
      const delay = last === undefined ? 0 : now - last;
      missed = delay > 21 ? missed + 1 : Math.max(0, missed - 1);
      severe = delay > 60 ? severe + 1 : Math.max(0, severe - 1);
      last = now;
      // Under heavy load shade 36% fewer pixels than at half resolution.
      // Keep the half-resolution floor on small screens.
      if (missed >= 4 && severe >= 3 && window.innerWidth >= 1280) {
        setScale(0.4);
        return;
      }
      if (!reduced && missed >= 4) {
        setScale(0.5);
        if (window.innerWidth < 1280) return;
        // A server response or an expensive part can slow a later stretch.
        // Ignore the resize itself and never upshift until the gesture ends.
        reduced = true;
        missed = severe = 0;
        last = undefined;
      }
      id = requestAnimationFrame(frame);
    }
    let id = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(id);
      setScale(0);
    };
  }, [held, assembly]);
  if (!held) return { resolution: full, slow: false };
  // A separate draw per piece and a shadow pass can queue several expensive
  // frames before the first downshift. Start at the usual floor and avoid
  // reallocating the canvas again in the middle of the same gesture.
  if (assembly) return { resolution: window.innerWidth >= 1280 ? 0.4 : 0.5, slow: true };
  if (scale) return { resolution: scale, slow: true };
  return { resolution: dense ? 0.65 : full, slow: false };
}
