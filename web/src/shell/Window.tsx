import { useEffect, useRef, useState, type ReactNode } from "react";
import { Group, Panel, Separator, type PanelImperativeHandle } from "react-resizable-panels";
import { keys } from "../bring/context";
import { OpenMaker } from "../components/Icon";
import { size } from "../lib/sizes";
import { useFollow, useWidths } from "../lib/widths";
import { Beta, Sign } from "./signs";
import type { Shell } from "./useShell";
import { APP } from "./words";

interface WindowProps {
  shell: Shell;
  /** What stands in the bar after the name, which leads home from everywhere: in a design its title, undo, redo and the version. */
  bar?: ReactNode;
  /** The list: `<Sidebar />`. */
  list: ReactNode;
  /** What stands beside it, each in a `frame`: a page, the start page, or a design with its columns. */
  children: ReactNode;
  /** A design is open. It has the whole width, and brings its own columns. */
  designOpen: boolean;
  /** An AI works or something is being drawn, here or in another design. */
  busy?: boolean;
  /** Something in the list waits for somebody, such as an update. While the list is folded away, its button has a small mark. */
  news?: string | undefined;
  /** A sheet lies over it. What goes on in here goes on, but nothing can be pressed. */
  under?: boolean;
  /** On a phone: in a design the first button leads back to all of them, and the list comes from there. */
  small?: boolean;
  onNew: () => void;
  onDesigns: () => void;
  onSettings: () => void;
  /** Looks for a new version, and shows where one sees what came of it. */
  onUpdates?: () => void;
  onRelaunch?: () => void;
}

/** The one window: a bar and a list on the ground, and one card in the middle. The border between them can be moved, and is remembered. */
export function Window({ shell: { folded, over, onFold }, bar, list, children, designOpen, busy = false, news, under = false, small = false, onNew, onDesigns, onSettings, onUpdates, onRelaunch }: WindowProps) {
  const least = size("--side-least"); // narrower, and a line of the list would be cut off. Drawn further than that, the list folds away
  const { widths, onLayoutChanged } = useWidths("open-maker.widths", { list: size("--side") });
  const kept = useRef(widths.list);
  useEffect(() => {
    kept.current = widths.list;
  }, [widths.list]);
  // The columns find their width in the first moments. Until then nothing glides, or the list would be seen moving with each new load.
  const [begins, setBegins] = useState(true);
  useEffect(() => {
    const then = window.setTimeout(() => setBegins(false), 600);
    return () => window.clearTimeout(then);
  }, []);
  const beside = !over;
  const panel = useRef<PanelImperativeHandle>(null);
  useFollow(panel, widths.list);
  // Button, keyboard and dragging do the same: the list stays in its place and only gets no width.
  const gone = useRef(folded);
  const goes = useRef<{ away: boolean; until: number } | null>(null); // it opens or closes by itself: until it is there, its width says nothing. On a busy computer that takes a while
  const stood = useRef(false); // nor does it before it was drawn for the first time: then it is 0, and nobody folded it away
  useEffect(() => {
    if (!beside) stood.current = false;
  }, [beside]);
  const there = useRef(false);
  useEffect(() => {
    const it = panel.current;
    // Beside the page it comes with the width it should have (`defaultSize`). The package doesn't know it yet, and would stop the page if it were told one.
    if (!beside || !there.current) gone.current = folded;
    there.current = beside;
    if (!it || gone.current === folded) return;
    gone.current = folded;
    goes.current = { away: folded, until: performance.now() + 3000 };
    if (folded) it.collapse();
    else it.resize(Math.max(kept.current, least));
  }, [beside, folded, least]);
  const drawn = (width: number) => {
    const away = width < 1;
    if (!away) stood.current = true;
    if (!stood.current) return;
    if (goes.current && performance.now() < goes.current.until) {
      if (away === goes.current.away) goes.current = null;
      return;
    }
    if (away === gone.current) return;
    gone.current = away;
    onFold();
  };
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey) || event.shiftKey || event.altKey) return;
      const does = { b: onFold, ",": onSettings }[event.key];
      if (!does) return;
      event.preventDefault();
      does();
    };
    // The app has menus, and asks for the same with an event: `desktop/src/menu.ts`.
    const menus: Record<string, () => void> = { list: onFold, new: onNew, designs: onDesigns, settings: onSettings, ...(onUpdates && { updates: onUpdates }), ...(onRelaunch && { relaunch: onRelaunch }) };
    const asked = (event: Event) => menus[(event as CustomEvent<string>).detail]?.();
    document.addEventListener("keydown", press);
    window.addEventListener("open-maker", asked);
    return () => {
      document.removeEventListener("keydown", press);
      window.removeEventListener("open-maker", asked);
    };
  }, [onFold, onNew, onDesigns, onSettings, onUpdates, onRelaunch]);
  const button = folded ? `Show the list${news ? `. ${news}` : ""}` : "Fold the list away";
  return (
    <div className="window" data-begins={begins || undefined} data-app={APP} data-design={designOpen || undefined} data-busy={busy || undefined} inert={under}>
      <header className="strip">
        {small && designOpen ? <button type="button" className="icon-button" aria-label="Back to my projects" onClick={onDesigns}><Sign name="back" /></button> : <button type="button" className="icon-button" data-news={(folded && news) || undefined} aria-label={button} data-hint={button} data-hotkey={keys("B")} aria-expanded={!folded} onPointerDown={(event) => event.stopPropagation()} onClick={onFold}><Sign name="list" /></button>}
        <button type="button" className="text-button brand" data-hint="A new design" onClick={onNew}><OpenMaker /> <b>Open Maker</b></button>
        {designOpen ? null : <Beta />}
        {bar}
      </header>
      <Group orientation="horizontal" onLayoutChanged={onLayoutChanged}>
        {beside ? <Panel key="list" id="list" groupResizeBehavior="preserve-pixel-size" panelRef={panel} defaultSize={folded ? 0 : Math.max(widths.list, least)} minSize={least} maxSize={size("--side-most")} collapsible collapsedSize={0} collapsedThreshold={80} onResize={(size) => drawn(size.inPixels)}>{list}</Panel> : null}
        {beside ? <Separator key="edge" className="edge" aria-label="Width of the list" /> : null}
        <Panel key="room" id="room"><div className="room" data-beside={(beside && !folded) || undefined}>{children}</div></Panel>
      </Group>
      {over ? list : null}
    </div>
  );
}
