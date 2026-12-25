import { useEffect, useRef, useState } from "react";
import type { Lies } from "./Scene";
import { MENU, type Kind } from "./things";
import type { Help } from "./words";

interface CardProps {
  /** What a push does, in one sentence. */
  says: string;
  help: Help | null;
  /** "56 to 78 g in PLA" */
  weighs: string;
  /** What finds a place on it, and what of that is there. */
  offers: readonly Kind[];
  on: Kind | null;
  onThing: (kind: Kind | null) => void;
  /** Present when it can stand on another side, too. */
  onTurn?: (() => void) | undefined;
  lies: Lies;
  /** Nobody has pushed it yet. */
  fresh: boolean;
  onUp: () => void;
  onAsk?: ((wish: string) => void) | undefined;
  onDone: () => void;
}

const HEARD: Record<Lies, string> = { home: "", moved: "It has moved.", fallen: "It fell over." };

const byFinger = () => window.matchMedia?.("(pointer: coarse)").matches ?? false;

/** What came of a push, and what would help. */
export function Card({ says, help, weighs, offers, on, onThing, onTurn, lies, fresh, onUp, onAsk, onDone }: CardProps) {
  // The button that opened it is gone. Whoever is writing somewhere else goes on writing.
  const card = useRef<HTMLElement>(null);
  useEffect(() => {
    if (document.activeElement === document.body) card.current?.focus({ preventScroll: true });
  }, []);
  return (
    <section ref={card} className="card tryit" aria-label="Push it" tabIndex={-1}>
      <div>
        <p className="tryit-says">{says}</p>
        <button type="button" className="done" onClick={onDone}>Done</button>
      </div>
      {help ? (
        <div>
          <p>{help.says}</p>
          {onAsk ? <button type="button" className="done" data-hint="Your AI changes the foot, and nothing else" onClick={() => onAsk(help.wish)}>Ask for it</button> : null}
        </div>
      ) : null}
      <div>
        {lies !== "home" ? <button type="button" className="done" onClick={onUp}>{lies === "fallen" ? "Stand it up" : "Put it back"}</button> : <p>{fresh ? (byFinger() ? "See if it tips over: push it with your finger." : "See if it tips over: hold it with the mouse and push.") : ""}</p>}
        <span>
          {offers.map((kind) => <button key={kind} type="button" className="text-button" aria-pressed={kind === on} data-hint="Its weight counts, and it falls along" onClick={() => onThing(kind === on ? null : kind)}>{MENU[kind]}</button>)}
          {onTurn ? <button type="button" className="text-button" data-hint="Stand it on another side" onClick={onTurn}>Turn it over</button> : null}
        </span>
      </div>
      <p className="hint">It weighs about {weighs}. Our estimate, not a test.</p>
      <p className="unseen" aria-live="polite">{useQuiet(`${HEARD[lies]} ${says}`)}</p>
    </section>
  );
}

/** Whoever listens hears the answer once it rests. */
function useQuiet(says: string): string {
  const [heard, setHeard] = useState(says);
  useEffect(() => {
    const timer = window.setTimeout(() => setHeard(says), 700);
    return () => window.clearTimeout(timer);
  }, [says]);
  return heard;
}
