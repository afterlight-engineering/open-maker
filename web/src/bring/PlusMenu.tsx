import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode, type RefObject } from "react";
import type { Plugin } from "../api/types";
import { Icon } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { Thumb } from "../shell/Thumb";
import { said } from "../state";
import { bring } from "./api";
import type { Command } from "./commands";
import { keys, useAround } from "./context";
import { edgesOf, first, Floating, usePressElsewhere, walk } from "./Floating";
import { aboveOrBelow, toTheSide } from "./place";
import { Drawing, type Drawn } from "./signs";
import { isHosted, useHosted } from "../lib/hosted";

type Second = "design" | "slash" | "plugins";
/** Printing with us belongs to the program. It is no plugin to anybody who looks, and nobody switches it off. */
const PART_OF_IT = "have-it-printed";
const MEANT = 140; // milliseconds: a pointer that only passes over a line doesn't want its list

interface PlusMenuProps {
  /** The large box of the start page has its room below. */
  below?: boolean;
  backTo: RefObject<HTMLElement | null>;
  onCommand: (command: Command) => void;
}

/** The plus: what one can add to a message, and what else there is. One sign and one short line each. */
export function PlusMenu({ below = false, backTo, onCommand }: PlusMenuProps) {
  const { brought, commands, designs, onFiles, onPlugins, onSwitched } = useAround();
  const [open, setOpen] = useState(false);
  const [second, setSecond] = useState<Second | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const beside = useRef<HTMLDivElement>(null);
  const lines = useRef<Partial<Record<Second, HTMLButtonElement | null>>>({});
  const timer = useRef(0);
  const byKey = useRef(false);
  const plugins = usePlugins(open, onSwitched);
  const hosted = useHosted();

  const close = () => {
    window.clearTimeout(timer.current);
    setSecond(null);
    setOpen(false);
  };
  const back = () => {
    if (second) lines.current[second]?.focus({ preventScroll: true });
    setSecond(null);
  };
  useEscape(() => { close(); button.current?.focus({ preventScroll: true }); }, open);
  useEscape(back, second !== null);
  usePressElsewhere(open, [button, list, beside], close);
  useEffect(() => {
    if (open) first(list.current);
    return () => window.clearTimeout(timer.current);
  }, [open]);
  useEffect(() => {
    if (second && byKey.current) first(beside.current);
  }, [second]);

  const then = (does: () => void) => () => {
    close();
    backTo.current?.focus({ preventScroll: true });
    does();
  };
  const show = (which: Second | null, key = false) => {
    window.clearTimeout(timer.current);
    if (second && beside.current?.contains(document.activeElement)) lines.current[second]?.focus({ preventScroll: true });
    byKey.current = key;
    setSecond(which);
  };
  /** Only when it moves: a menu that opens under a pointer at rest belongs to the keyboard. */
  const over = (which: Second | null) => (event: PointerEvent) => {
    if (!event.movementX && !event.movementY) return;
    window.clearTimeout(timer.current);
    if (which !== second) timer.current = window.setTimeout(() => show(which), MEANT);
  };
  const press = (event: KeyboardEvent) => {
    if (walk(event, list.current)) return;
    if (event.key === "Tab") close();
    const which = (Object.keys(lines.current) as Second[]).find((one) => lines.current[one] === document.activeElement);
    if (which && ["ArrowRight", "Enter", " "].includes(event.key)) {
      event.preventDefault();
      if (second === which) first(beside.current);
      show(which, true);
    }
  };

  const line = (sign: Drawn, says: string, does: () => void, right?: ReactNode, not?: boolean) => (
    <button type="button" role="menuitem" aria-disabled={not || undefined} onPointerMove={over(null)} onClick={not ? undefined : then(does)}>
      <Drawing of={sign} /> <b>{says}</b> {right}
    </button>
  );
  const more = (which: Second, sign: Drawn, says: string) => (
    <button ref={(one) => { lines.current[which] = one; }} type="button" role="menuitem" aria-haspopup="menu" aria-expanded={second === which} onPointerMove={over(which)} onClick={() => show(which)}>
      <Drawing of={sign} /> <b>{says}</b> <Drawing of="more" size="small" />
    </button>
  );
  const names: Record<Second, string> = { design: "One of my designs", slash: "Slash commands", plugins: "Plugins" };
  const ready = brought.takes !== undefined;

  return (
    <>
      <button ref={button} type="button" className="icon-button" aria-label="Add something" data-hint="Add something" data-more="Files, photos, a design of yours or a plugin" aria-haspopup="menu" aria-expanded={open} onClick={() => (open ? close() : setOpen(true))}><Icon name="plus" /></button>
      {open ? (
        <Floating list={list} label="Add something" of="plus" onKeyDown={press} where={(size, window) => button.current && aboveOrBelow(button.current.getBoundingClientRect(), size, window, below ? "below" : "above")}>
          {line("files", "Add files or photos", onFiles, <kbd>{keys("U")}</kbd>, !ready)}
          {hosted ? null : line("folder", "Add folder", brought.folder, null, !brought.takes?.folder)}
          {more("design", "design", names.design)}
          {more("slash", "slash", names.slash)}
          {more("plugins", "plugins", names.plugins)}
        </Floating>
      ) : null}
      {open && second ? (
        <Floating
          key={second}
          list={beside}
          label={names[second]}
          of={second}
          onPointerEnter={() => window.clearTimeout(timer.current)}
          onKeyDown={(event) => {
            if (event.key === "Tab") close();
            if (walk(event, beside.current) || event.key !== "ArrowLeft") return;
            event.preventDefault();
            back();
          }}
          where={(size, window) => {
            const [all, line] = [list.current, lines.current[second]];
            if (!all || !line) return null;
            const edges = edgesOf(all);
            const top = edges.top + line.offsetTop - all.scrollTop;
            return toTheSide({ left: edges.left + line.offsetLeft, right: edges.right, top, bottom: top + line.offsetHeight }, edges, size, window);
          }}
        >
          {second === "design" ? (
            designs.length ? (
              designs.map((one) => (
                <button key={one.id} type="button" role="menuitem" onClick={then(() => brought.design(one.id))}><Thumb design={one.id} number={one.shown} /> <b>{one.title}</b></button>
              ))
            ) : <p>There is no other design yet.</p>
          ) : second === "slash" ? (
            commands.map((command) => <CommandLine key={command.name} command={command} onPress={then(() => onCommand(command))} />)
          ) : (
            <Plugins {...plugins} onMore={then(onPlugins)} />
          )}
        </Floating>
      ) : null}
    </>
  );
}

