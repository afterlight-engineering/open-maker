import { useEffect, useRef, useState } from "react";
import { Icon, IconButton } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { useTyped } from "../lib/typed";
import { Lamp } from "../start/Lamp";
import { OnShow } from "../start/OnShow";
import { Title } from "../start/Title";
import type { Trial } from "./client";

const HOME = "/open-maker";
const needs = "Your own ideas need an AI. Open Maker, the free app, does it with yours today. In the browser it’s still coming.";

/**
 * What somebody's own idea needs. A press anywhere else closes it. What lies there isn't pressed then, or a tap that is only meant to
 * close it would open a design. The box is no such place: whoever goes back to it goes on writing.
 */
function OwnIdeas({ onClose }: { onClose: () => void }) {
  const card = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    card.current?.scrollIntoView?.({ block: "nearest" }); // the keyboard of a phone may leave little room
    const press = (event: MouseEvent) => {
      const it = event.target as HTMLElement;
      if (event.detail === 0 || card.current?.contains(it)) return; // 0: it was a key, and that means the button it is on
      close.current();
      if (it.closest(".box") || !it.closest(".window")) return;
      event.preventDefault();
      event.stopPropagation();
    };
    document.addEventListener("click", press, true);
    return () => document.removeEventListener("click", press, true);
  }, []);
  useEscape(onClose);
  return (
    <div className="card own-ideas" ref={card}>
      <p>{needs}</p>
      <IconButton icon="close" label="Close" onClick={onClose} />
      <a className="strong" href={HOME}>Get the free app</a>
      <a href={`${HOME}#web-version`}>Tell me when it’s in the browser</a>
    </div>
  );
}

/** The start page as in the app, with our designs on the shelf. What somebody types goes nowhere: it stays in the box, and a card says what it needs. */
export function Start({ trials, trouble, onOpen }: { trials: Trial[]; trouble: string; onOpen: (name: string) => void }) {
  const [words, setWords] = useState("");
  const [asked, setAsked] = useState(false);
  useTyped("box:start", words, setWords);
  const send = useRef<HTMLButtonElement>(null);
  const ask = () => setAsked(words.trim() !== "");
  const close = () => {
    if (document.activeElement?.closest(".own-ideas")) send.current?.focus(); // or whoever uses the keys begins at the top of the page again
    setAsked(false);
  };
  const write = (now: string) => {
    setWords(now);
    if (!now.trim()) setAsked(false);
  };
  return (
    <section className="start" aria-label="A new design">
      <Title>What should we make?</Title>
      <div className="lit">
        <div className="box" data-large>
          <form onSubmit={(event) => { event.preventDefault(); ask(); }}>
            <textarea
              rows={1}
              aria-label="Your message"
              placeholder="Say it in a sentence"
              value={words}
              onChange={(event) => write(event.target.value)}
              onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); ask(); } }}
            />
            <div className="under">
              <i className="space" />
              <button ref={send} type="submit" className="go" aria-label="Send" data-hint="Send" data-hotkey="Enter" disabled={!words.trim()}><Icon name="send" /></button>
            </div>
          </form>
        </div>
        <Lamp />
      </div>
      <div role="status" className="for-own-ideas">{asked ? <OwnIdeas onClose={close} /> : null}</div>
      {trouble ? <p className="quiet red" role="alert">{trouble}</p> : asked ? null : <p className="quiet">Try our designs here. Nothing to install.</p>}
      <div className="pieces" role="group" aria-label="Pieces to start from">
        {trials.map(({ name, title, pictures }) => (
          <button key={name} type="button" onClick={() => onOpen(name)}>
            <OnShow pictures={pictures} />
            <b>{title}</b>
          </button>
        ))}
      </div>
      <p className="of-this"><a href={import.meta.env.VITE_SOURCE}>Source code</a> <a href={`${import.meta.env.BASE_URL}licences.txt`}>Licences</a></p>
    </section>
  );
}
