import { useState } from "react";
import { Icon } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { useTyped } from "../lib/typed";
import { Lamp } from "../start/Lamp";
import { OnShow } from "../start/OnShow";
import { Title } from "../start/Title";
import type { Trial } from "./client";

const HOME = "/open-maker";
/** The keyboard of a phone may leave little room. */
const inView = (card: HTMLElement | null) => card?.scrollIntoView?.({ block: "nearest" });

/** The start page as in the app, with our designs on the shelf. What somebody types goes nowhere: it stays in the box, and a card says what it needs. */
export function Start({ trials, trouble, onOpen }: { trials: Trial[]; trouble: string; onOpen: (name: string) => void }) {
  const [words, setWords] = useState("");
  const [asked, setAsked] = useState(false);
  useTyped("box:start", words, setWords);
  useEscape(() => setAsked(false), asked);
  const send = () => setAsked(words.trim() !== "");
  return (
    <section className="start" aria-label="A new design">
      <Title>What should we make?</Title>
      <div className="lit">
        <div className="box" data-large>
          <form onSubmit={(event) => { event.preventDefault(); send(); }}>
            <textarea
              rows={1}
              aria-label="Your message"
              placeholder="Say it in a sentence"
              value={words}
              onChange={(event) => setWords(event.target.value)}
              onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }}
            />
            <div className="under">
              <i className="space" />
              <button type="submit" className="go" aria-label="Send" data-hint="Send" data-hotkey="Enter" disabled={!words.trim()}><Icon name="send" /></button>
            </div>
          </form>
          <div role="status">
            {asked ? (
              <div className="card own-ideas" ref={inView}>
                <p>Your own ideas need an AI. Open Maker, the free app, does it with yours today. In the browser it’s still coming.</p>
                <a className="strong" href={HOME}>Get the free app</a>
                <a href={`${HOME}#web-version`}>Tell me when it’s in the browser</a>
              </div>
            ) : null}
          </div>
        </div>
        <Lamp />
      </div>
      {trouble ? <p className="quiet red" role="alert">{trouble}</p> : <p className="quiet">Try our designs here. Nothing to install.</p>}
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
