import { useEffect, useRef, type ReactNode } from "react";
import { useEscape } from "../lib/keyboard";

/** A page in the card beside the list. What was open stays as it is, and Escape leads back to it. Only what is in it scrolls: `below` stays under its name, and `foot` at its end. */
export function Page({ title, name = "", mark, action, below, foot, children, onClose }: { title: string; name?: string; mark?: ReactNode; action?: ReactNode; below?: ReactNode; foot?: ReactNode; children: ReactNode; onClose: () => void }) {
  const page = useRef<HTMLElement>(null);
  useEscape(onClose);
  useEffect(() => page.current?.focus(), []);
  return (
    <section className={`frame place ${name}`} aria-label={title} tabIndex={-1} ref={page}>
      <div className="top">
        <h1>{title} {mark}</h1>
        {action}
      </div>
      {below}
      <div className="scroll">{children}</div>
      {foot}
    </section>
  );
}
