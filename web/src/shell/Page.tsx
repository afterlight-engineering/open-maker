import { useEffect, useRef, type ReactNode } from "react";
import { useEscape } from "../lib/keyboard";

/** A page in the card beside the list. What was open stays as it is, and Escape leads back to it. Only what is in it scrolls: `below` stays under its name, and `foot` at its end. With `beside` it has two halves: its name over a list at the left, and `over` over what is in it, which can take what is dropped on it (`onto`). */
export function Page({ title, name = "", mark, action, below, beside, over, onto, foot, children, onClose }: { title: string; name?: string; mark?: ReactNode; action?: ReactNode; below?: ReactNode; beside?: ReactNode; over?: ReactNode; onto?: object | undefined; foot?: ReactNode; children: ReactNode; onClose: () => void }) {
  const page = useRef<HTMLElement>(null);
  useEscape(onClose);
  useEffect(() => page.current?.focus(), []);
  const inside = <div className="scroll" {...onto}>{children}</div>;
  if (beside) {
    return (
      <section className={`frame place halves ${name}`} aria-label={title} tabIndex={-1} ref={page}>
        <h1>{title}</h1>
        {over}
        {beside}
        {inside}
        {foot}
      </section>
    );
  }
  return (
    <section className={`frame place ${name}`} aria-label={title} tabIndex={-1} ref={page}>
      <div className="top">
        <h1>{title} {mark}</h1>
        {action}
      </div>
      {below}
      {inside}
      {foot}
    </section>
  );
}
