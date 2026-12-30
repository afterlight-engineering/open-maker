import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
import { aboveOrBelow } from "../bring/place";
import { useEscape } from "../lib/keyboard";

interface PopProps {
  /** What the button shows. */
  button: ReactNode;
  /** Its name, for people who can't see it, and for the list. */
  label: string;
  /** What its hint says, when that isn't the name, and a second line for it. */
  hint?: string | undefined;
  more?: string | undefined;
  className?: string;
  listClass?: string;
  disabled?: boolean;
  onOpen?: () => void;
  /** It stays when the whole window loses the focus, for a list that opens another page. */
  stays?: boolean;
  /** It may be long: then it ends at the edge of the window, and scrolls. */
  fits?: boolean;
  /** Float a list beside its button, or clear both rows of a toolbar. */
  anchor?: "field" | "toolbar" | "picker";
  /** Where the focus goes after a choice. Without it, back to the button. */
  backTo?: RefObject<HTMLElement | null> | undefined;
  /** For somebody else who opens it: a command. */
  opener?: RefObject<HTMLButtonElement | null> | undefined;
  /** The list. `close` ends it after a choice. */
  children: (close: () => void) => ReactNode;
}

const EDGE = 24; // so much stays free at the edge of the window
const LEAST = 200;
const ROWS = "a[href], button:not(:disabled), input";

/**
 * A button with a small list. The list goes when something is chosen, with Escape, with a press anywhere else, and when the focus leaves.
 * It stands where its nearest positioned parent puts it.
 */
export function Pop({ button, label, hint, more, className = "", listClass = "", disabled = false, onOpen, stays = false, fits = false, anchor, backTo, opener: given, children }: PopProps) {
  const [state, setState] = useState<"shut" | "open" | "done">("shut"); // done: shut by a choice or with Escape, so the focus goes back
  const open = state === "open";
  const own = useRef<HTMLButtonElement>(null);
  const opener = given ?? own;
  const list = useRef<HTMLDivElement>(null);
  const done = () => setState("done");
  useEscape(done, open);
  useEffect(() => {
    if (state === "done") (backTo?.current ?? opener.current)?.focus({ preventScroll: true });
  }, [state, backTo, opener]);
  useEffect(() => {
    if (!open) return;
    const rows = list.current?.querySelector<HTMLElement>("input") ?? list.current?.querySelector<HTMLElement>("[aria-current='true'], [aria-pressed='true']") ?? list.current?.querySelector<HTMLElement>(ROWS);
    rows?.focus({ preventScroll: true });
    list.current?.querySelector("[aria-current='true'], [aria-pressed='true']")?.scrollIntoView?.({ block: "nearest" });
    const close = () => setState("shut");
    const away = (event: Event) => {
      const at = event.target as Node;
      if (!list.current?.contains(at) && !opener.current?.contains(at)) close();
    };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("focusin", away, true);
    if (!stays) window.addEventListener("blur", close);
    return () => {
      document.removeEventListener("pointerdown", away, true);
      document.removeEventListener("focusin", away, true);
      window.removeEventListener("blur", close);
    };
  }, [open, stays, opener]);

  useLayoutEffect(() => {
    if (!open || !fits || !list.current || !opener.current) return;
    const [it, by] = [list.current.getBoundingClientRect(), opener.current.getBoundingClientRect()];
    list.current.style.maxHeight = `${Math.max(LEAST, (it.top > by.top ? window.innerHeight - it.top : it.bottom) - EDGE)}px`; // it opens below its button or above it
  }, [open, fits, opener]);

  useLayoutEffect(() => {
    const menu = list.current;
    const trigger = opener.current;
    if (!anchor || !open || !menu || !trigger) return;
    // The top layer escapes clipped sheets while keeping focus and events inside their dialog.
    if (menu.showPopover && !menu.matches(":popover-open")) menu.showPopover();
    const toolbar = anchor === "toolbar" ? trigger.closest('[role="toolbar"]') : null;
    const place = () => {
      const button = trigger.getBoundingClientRect();
      const bounds = toolbar?.getBoundingClientRect() ?? button;
      if (anchor === "field") menu.style.width = `${Math.max(button.width, 200)}px`;
      const width = menu.offsetWidth;
      const left = anchor === "field" ? button.left : button.left + (button.width - width) / 2;
      const height = anchor === "picker" ? menu.scrollHeight : menu.offsetHeight;
      const spot = aboveOrBelow({ left, right: left + width, top: bounds.top, bottom: bounds.bottom },
        { width, height }, { width: window.innerWidth, height: window.innerHeight }, anchor === "field" ? "below" : "above");
      // When a list opens upwards, shrinking it on each keystroke would move the search field.
      if (anchor === "field" && spot.top < button.top && !menu.style.height && menu.querySelector("input")) {
        menu.style.height = `${menu.offsetHeight}px`;
      }
      menu.style.left = `${spot.left}px`;
      menu.style.setProperty("--room", `${spot.maxHeight}px`);
      menu.style.top = `${spot.top}px`;
      menu.style.transformOrigin = spot.from;
    };
    place();
    const resize = typeof ResizeObserver !== "undefined" ? new ResizeObserver(place) : null;
    resize?.observe(menu);
    resize?.observe(toolbar ?? trigger);
    // A message under the composer can move the button without resizing it.
    const box = trigger.closest(".box");
    if (box) resize?.observe(box);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      resize?.disconnect();
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [anchor, open, opener]);

  const walk = (event: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step || !list.current) return;
    event.preventDefault();
    const rows = [...list.current.querySelectorAll<HTMLElement>(ROWS)];
    rows[(rows.indexOf(document.activeElement as HTMLElement) + step + rows.length) % rows.length]?.focus();
  };

  return (
    <>
      <button ref={opener} type="button" className={className} aria-label={label} data-hint={hint ?? label} data-more={more} aria-expanded={open} aria-haspopup="true" disabled={disabled} onClick={() => { if (!open) onOpen?.(); setState(open ? "shut" : "open"); }}>
        {button}
      </button>
      {/* Safari gives a pressed button no focus, but the nearest thing around it that takes one. That has to be the list, or it would go before the click comes. */}
      {open ? <div ref={list} data-anchor={anchor} popover={anchor && typeof HTMLElement.prototype.showPopover === "function" ? "manual" : undefined}
        className={`card pop ${listClass}`} role="group" aria-label={label} tabIndex={-1} onKeyDown={walk}>{children(done)}</div> : null}
    </>
  );
}
