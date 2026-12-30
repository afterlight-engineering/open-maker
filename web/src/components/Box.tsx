import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { AreaSelection, Health } from "../api/types";
import { Cards, PlusMenu, useAround, useSlash } from "../bring";
import { giveBack, useTyped } from "../lib/typed";
import { cannotVerify, localEdit } from "../lib/verified";
import { wholeUndo } from "../lib/wholeUndo";
import { Offer, isSent, justSent } from "../shell/plugins/Offer";
import { isCalled } from "../shell/plugins/fits";
import type { Maker } from "../state";
import { Icon } from "./Icon";
import { PickAI, usable } from "./PickAI";
import { GoodFor, LastOnes, PickIncluded, isIncluded } from "./PickIncluded";
import { PickModel } from "./PickModel";
import { opensSignIn } from "../lib/signIn";
import { UsedUp, WhyNot } from "./WhyNot";

export interface BoxProps {
  health: Health | null;
  does: Maker["ai"];
  working: boolean;
  /** The large one of the start page. */
  large?: boolean;
  saved?: boolean;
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
export function Box({ health, does, working, large = false, saved = false, placeholder, of = "new", words: given = "", back = null, spot, onSpot, onSettings, onSend, onWait, onStop, children }: BoxProps) {
  const [words, setWords] = useState(given);
  const gone = useTyped(`box:${of}`, words, setWords);
  const [asked, setAsked] = useState(() => (large ? "" : justSent())); // an offer stays until one writes again
  const [held, setHeld] = useState(false); // somebody took it: what it says next, and its sheet, stay although its plugin is on by now
  const [needed, setNeeded] = useState(false); // somebody wrote, and there is no AI that could answer
  const field = useRef<HTMLTextAreaElement>(null);
  const model = useRef<HTMLButtonElement>(null);
  const sent = useRef(0);
  const soon = useRef(false); // sent while a file was still being read: it goes as soon as that is done
  const ai = health?.ais.find((one) => one.chosen) ?? null;
  const hosted = health?.hosted === true;
  const ours = ai !== null && isIncluded(ai);

  const [before, setBefore] = useState(given);
  if (given !== before) {
    setBefore(given);
    setWords(given);
  }
  const [where, setWhere] = useState(of);
  if (of !== where) {
    setWhere(of);
    if (where !== "new") setAsked(""); // that was about another design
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
  const local = localEdit(words);
  const blocked = cannotVerify(health, saved, !!spot || brought.reading || !!brought.waiting.length);
  const empty = !words.trim() || (local && (working || !!blocked || /^\/verify(?:\s+preview)?$/.test(words.trim())));
  const switchRoute = () => {
    soon.current = false;
    setWords(local ? words.trimStart().replace(/^\/verify\s*/, "") : "/verify " + words);
    field.current?.focus();
  };
  const pickModel = () => (usable(ai) && model.current ? model.current.click() : onSettings());
  const slash = useSlash({ words, setWords, field, below: large, say: brought.say, commands: commands.map((one) => (one.name === "model" ? { ...one, run: pickModel } : one)) });
  const send = async () => {
    const message = words.trim();
    if (empty || slash.run(message) || (working && !onWait)) return;
    if (brought.reading) return void (soon.current = true);
    if (!local && !usable(ai)) { // the words stay, and can be sent once there is one
      setNeeded(true);
      if (ai?.included && !hosted) opensSignIn();
      return;
    }
    sent.current = Date.now();
    setWords("");
    setAsked(local ? "" : message);
    if (!local) isSent(message);
    gone();
    if (working) return onWait?.(message);
    if (await onSend(message)) return;
    if (field.current) setWords((now) => now || message);
    else giveBack(`box:${of}`, message); // the sheet of a phone went when it was sent
  };
  useEffect(() => {
    soon.current = false; // another design is open now, and it was not meant for that one
  }, [of]);
  const latest = useRef(send);
  useEffect(() => {
    latest.current = send;
  });
  const adds = working && !local && onWait !== undefined && words.trim() !== ""; // then there are two round buttons
  const wrong = brought.waiting.some((card) => card.trouble !== "");
  const about = words.trim() ? words : asked;
  const offer = !local && !slash.list && (held || isCalled(health?.plugins_when, about)) ? <Offer words={about} own={ai?.id !== "api-key"} onHeld={setHeld} /> : null;
  useEffect(() => {
    if (brought.reading || !soon.current) return;
    soon.current = false;
    if (!wrong) void latest.current();
  }, [brought.reading, wrong]);
  return (
    <div className="box" data-large={large || undefined}>
      {large ? null : offer}
      <UsedUp health={health} box />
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
          onChange={(event) => {
            soon.current = false;
            const value = event.target.value;
            // Replacing all text in a local draft must not silently send the new words to a model.
            setWords(local && !localEdit(value) ? "/verify " + value : value);
          }}
          {...slash.field}
          onKeyDown={(event) => { if (slash.press(event)) return; if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(); } }}
        />
        <div className="under">
          {local ? <button type="button" className="pick" aria-label="Return to regular chat" onClick={switchRoute}>Local edit <Icon name="close" size="small" /></button> : <PlusMenu below={large} backTo={field} onCommand={slash.choose} />}
          {children}
          <i className="space" />
          {local || hosted ? null : <PickAI ais={health?.ais ?? []} does={does} onSettings={onSettings} backTo={field} />}
          {!local && ours ? <PickIncluded label={hosted ? undefined : "The model"} ai={ai} left={health?.left} opener={model} backTo={field} onOpen={() => void does.look().catch(() => undefined)} onModel={(model) => void does.change({ id: ai.id, model }).catch(() => undefined)} /> : null}
          {!local && ai && usable(ai) ? <PickModel ai={ai} only={ours ? "thinking" : undefined} backTo={field} opener={ours ? undefined : model} onModel={(model) => void does.change({ id: ai.id, model }).catch(() => undefined)} onThinking={(thinking) => void does.change({ id: ai.id, thinking }).catch(() => undefined)} /> : null}
          {working ? (
            // A second tap of an impatient finger must not stop what it has just sent.
            <button type="button" className="go" data-beside={adds || undefined} aria-label="Stop" data-hint="Stop" onClick={() => Date.now() - sent.current > 350 && onStop()}><i className="square" /></button>
          ) : null}
          {!working || adds ? <button type="submit" className="go" aria-label={local ? "Send locally" : "Send"} data-hint={local ? "Send locally" : working ? "Goes as soon as your AI is done" : "Send"} data-hotkey="Enter" disabled={empty}><Icon name="send" /></button> : null}
        </div>
      </form>
      {slash.list}
      {large ? offer : null}
      {large ? <GoodFor health={health} /> : null}
      {local ? <p className="under-box" role="status">{blocked || "This turn stays on this computer. Use /verify preview to check without saving."}</p> : !blocked && !working ? <p className="under-box"><button type="button" className="link" onClick={switchRoute}>Edit locally</button> · Check the shape before saving</p> : null}
      {!local && <WhyNot box health={health} does={does} onSettings={onSettings} left={ours && words.trim() ? <LastOnes ai={ai} left={health?.left} /> : null} well={needed && !usable(ai) ? (
        hosted ? <p className="under-box" role="alert">{ai?.says}</p> : <p className="under-box" role="alert">For this it needs an AI of yours. <button type="button" className="link" onClick={onSettings}>See which ones it can use</button></p>
      ) : null} />}
    </div>
  );
}
