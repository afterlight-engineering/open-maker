import { useEffect, useRef, type ReactNode } from "react";
import { useEscape } from "../lib/keyboard";
import { IconButton } from "./Icon";

/** A sheet over the page, for things that are not about looking at the design. */
export function Panel({ title, onClose, children, wide = false }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  /** Did this press begin beside the sheet? It closes when it is let go there, so that nothing of the press reaches the page behind. */
  const beside = useRef(false);
  useEscape(onClose);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    box.current?.focus();
    return () => before?.focus?.();
  }, []);
  return (
    <div className="behind" onPointerDown={(event) => { beside.current = event.target === event.currentTarget; }} onClick={(event) => { if (beside.current && event.target === event.currentTarget) onClose(); }}>
      <div className={`card panel${wide ? " wide" : ""}`} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={box}>
        <div className="head">
          <h2>{title}</h2>
          <IconButton icon="close" label="Close" onClick={onClose} />
        </div>
        <div className="inside">{children}</div>
      </div>
    </div>
  );
}
