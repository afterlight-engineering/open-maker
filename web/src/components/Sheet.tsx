import { useRef, type CSSProperties, type PointerEvent, type ReactNode } from "react";
import { Icon, IconButton } from "./Icon";

export type Which = "adjust" | "chat";

interface SheetProps {
  open: Which | null;
  /** Nothing can be set before something is drawn. */
  adjust: boolean;
  print?: boolean;
  /** An AI is at work: one sees it here while the chat is away. */
  working: boolean;
  /** In pixels. */
  high: number;
  onOpen: (which: Which | null) => void;
  /** Somebody drew it to this height. */
  onHigh: (high: number) => void;
  /** What stands in the place of the two names while nothing is open (Stays.tsx). */
  stays?: ReactNode;
  children: ReactNode;
}

/** A finger that rests is never quite still. */
const STILL = 8;

/** Adjust and the chat where there is room for one of them only. While it is away their names stay, or on a phone what one needs then. By its head a finger draws it higher, lower, or away. */
export function Sheet({ open, adjust, print = false, working, high, onOpen, onHigh, stays, children }: SheetProps) {
  const sheet = useRef<HTMLElement>(null);
  const drawn = useRef<{ from: number; now: number | null } | null>(null);
  const show = (now: number) => sheet.current?.style.setProperty("--high", `${now}px`);
  const begin = (event: PointerEvent) => {
    drawn.current = open && event.isPrimary ? { from: event.clientY, now: null } : null;
  };
  const move = (event: PointerEvent) => {
    const it = drawn.current;
    if (!it || (it.now === null && Math.abs(event.clientY - it.from) < STILL)) return;
    if (it.now === null) event.currentTarget.setPointerCapture?.(event.pointerId); // from here on it is no press
    it.now = Math.max(0, high + it.from - event.clientY);
    show(it.now);
  };
  const end = (kept: boolean) => {
    const now = drawn.current?.now;
    drawn.current = null;
    if (typeof now !== "number") return;
    show(high);
    if (kept) onHigh(now);
  };
  const name = (which: Which, says: string, sign: ReactNode) => <button type="button" aria-pressed={open === which} onClick={() => onOpen(open === which ? null : which)}>{sign} {says}</button>;
  return (
    <section ref={sheet} className="card from-below" aria-label="Adjust and Chat" data-open={open ?? undefined} style={{ "--high": `${high}px` } as CSSProperties}>
      {!open && stays ? stays : (
        <div className="its-head" onPointerDown={begin} onPointerMove={move} onPointerUp={() => end(true)} onPointerCancel={() => end(false)}>
          <div className="choice" role="group" aria-label="What to show">
            {adjust ? name("adjust", print ? "Print" : "Adjust", <Icon name="adjust" />) : null}
            {name("chat", "Chat", working && open !== "chat" ? <span className="dots" aria-hidden="true"><i /><i /><i /></span> : <Icon name="talk" />)}
          </div>
          {open ? <IconButton icon="down" label="Put it away" onClick={() => onOpen(null)} /> : null}
        </div>
      )}
      {children}
    </section>
  );
}
