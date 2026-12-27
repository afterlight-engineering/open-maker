import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";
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
export function Pop({ button, label, hint, more, className = "", listClass = "", disabled = false, onOpen, stays = false, fits = false, backTo, opener: given, children }: PopProps) {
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
      {open ? <div ref={list} className={`card pop ${listClass}`} role="group" aria-label={label} tabIndex={-1} onKeyDown={walk}>{children(done)}</div> : null}
    </>
  );
}
