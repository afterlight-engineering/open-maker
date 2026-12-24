import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { byRightButton } from "../shell/More";
import { Sign } from "../shell/signs";
import type { Drops } from "./useDrop";
import type { Folders } from "./useFolders";
import { keyOf, same, type Where } from "./where";

export interface Branch extends Where {
  name: string;
  /** 1 for a root. */
  level: number;
  more: boolean;
  open: boolean;
  /** Its drive is plugged in. */
  there: boolean;
  /** The whole way to it on this computer, for a root. */
  shown?: string;
}

/** All that can be seen now, one under the other. */
export function rowsOf({ roots, inside, unfolded }: Folders): Branch[] {
  const under = (one: Branch): Branch[] => [one, ...(one.open ? (inside[keyOf(one)] ?? []) : []).flatMap(({ name, path, more }) => under(row({ root: one.root, path }, name, one.level + 1, more)))];
  const row = (where: Where, name: string, level: number, more: boolean): Branch => ({ ...where, name, level, more, open: more && unfolded.includes(keyOf(where)), there: true });
  return roots.flatMap(({ id, name, shown, there }) => {
    const root = { root: id, path: "" };
    return under({ ...row(root, name, 1, there && inside[keyOf(root)]?.length !== 0), there, shown });
  });
}

/** So long a design is held over a folded folder until it unfolds. */
const HELD = 600;

interface TreeProps {
  folders: Folders;
  label: string;
  /** The folder that is marked. */
  here: Where | null;
  onGo: (to: Where) => void;
  drops?: Drops;
  /** What stands in the place of its name, while it gets another one. */
  instead?: (row: Branch) => ReactNode;
  /** Behind three dots, and by the right button. */
  menu?: (row: Branch) => ReactNode;
}

/** Folders in folders. With the arrow keys one goes through them, unfolds them and folds them, and with Enter one opens one. */
export function Tree({ folders, label, here, onGo, drops, instead, menu }: TreeProps) {
  const rows = rowsOf(folders);
  const [at, setAt] = useState<string | null>(null); // here the keyboard is, or was last
  const list = useRef<HTMLDivElement>(null);
  const stop = rows.find((row) => keyOf(row) === at) ?? rows.find((row) => here && same(row, here)) ?? rows[0];

  const { fold } = folders;
  const held = rows.find((row) => keyOf(row) === drops?.over && row.more && !row.open);
  const [root, path] = [held?.root, held?.path];
  useEffect(() => {
    if (root === undefined || path === undefined) return;
    const timer = window.setTimeout(() => fold({ root, path }, true), HELD);
    return () => window.clearTimeout(timer);
  }, [root, path, fold]);

  const press = (event: KeyboardEvent<HTMLElement>, row: Branch) => {
    const now = rows.indexOf(row);
    const to = (one: number) => () => list.current?.querySelectorAll<HTMLElement>("[role=treeitem]")[one]?.focus();
    const does = {
      ArrowDown: to(Math.min(now + 1, rows.length - 1)),
      ArrowUp: to(Math.max(now - 1, 0)),
      Home: to(0),
      End: to(rows.length - 1),
      ArrowRight: row.open ? to(now + 1) : () => row.more && fold(row, true),
      ArrowLeft: row.open ? () => fold(row, false) : to(rows.findLastIndex((one, at) => at < now && one.level < row.level)),
      Enter: () => onGo(row),
      " ": () => onGo(row),
    }[event.key];
    if (!does) return;
    event.preventDefault();
    event.stopPropagation(); // a list around it has arrow keys of its own
    does();
  };

  return (
    <div className="tree" role="tree" aria-label={label} ref={list}>
      {rows.map((row) => {
        const other = instead?.(row);
        const deep = { "--level": row.level - 1 } as React.CSSProperties;
        if (other) return <div key={keyOf(row)} className="branch" role="none" style={deep}>{other}</div>;
        return (
          <div key={keyOf(row)} className="branch" role="none" style={deep} data-root={row.level === 1 || undefined} onContextMenu={menu && byRightButton}>
            <div
              role="treeitem"
              aria-label={row.there ? row.name : `${row.name}, not plugged in`}
              aria-level={row.level}
              aria-expanded={row.more ? row.open : undefined}
              aria-current={here && same(row, here) ? "true" : undefined}
              aria-disabled={(!row.there && !menu) || undefined}
              data-away={!row.there || undefined}
              data-hint={row.shown ?? row.name}
              tabIndex={row === stop ? 0 : -1}
              onFocus={() => setAt(keyOf(row))}
              onKeyDown={(event) => press(event, row)}
              onClick={() => onGo(row)}
              {...(row.there ? drops?.on(row) : null)}
            >
              <i className="twist" data-open={row.open || undefined} aria-hidden="true" onClick={(event) => { if (!row.more) return; event.stopPropagation(); fold(row, !row.open); }}>{row.more ? <Sign name="into" size="small" /> : null}</i>
              <Sign name="folder" />
              <span>{row.name}</span>
              {row.there ? null : <small>not plugged in</small>}
            </div>
            {menu?.(row)}
          </div>
        );
      })}
    </div>
  );
}
