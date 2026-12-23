import { useRef, type MouseEvent, type ReactNode } from "react";
import { Pop } from "../components/Pop";
import { Sign, type SignName } from "./signs";

/** To the window's edge. */
const FREE = 8;

/** Three dots, and what they open. The list stands where there is room for it, over everything, also when its row lies in something that scrolls. */
export function More({ says, sign = "more", children }: { says: string; sign?: SignName; children: (close: () => void) => ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const place = () =>
    requestAnimationFrame(() => {
      const button = box.current?.querySelector<HTMLElement>(":scope > button");
      const list = box.current?.querySelector<HTMLElement>(":scope > .pop");
      if (!button || !list) return;
      const at = button.getBoundingClientRect();
      const below = window.innerHeight - at.bottom - 4 - FREE;
      const above = at.top - 4 - FREE;
      const down = list.offsetHeight <= below || below >= above;
      Object.assign(list.style, {
        left: `${Math.max(FREE, Math.min(at.right - list.offsetWidth, window.innerWidth - list.offsetWidth - FREE))}px`,
        [down ? "top" : "bottom"]: `${down ? at.bottom + 4 : window.innerHeight - at.top + 4}px`, // so it may grow, and stays at its button
        maxHeight: `${down ? below : above}px`,
      });
    });
  return <div className="more-of" ref={box}><Pop button={<Sign name={sign} />} label={says} className="icon-button" onOpen={place}>{children}</Pop></div>;
}

/** The same list, by the right button of the mouse anywhere on the row. */
export const byRightButton = (event: MouseEvent<HTMLElement>) => {
  const button = event.currentTarget.querySelector<HTMLElement>(".more-of > button");
  if (!button) return;
  event.preventDefault();
  if (button.getAttribute("aria-expanded") !== "true") button.click();
};
