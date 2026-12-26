import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { AreaSelection, Health } from "../api/types";
import { Cards, PlusMenu, useAround, useSlash } from "../bring";
import { useTyped } from "../lib/typed";
import { wholeUndo } from "../lib/wholeUndo";
import { Offer, isSent, justSent } from "../shell/plugins/Offer";
import { isCalled } from "../shell/plugins/fits";
import type { Maker } from "../state";
import { GettingReady } from "./GettingReady";
import { Icon } from "./Icon";
import { PickAI, usable } from "./PickAI";
import { GoodFor, LastOnes, PickIncluded, isIncluded } from "./PickIncluded";
import { PickModel } from "./PickModel";
import { OUR_APP } from "../shell/places";

export interface BoxProps {
  health: Health | null;
  does: Maker["ai"];
  working: boolean;
  /** The large one of the start page. */
  large?: boolean;
  placeholder: string;
  /** Which box it is. What was typed into it is there again when the page comes back. */
  of?: string;
  /** Words to begin with, put in from outside. */
  words?: string;
  /** Something that comes back into it, before what stands there. */
  back?: { text: string } | null;
  spot: AreaSelection | null;
  onSpot: (spot: null) => void;
  onSettings: () => void;
  /** Says whether it was sent. */
  onSend: (message: string) => Promise<boolean>;
  /** While the AI works: this one waits until it is done. */
  onWait?: ((message: string) => void) | undefined;
  onStop: () => void;
  /** Beside the plus: something quiet about what comes of it. */
  children?: ReactNode;
}

