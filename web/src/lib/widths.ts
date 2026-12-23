import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import type { GroupProps, PanelImperativeHandle } from "react-resizable-panels";

/**
 * How wide somebody drew the panels. It is kept as a share of what is usual on that kind of screen, so a panel that was drawn a
 * little wider is a little wider on a large screen too. The package itself remembers shares of the group, and those are other widths
 * in another window or beside the list. The names are the panels' ids, `usual` are their widths here (sizes.css).
 */
export function useWidths<Name extends string>(key: string, usual: Record<Name, number>) {
  const [drawn, setDrawn] = useState<Record<string, number>>(() => kept(key));
  const widths = Object.fromEntries(Object.entries<number>(usual).map(([name, width]) => [name, Math.round(width * (drawn[name] ?? 1))])) as Record<Name, number>;
  const now = JSON.stringify({ usual, widths });
  const onLayoutChanged = useCallback<NonNullable<GroupProps["onLayoutChanged"]>>((_layout, { isUserInteraction }) => {
    if (!isUserInteraction) return;
    const { usual, widths } = JSON.parse(now) as { usual: Record<string, number>; widths: Record<string, number> };
    setDrawn((before) => {
      const after = { ...before };
      for (const name of Object.keys(usual)) {
        const width = document.getElementById(name)?.getBoundingClientRect().width ?? 0;
        if (width && Math.abs(width - widths[name]!) > 1) after[name] = width / usual[name]!; // folded away, it keeps its width for the next time
      }
      try {
        window.localStorage.setItem(key, JSON.stringify(after));
      } catch {
        // Then they are as at the first start next time.
      }
      return after;
    });
  }, [key, now]);
  return { widths, onLayoutChanged };
}

/** The window came to another kind of screen: the panel takes the width that it has there. */
export function useFollow(panel: RefObject<PanelImperativeHandle | null>, width: number) {
  const before = useRef(width);
  useEffect(() => {
    if (before.current === width) return;
    before.current = width;
    // A moment later: until then the limits of the other screen hold.
    const frame = window.requestAnimationFrame(() => {
      if (panel.current && !panel.current.isCollapsed()) panel.current.resize(width);
    });
    return () => window.cancelAnimationFrame(frame);
  }, [panel, width]);
}

/** More than this many times the usual width is no share: until 0.1.0 it was kept in pixels. */
const SHARE = 5;

function kept(key: string): Record<string, number> {
  try {
    const found: unknown = JSON.parse(window.localStorage.getItem(key) ?? "{}");
    return Object.fromEntries(Object.entries(found as object).filter(([, share]) => typeof share === "number" && share > 0 && share < SHARE));
  } catch {
    return {};
  }
}
