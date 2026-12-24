import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { AreaSelection, Health } from "../api/types";
import { Cards, PlusMenu, useAround, useSlash } from "../bring";
import { useTyped } from "../lib/typed";
import { wholeUndo } from "../lib/wholeUndo";
import type { Maker } from "../state";
import { Icon } from "./Icon";
import { PickAI, usable } from "./PickAI";
import { PickModel } from "./PickModel";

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
  spot: AreaSelection | null;
  onSpot: (spot: null) => void;
  onSettings: () => void;
  /** Says whether it was sent. */
  onSend: (message: string) => Promise<boolean>;
  onStop: () => void;
  /** Beside the plus: something quiet about what comes of it. */
  children?: ReactNode;
}

/** Where one says what one wants, on the start page and in a design alike: more at the left, at the right whose AI, and send. */
export function Box({ health, does, working, large = false, placeholder, of = "new", words: given = "", spot, onSpot, onSettings, onSend, onStop, children }: BoxProps) {
  const [words, setWords] = useState(given);
  useTyped(`box:${of}`, words, setWords);
  const [needed, setNeeded] = useState(false); // somebody wrote, and there is no AI that could answer
  const field = useRef<HTMLTextAreaElement>(null);
  const model = useRef<HTMLButtonElement>(null);
  const sent = useRef(0);
  const soon = useRef(false); // sent while a file was still being read: it goes as soon as that is done
  const ai = health?.ais.find((one) => one.chosen) ?? null;

  const [before, setBefore] = useState(given);
  if (given !== before) {
    setBefore(given);
    setWords(given);
  }
  useEffect(() => {
    if (given || large) field.current?.focus();
  }, [given, large]);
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
  const pickModel = () => (usable(ai) ? model.current?.click() : onSettings());
  const slash = useSlash({ words, setWords, field, below: large, say: brought.say, commands: commands.map((one) => (one.name === "model" ? { ...one, run: pickModel } : one)) });
  const send = async () => {
    const message = words.trim();
    if (!message || slash.run(message) || working) return;
    if (brought.reading) return void (soon.current = true);
    if (!usable(ai)) return setNeeded(true); // the words stay, and can be sent once there is one
    sent.current = Date.now();
    setWords("");
    if (await onSend(message)) return;
    setWords((now) => now || message);
  };
  const latest = useRef(send);
  useEffect(() => {
    latest.current = send;
  });
  const wrong = brought.waiting.some((card) => card.trouble !== "");
  useEffect(() => {
    if (brought.reading || !soon.current) return;
    soon.current = false;
    if (!wrong) void latest.current();
  }, [brought.reading, wrong]);
  return (
    <div className="box" data-large={large || undefined}>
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
          <PickAI ais={health?.ais ?? []} does={does} onSettings={onSettings} backTo={field} />
          {ai && usable(ai) ? <PickModel ai={ai} backTo={field} opener={model} onModel={(model) => void does.change({ id: ai.id, model }).catch(() => undefined)} onThinking={(thinking) => void does.change({ id: ai.id, thinking }).catch(() => undefined)} /> : null}
          {working ? (
            // A second tap of an impatient finger must not stop what it has just sent.
            <button type="button" className="go" aria-label="Stop" data-hint="Stop" onClick={() => Date.now() - sent.current > 350 && onStop()}><i className="square" /></button>
          ) : (
            <button type="submit" className="go" aria-label="Send" data-hint="Send" data-hotkey="Enter" disabled={!words.trim()}><Icon name="send" /></button>
          )}
        </div>
      </form>
      {slash.list}
      {ai?.state === "failed" ? (
        <p className="under-box red" role="alert">{ai.says} <button type="button" className="link" onClick={() => void does.test(ai.id).catch(() => undefined)}>Try it again</button></p>
      ) : ai?.state === "signed_out" ? (
        <p className="under-box" role="status">{ai.says} <button type="button" className="link" onClick={() => void does.look().catch(() => undefined)}>I did</button></p>
      ) : needed && !usable(ai) ? (
        <p className="under-box" role="alert">For this it needs an AI of yours. <button type="button" className="link" onClick={onSettings}>See which ones it can use</button></p>
      ) : null}
    </div>
  );
}