/** Where one says what one wants, on the start page and in a design alike: more at the left, at the right whose AI, and send. */
export function Box({ health, does, working, large = false, placeholder, of = "new", words: given = "", back = null, spot, onSpot, onSettings, onSend, onWait, onStop, children }: BoxProps) {
  const [words, setWords] = useState(given);
  const gone = useTyped(`box:${of}`, words, setWords);
  const [asked, setAsked] = useState(() => (large ? "" : justSent())); // an offer stays while its message is being answered
  const [needed, setNeeded] = useState(false); // somebody wrote, and there is no AI that could answer
  const field = useRef<HTMLTextAreaElement>(null);
  const model = useRef<HTMLButtonElement>(null);
  const sent = useRef(0);
  const soon = useRef(false); // sent while a file was still being read: it goes as soon as that is done
  const ai = health?.ais.find((one) => one.chosen) ?? null;
  const hosted = health?.hosted === true;
  const ours = hosted && ai !== null && isIncluded(ai);

  const [before, setBefore] = useState(given);
  if (given !== before) {
    setBefore(given);
    setWords(given);
  }
  const [came, setCame] = useState(back);
  if (back !== came) {
    setCame(back);
    if (back) setWords((now) => [back.text, now].filter((one) => one.trim()).join("\n\n"));
  }
  useEffect(() => {
    if (given || large || back) field.current?.focus();
  }, [given, large, back]);
  useLayoutEffect(() => wholeUndo(field.current), []);
  useLayoutEffect(() => {
    const area = field.current;
    if (!area) return;
    area.style.height = "auto";
    area.style.height = `${Math.min(area.scrollHeight, 160)}px`;
  }, [words]);
  useEffect(() => {
    if (spot) field.current?.focus();
  }, [spot]);
  const { brought, commands } = useAround();
  const pickModel = () => (usable(ai) && model.current ? model.current.click() : onSettings());
  const slash = useSlash({ words, setWords, field, below: large, say: brought.say, commands: commands.map((one) => (one.name === "model" ? { ...one, run: pickModel } : one)) });
  const send = async () => {
    const message = words.trim();
    if (!message || slash.run(message) || (working && !onWait)) return;
    if (brought.reading) return void (soon.current = true);
    if (!usable(ai)) return setNeeded(true); // the words stay, and can be sent once there is one
    sent.current = Date.now();
    setWords("");
    setAsked(message);
    isSent(message);
    gone();
    if (working) return onWait?.(message);
    if (await onSend(message)) return;
    setWords((now) => now || message);
  };
  useEffect(() => {
    soon.current = false; // another design is open now, and it was not meant for that one
  }, [of]);
  const latest = useRef(send);
  useEffect(() => {
    latest.current = send;
  });
  const adds = working && onWait !== undefined && words.trim() !== ""; // then there are two round buttons
  const wrong = brought.waiting.some((card) => card.trouble !== "");
  const about = words.trim() ? words : asked;
  const offer = !slash.list && isCalled(health?.plugins_when, about) ? <Offer words={about} own={ai?.id !== "api-key"} /> : null;
  useEffect(() => {
    if (brought.reading || !soon.current) return;
    soon.current = false;
    if (!wrong) void latest.current();
  }, [brought.reading, wrong]);
  return (
    <div className="box" data-large={large || undefined}>
      {large ? null : offer}
      <form onSubmit={(event) => { event.preventDefault(); void send(); }}>
        <Cards />
        {spot ? (
          <div className="along">
            <button type="button" onClick={() => onSpot(null)} data-hint="Take it away"><img src={spot.image} alt="" /> {spot.what?.says ?? "This spot"} <Icon name="close" size="small" /></button>
          </div>
        ) : null}
        <textarea
          ref={field}
          rows={1}
          aria-label="Your message"
          maxLength={health?.message_chars}
          placeholder={placeholder}
          value={words}
          onChange={(event) => { soon.current = false; setWords(event.target.value); }}
          {...slash.field}
          onKeyDown={(event) => { if (slash.press(event)) return; if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(); } }}
        />
        <div className="under">
          <PlusMenu below={large} backTo={field} onCommand={slash.choose} />
          {children}
          <i className="space" />
          {ours ? <PickIncluded ai={ai} left={health.left} opener={model} backTo={field} onOpen={() => void does.look().catch(() => undefined)} onModel={(model) => void does.change({ id: ai.id, model }).catch(() => undefined)} /> : hosted ? null : <PickAI ais={health?.ais ?? []} does={does} onSettings={onSettings} backTo={field} />}
          {ai && usable(ai) ? <PickModel ai={ai} only={ours ? "thinking" : undefined} backTo={field} opener={ours ? undefined : model} onModel={(model) => void does.change({ id: ai.id, model }).catch(() => undefined)} onThinking={(thinking) => void does.change({ id: ai.id, thinking }).catch(() => undefined)} /> : null}
          {working ? (
            // A second tap of an impatient finger must not stop what it has just sent.
            <button type="button" className="go" data-beside={adds || undefined} aria-label="Stop" data-hint="Stop" onClick={() => Date.now() - sent.current > 350 && onStop()}><i className="square" /></button>
          ) : null}
          {!working || adds ? <button type="submit" className="go" aria-label="Send" data-hint={working ? "Goes as soon as your AI is done" : "Send"} data-hotkey="Enter" disabled={!words.trim()}><Icon name="send" /></button> : null}
        </div>
      </form>
      {slash.list}
      {large ? offer : null}
      {large ? <GoodFor health={health} /> : null}
      {hosted ? <GettingReady /> : null}
      {health?.left?.full ? <p className="under-box" role="status">{health.left.full} Your text stays here.</p> : health?.left?.share === 0 ? <UsedUp ownKey={health.own_key === true} onSettings={onSettings} /> : ours && words.trim() ? <LastOnes ai={ai} left={health.left} /> : null}
      {ai?.state === "failed" ? (
        <p className="under-box red" role="alert">{ai.says} <button type="button" className="link" onClick={() => void does.test(ai.id).catch(() => undefined)}>Try it again</button></p>
      ) : ai?.state === "signed_out" ? (
        <p className="under-box" role="status">{ai.says} <button type="button" className="link" onClick={() => void does.look().catch(() => undefined)}>I did</button></p>
      ) : needed && !usable(ai) ? (
        hosted ? <p className="under-box" role="alert">{ai?.says}</p> : <p className="under-box" role="alert">For this it needs an AI of yours. <button type="button" className="link" onClick={onSettings}>See which ones it can use</button></p>
      ) : null}
    </div>
  );
}

/** What was written stays in the box above it. */
function UsedUp({ ownKey, onSettings }: { ownKey: boolean; onSettings: () => void }) {
  return (
    <div className="under-box used-up" role="status">
      <p>You’ve used all of your credits. Your text stays here. {ownKey ? "Continue here with your own API key, or in the free app with your own AI." : "Continue in the free app with your own AI."}</p>
      {ownKey ? <button type="button" className="done" onClick={onSettings}>Use your own API key</button> : null}
      <a className="done" href={OUR_APP} target="_blank" rel="noopener noreferrer">Get the free app</a>
    </div>
  );
}
