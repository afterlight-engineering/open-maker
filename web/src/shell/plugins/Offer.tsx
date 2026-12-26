import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import type { Plugin } from "../../api/types";
import { IconButton } from "../../components/Icon";
import { keep, kept } from "../../lib/kept";
import { Details } from "./Details";
import { fitting } from "./fits";
import { ItsPicture } from "./ItsPicture";
import "./plugins.css";
import { Press } from "./Press";
import { goesOn, usePlugins } from "./usePlugins";

const KEY = "open-maker.not-offered";
const names = (value: unknown): string[] => (Array.isArray(value) ? value.filter((one): one is string => typeof one === "string") : []);

/** Whoever sends a first message comes from the start page into the design, and what was offered there comes along. */
let last = { words: "", at: -Infinity };
export const justSent = () => (performance.now() - last.at < 5000 ? last.words : "");
export const isSent = (words: string) => void (last = { words, at: performance.now() });

const noted = () => undefined; // the list at the left has a sign for what is being fetched, and hears of it with the next look

const ready = (plugin: Plugin) => plugin.on && !goesOn(plugin) && (!plugin.programs.length || plugin.programs_allowed);

/**
 * One line beside the box, when what somebody writes calls for a plugin that isn't on: what it is, and the one thing to press. Nothing is ever
 * added by itself, and one that is sent away isn't offered again. `onHeld`: whether it has to stay, although no word calls for it any more.
 */
export function Offer({ words, own, onHeld }: { words: string; own: boolean; onHeld?: (held: boolean) => void }) {
  const { plugins, wrong, ...does } = usePlugins(noted, true);
  const [hushed, setHushed] = useState(() => names(kept(KEY)));
  /** The one that was pressed, and what was written then. It stays until one writes something else and nothing goes on with it any more. */
  const [taken, setTaken] = useState<{ name: string; words: string } | null>(null);
  const [opened, setOpened] = useState(false);

  const mine = plugins?.find((one) => one.listed && one.name === taken?.name);
  const held = mine !== undefined && (opened || mine.job !== null || taken?.words === words);
  const plugin = held ? mine : fitting(plugins ?? [], words, own, hushed);
  useEffect(() => {
    onHeld?.(held);
    return () => onHeld?.(false);
  }, [held, onHeld]);
  if (!plugin) return null;
  const take = () => setTaken({ name: plugin.name, words });
  const hush = () => {
    setTaken(null);
    if (ready(plugin)) return;
    setHushed([...hushed, plugin.name]);
    keep(KEY, [...new Set([...names(kept(KEY)), plugin.name])]);
  };
  const open = () => {
    take();
    setOpened(true);
  };
  const [is, failed] = [ready(plugin), plugin.job?.state === "failed" ? plugin.job.says : wrong];
  return (
    <>
      <div className="offer" role="status">
        <ItsPicture plugin={plugin} />
        <p>
          <button type="button" className="opens" onClick={open}>{is ? `${plugin.title} is on` : `${plugin.title} could help here`}</button>
          <small className={failed ? "red" : undefined}>{failed || (is ? "Your AI has it from your next message on." : plugin.description)}</small>
        </p>
        {is ? null : plugin.programs.length ? (
          <div className="press"><button type="button" className="done" onClick={open}>See how</button></div>
        ) : plugin.installed && !plugin.job ? (
          <div className="press"><button type="button" className="done" onClick={() => { take(); void does.turn(plugin.name, true); }}>Turn it on</button></div>
        ) : (
          <div onClickCapture={take}><Press plugin={plugin} does={does} /></div>
        )}
        {goesOn(plugin) ? null : <IconButton icon="close" label={is ? "Close" : `Don’t offer ${plugin.title} again`} onClick={hush} />}
      </div>
      {opened ? createPortal(<Details plugin={plugin} does={does} onClose={() => setOpened(false)} />, document.body) : null}
    </>
  );
}
