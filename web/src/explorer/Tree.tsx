import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { byRightButton } from "../shell/More";
import { Sign } from "../shell/signs";
import { Thumb } from "../shell/Thumb";
import { shownOf, type Listed } from "../shell/useShell";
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

/** A design in the tree. Its place is the folder that it lies in. */
export interface Leaf extends Where {
  design: Listed;
  level: number;
}

type Line = Branch | Leaf;
const isLeaf = (one: Line): one is Leaf => "design" in one;
const nameOfLine = (one: Line) => (isLeaf(one) ? `design ${one.design.id}` : keyOf(one));

const NONE: Listed[] = [];

/** All that can be seen now, one under the other: in each folder first its folders, and then the designs in the order in which they are given. */
export function rowsOf({ roots, inside, unfolded }: Pick<Folders, "roots" | "inside" | "unfolded">, designs: Listed[] = NONE): Line[] {
  const lying = new Map<string, Listed[]>();
  for (const one of designs) lying.set(keyOf(one), [...(lying.get(keyOf(one)) ?? []), one]);
  const in_ = (where: Where) => lying.get(keyOf(where)) ?? NONE;
  const under = (one: Branch): Line[] => [
    one,
    ...(one.open ? (inside[keyOf(one)] ?? []) : []).flatMap(({ name, path, more }) => under(row({ root: one.root, path }, name, one.level + 1, more))),
    ...(one.open ? in_(one) : NONE).map((design): Leaf => ({ root: one.root, path: one.path, design, level: one.level + 1 })),
  ];
  const row = (where: Where, name: string, level: number, folders: boolean): Branch => {
    const more = folders || in_(where).length > 0;
    return { ...where, name, level, more, open: more && unfolded.includes(keyOf(where)), there: true };
  };
  return roots.flatMap(({ id, name, shown, there }) => {
    const root = { root: id, path: "" };
    return under({ ...(there ? row(root, name, 1, inside[keyOf(root)]?.length !== 0) : { ...root, name, level: 1, more: false, open: false }), there, shown });
  });
}

/** So long a design is held over a folded folder until it unfolds. */
const HELD = 600;

/** What the tree has to know of designs, where it shows them too. */
interface Designs {
  all: Listed[];
  /** The one that is open, or was last. */
  open: string | null;
  onOpen: (one: Listed) => void;
  instead: (one: Listed) => ReactNode;
  menu: (one: Listed) => ReactNode;
  /** It can be taken along with the mouse. */
  drag: (one: Listed) => object;
}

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
  designs?: Designs;
}

/** Folders in folders, with the designs in them or without. With the arrow keys one goes through them, unfolds them and folds them, and with Enter one opens one. */
export function Tree({ folders, label, here, onGo, drops, instead, menu, designs }: TreeProps) {
  const { roots, inside, unfolded, fold } = folders;
  const all = designs?.all;
  const rows = useMemo(() => rowsOf({ roots, inside, unfolded }, all), [roots, inside, unfolded, all]);
  const [at, setAt] = useState<string | null>(null); // here the keyboard is, or was last
  const list = useRef<HTMLDivElement>(null);
  const stop = rows.find((row) => nameOfLine(row) === at) ?? rows.find((row) => here && same(row, here)) ?? rows[0];

  const held = rows.find((row) => !isLeaf(row) && keyOf(row) === drops?.over && row.more && !row.open);
  const [root, path] = [held?.root, held?.path];
  useEffect(() => {
    if (root === undefined || path === undefined) return;
    const timer = window.setTimeout(() => fold({ root, path }, true), HELD);
    return () => window.clearTimeout(timer);
  }, [root, path, fold]);

  const press = (event: KeyboardEvent<HTMLElement>, row: Line) => {
    const now = rows.indexOf(row);
    const to = (one: number) => () => list.current?.querySelectorAll<HTMLElement>("[role=treeitem]")[one]?.focus();
    const up = to(rows.findLastIndex((one, at) => at < now && one.level < row.level));
    const go = () => (isLeaf(row) ? designs?.onOpen(row.design) : onGo(row));
    const does = {
      ArrowDown: to(Math.min(now + 1, rows.length - 1)),
      ArrowUp: to(Math.max(now - 1, 0)),
      Home: to(0),
      End: to(rows.length - 1),
      ArrowRight: isLeaf(row) ? () => undefined : row.open ? to(now + 1) : () => row.more && fold(row, true),
      ArrowLeft: !isLeaf(row) && row.open ? () => fold(row, false) : up,
      Enter: go,
      " ": go,
    }[event.key];
    if (!does) return;
    event.preventDefault();
    event.stopPropagation(); // a list around it has arrow keys of its own
    does();
  };

  return (
    <div className="tree" role="tree" aria-label={label} ref={list}>
      {rows.map((row) => {
        const deep = { "--level": row.level - 1 } as React.CSSProperties;
        const stops = { tabIndex: row === stop ? 0 : -1, onFocus: () => setAt(nameOfLine(row)), onKeyDown: (event: KeyboardEvent<HTMLElement>) => press(event, row) };
        if (isLeaf(row)) {
          const { design } = row;
          const field = designs?.instead(design);
          if (field) return <div key={nameOfLine(row)} className="branch" role="none" style={deep}>{field}</div>;
          return (
            <div key={nameOfLine(row)} className="branch" role="none" style={deep} data-design onContextMenu={byRightButton}>
              <div role="treeitem" aria-label={design.title} aria-level={row.level} aria-current={design.id === designs?.open ? "true" : undefined} data-hint={design.title} {...stops} onClick={() => designs?.onOpen(design)} {...drops?.beside(row)} {...designs?.drag(design)}>
                <i className="twist" aria-hidden="true" />
                <Thumb design={design.id} number={shownOf(design)} later />
                <span>{design.title}</span>
              </div>
              {designs?.menu(design)}
            </div>
          );
        }
        const other = instead?.(row);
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
              {...stops}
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
