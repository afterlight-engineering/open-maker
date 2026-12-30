import { useEffect, useRef, useState, type ReactNode } from "react";
import type { CheckRow } from "../api/types";
import { Icon } from "./Icon";

interface ChecksProps {
  /** Another number: somebody has asked for it again. */
  asked: number;
  /** Of the version that is shown, or `null` when it has not been measured yet. */
  rows: CheckRow[] | null;
  /** They are being measured again. */
  old?: boolean | undefined;
  /** The shape is another one by now, and nothing of it was measured. */
  moving: boolean;
  busy: boolean;
  /** Which printer it is measured against, to choose another one. */
  printer?: ReactNode;
  onCheck: () => void;
  /** Saves the shape as it is now, which is measured then. */
  onAgain: () => void;
  onFix: (message: string) => void;
}

/** Whether it will print: all that was measured on this shape, with its numbers. It stays open, and measures each new version. */
export function Checks({ asked, rows, old, moving, busy, printer, onCheck, onAgain, onFix }: ChecksProps) {
  const [last, setLast] = useState(rows);
  if (rows && rows !== last) setLast(rows);
  const missing = rows === null && !busy;
  useEffect(() => {
    if (missing) onCheck();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once for each version, and not again because the page was drawn anew
  }, [missing]);
  const box = useRef<HTMLDivElement>(null);
  const there = last !== null;
  useEffect(() => {
    if (there) box.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" }); // the panel may be lower than all of it
  }, [there, asked]);
  const open = last?.filter((row) => row.status === "look").length ?? 0;
  return (
    <div ref={box} className="checks" id="will-it-print" aria-live="polite" data-old={(last !== null && rows === null) || old || moving || undefined}>
      {last === null ? (
        <p className="hint">Measuring it</p>
      ) : (
        <>
          {moving ? <button type="button" className="quiet-press" disabled={busy} onClick={onAgain}>Measure it with these sizes</button> : null}
          <p className="so"><b>{open === 0 ? "Nothing speaks against it" : `${open === 1 ? "One thing" : `${open} things`} to look at`}</b></p>
          {printer}
          <CheckList rows={last} disabled={busy} onFix={onFix} fixLabel="Ask for it" />
          <p className="hint">Each number is measured on this shape. Wall thickness and strength are not measured, and nobody has printed it yet.</p>
        </>
      )}
    </div>
  );
}

export function CheckList({ rows, disabled = false, onFix, fixLabel = "Ask to fix" }: {
  rows: CheckRow[];
  disabled?: boolean;
  onFix?: (message: string) => void;
  fixLabel?: string;
}) {
  return (
    <ul>
      {rows.map((row) => (
        <li key={row.id} data-status={row.status}>
          <Icon name={row.status === "good" ? "good" : "look"} size="small" />
          <div>
            <b>{row.label}</b>
            {row.says ? <p>{row.says}</p> : null}
            {row.status === "look" && onFix ? (
              <button type="button" className="quiet-press" disabled={disabled}
                onClick={() => onFix(`Can you change it so that this is no problem any more? ${row.label}: ${row.says}`)}>{fixLabel}</button>
            ) : null}
          </div>
        </li>
      ))}
    </ul>
  );
}