/** Its name, and in soft words what it does. One that can't be used right now says why when it is pressed. */
export function CommandLine({ command, onPress, ...rest }: { command: Command; onPress: () => void } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" role="menuitem" data-not={command.not ? "" : undefined} onClick={onPress} {...rest}>
      <b>/{command.name}{command.takes ? <i> {command.takes}</i> : null}</b> <span>{command.says}</span>
    </button>
  );
}

/** Asked for as soon as the menu opens, so that its second list is whole at once. */
function usePlugins(open: boolean, onSwitched: () => void) {
  const [plugins, setPlugins] = useState<Plugin[] | null>(null);
  const [wrong, setWrong] = useState("");
  const answer = (asked: Promise<{ plugins: Plugin[] }>) => asked.then((all) => { setPlugins(all.plugins); setWrong(""); return true; }, (error: unknown) => { setWrong(said(error)); return false; });
  useEffect(() => {
    if (open) void answer(bring.plugins());
  }, [open]);
  return {
    installed: plugins?.filter((plugin) => plugin.installed && plugin.name !== PART_OF_IT),
    wrong,
    onTurn: (plugin: Plugin) => void answer(bring.plugin(plugin.name, !plugin.on)).then((done) => done && onSwitched()),
  };
}

/** The installed ones, each with a switch. */
function Plugins({ installed, wrong, onTurn, onMore }: ReturnType<typeof usePlugins> & { onMore: () => void }) {
  return (
    <>
      {installed?.map((plugin) => (
        <button key={plugin.name} type="button" role="menuitemcheckbox" aria-checked={plugin.on} onClick={() => onTurn(plugin)}><b>{plugin.title}</b> <i className="flip" aria-hidden="true" /></button>
      ))}
      {installed?.length === 0 ? <p>None yet</p> : null}
      {wrong ? <p className="red" role="alert">{wrong}</p> : null}
      <button type="button" role="menuitem" onClick={onMore}><b>{isHosted() ? "All plugins" : "Get more"}</b></button>
    </>
  );
}
