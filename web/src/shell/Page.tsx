import { useEffect, useRef, type ReactNode } from "react";
import { useEscape } from "../lib/keyboard";

/** A page in the card beside the list. What was open stays as it is, and Escape leads back to it. Only what is in it scrolls: `below` stays under its name, `beside` at its left with `over` above the rest, and `foot` at its end. */
export function Page({ title, name = "", mark, action, below, beside, over, foot, children, onClose }: { title: string; name?: string; mark?: ReactNode; action?: ReactNode; below?: ReactNode; beside?: ReactNode; over?: ReactNode; foot?: ReactNode; children: ReactNode; onClose: () => void }) {
  const page = useRef<HTMLElement>(null);
  useEscape(onClose);
  useEffect(() => page.current?.focus(), []);
  const inside = <div className="scroll">{children}</div>;
  return (
    <section className={`frame place ${name}`} aria-label={title} tabIndex={-1} ref={page}>
      <div className="top">
        <h1>{title} {mark}</h1>
        {action}
      </div>
      {below}
      {beside ? <div className="halves">{beside}<div className="half">{over}{inside}</div></div> : inside}
      {foot}
    </section>
  );
}
