import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { aboveOrBelow } from "../bring/place";
import "./hints.css";

/** So long the pointer rests until a hint comes, in milliseconds. A name or a sentence that is only cut off takes longer. */
const QUICK = 300;
const SLOW = 900;
/** So long after one has gone the next one comes at once: whoever goes along a row of buttons reads them one after the other. */
const WARM = 400;

interface Hint {
  at: HTMLElement;
  says: string;
  more?: string | undefined;
  hotkey?: string | undefined;
  slow: boolean;
}

const cutOff = (one: HTMLElement) => one.clientWidth > 0 && getComputedStyle(one).overflow !== "visible" && (one.scrollWidth > one.clientWidth + 1 || one.scrollHeight > one.clientHeight + 1);

/** What stands at the element: `data-hint`, and where that isn't enough `data-more` and `data-hotkey`. Nothing while its menu is open, and nothing that can be read there anyway. */
function hintAt(at: HTMLElement): Hint | null {
  const { hint: says, more, hotkey } = at.dataset;
  if (!says || at.matches("[aria-haspopup][aria-expanded=true]")) return null;
  const there = at.textContent.includes(says);
  if (there && ![at, ...at.querySelectorAll<HTMLElement>("*")].some(cutOff)) return null;
  return { at, says, more, hotkey, slow: there || !at.matches("a, button, input, label") };
}

/**
 * The hints of the whole window, in the place of the browser's own. One stands here once, and shows what the element under the pointer says about
 * itself, or the one that the keyboard is on. It goes with every press and every key, and on a touch screen it never comes.
 */
export function Hints() {
  const [hint, setHint] = useState<Hint | null>(null);
  const [shown, setShown] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let now: HTMLElement | null = null; // also when its hint has gone already: it comes again only after one was elsewhere
    let timer = 0;
    let gone = -Infinity;
    let there = false;
    const show = (yes: boolean) => {
      window.clearTimeout(timer);
      if (there && !yes) gone = performance.now();
      there = yes;
      setShown(yes);
    };
    const hide = () => show(false);
    const come = (to: EventTarget | null) => {
      const next = to instanceof Element ? to.closest<HTMLElement>("[data-hint]") : null;
      if (next === now) return;
      now = next;
      hide();
      const found = next && hintAt(next);
      setHint(found);
      if (!found) return;
      if (!found.slow && performance.now() - gone < WARM) show(true);
      else timer = window.setTimeout(() => show(true), found.slow ? SLOW : QUICK);
    };
    const over = (event: PointerEvent) => event.pointerType !== "touch" && come(event.buttons ? null : event.target);
    const focus = ({ target }: FocusEvent) => (target as Element).matches(":focus-visible:not(textarea, input:not([type=checkbox], [type=radio], [type=range]))") && come(target);
    const leave = () => come(null);
    const scroll = ({ target }: Event) => now && (target as Node).contains(now) && hide();
    const heard: [EventTarget, string, (event: never) => unknown][] = [
      [document, "pointerover", over], [document.documentElement, "pointerleave", leave], [document, "focusin", focus], [document, "focusout", leave],
      [document, "pointerdown", hide], [document, "keydown", hide], [document, "dragstart", hide], [document, "scroll", scroll], [window, "blur", leave],
    ];
    for (const [on, what, does] of heard) on.addEventListener(what, does as EventListener, true);
    return () => {
      window.clearTimeout(timer);
      for (const [on, what, does] of heard) on.removeEventListener(what, does as EventListener, true);
    };
  }, []);

  // For people who hear the page it belongs to the button at once, and says nothing twice.
  useEffect(() => {
    const words = [hint && hint.says !== hint.at.getAttribute("aria-label") ? "hint-says" : "", hint?.more ? "hint-more" : ""].filter(Boolean).join(" ");
    if (!hint || !words) return;
    hint.at.setAttribute("aria-describedby", words);
    return () => hint.at.removeAttribute("aria-describedby");
  }, [hint]);
  useLayoutEffect(() => {
    if (!hint || !shown || !box.current) return;
    const { offsetWidth: width, offsetHeight: height, style } = box.current;
    const { left, right, top, bottom } = hint.at.getBoundingClientRect();
    const spot = aboveOrBelow({ left: (left + right - width) / 2, right, top, bottom }, { width, height }, { width: window.innerWidth, height: window.innerHeight }, "below");
    Object.assign(style, { left: `${spot.left}px`, top: `${spot.top}px` });
  }, [hint, shown]);

  if (!hint) return null;
  return (
    <div className="tooltip" role="tooltip" data-shown={shown || undefined} data-slow={hint.slow || undefined} ref={box}>
      <b id="hint-says">{hint.says}</b> {hint.hotkey ? <kbd>{hint.hotkey}</kbd> : null}
      {hint.more ? <small id="hint-more">{hint.more}</small> : null}
    </div>
  );
}
