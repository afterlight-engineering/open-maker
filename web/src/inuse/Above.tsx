import { useEffect, useRef, type ReactNode } from "react";

/** To the edge of the window. */
const FREE = 8;

/** Around a button with a list: the list stands right above it, its middle over the button's, and never beyond the window. */
export function Above({ children }: { children: ReactNode }) {
  const box = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const on = box.current;
    if (!on) return;
    const watch = new MutationObserver(() => {
      const list = on.querySelector<HTMLElement>(":scope > .pop");
      if (!list) return;
      const { left, width } = on.getBoundingClientRect();
      const at = Math.max(FREE, Math.min(left + width / 2 - list.offsetWidth / 2, window.innerWidth - list.offsetWidth - FREE));
      list.style.left = `${at - left}px`;
      list.style.transformOrigin = `${left + width / 2 - at}px 100%`; // it comes out of the button
    });
    watch.observe(on, { childList: true });
    return () => watch.disconnect();
  }, []);
  return <span className="above" ref={box}>{children}</span>;
}
