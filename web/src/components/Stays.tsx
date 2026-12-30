import { useEffect, useState, type ReactNode, type Ref } from "react";
import type { Health, Said } from "../api/types";
import type { State } from "../atwork/doing";
import { Slow } from "../atwork/Words";
import { inWords, useWaiting } from "../lib/awake";
import { useHosted } from "../lib/hosted";
import type { Maker } from "../state";
import { Elsewhere, type Waits } from "../waits";
import { LONG } from "./Chat";
import { Icon } from "./Icon";
import { plain } from "./RichText";
import { WhyNot } from "./WhyNot";

interface StaysProps {
  ref: Ref<HTMLDivElement>;
  health: Health | null;
  does: Maker["ai"];
  /** What the AI does right now. `null`: it rests. */
  doing: State | null;
  /** The last thing that was said. */
  last: Said | undefined;
  waits: Waits;
  /** What stands in the field. */
  field: string;
  onSettings: () => void;
  onChat: () => void;
  /** Opens the chat at the beginning of the last answer. */
  onRead: () => void;
  /** Opens the chat with the cursor in its box. */
  onWrite: () => void;
  print?: boolean;
  onAdjust: () => void;
  onStop: () => void;
  /** What one takes away: Download and the print. Nothing before something is drawn. */
  children: ReactNode;
}

/** What stays below the design on a phone while the sheet is away: what the AI does, and then its answer and everything one does with a design. */
export function Stays({ ref, health, does, doing, last, waits, field, onSettings, onChat, onRead, onWrite, print = false, onAdjust, onStop, children }: StaysProps) {
  const why = <WhyNot health={health} does={does} onSettings={onSettings} />;
  if (doing) return <div ref={ref} className="stays" data-works><AtWork doing={doing} last={last} onRead={onRead} />{why}<Stop onStop={onStop} /></div>;
  const answer = last?.who === "ai" ? last : undefined;
  const words = answer?.trouble ?? (plain(answer?.text ?? "") || answer?.questions?.[0]?.question);
  const more = answer?.after ?? answer?.note;
  const later = waits.going ? undefined : waits.ones[0]; // it doesn't go before somebody does something
  const none = health?.left?.full || health?.left?.share === 0;
  return (
    <div ref={ref} className="stays">
      <div aria-live="polite">
        {words ? <button type="button" className="says" data-trouble={answer?.trouble !== undefined || undefined} onClick={onRead}><span>{words}</span> {more ? <small>{more}</small> : null}</button> : null}
        {later ? <button type="button" className="says" onClick={onChat}><small>{waits.says}: “{later.text}”</small></button> : null}
      </div>
      {waits.elsewhere ? <Elsewhere {...waits.elsewhere} /> : null}
      {why}
      {children ? (
        <>
          {none ? null : <button type="button" className="field" onClick={onWrite}>{field}<i><Icon name="send" /></i></button>}
          <button type="button" className="done" onClick={onAdjust}>{print ? "Print" : "Sizes and colour"}</button>
          {children}
        </>
      ) : <button type="button" className="done" onClick={onChat}><Icon name="talk" /> Chat</button>}
    </div>
  );
}

function AtWork({ doing, last, onRead }: { doing: State; last: Said | undefined; onRead: () => void }) {
  const { waits } = useWaiting();
  const hosted = useHosted();
  const [long, setLong] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setLong(true), (LONG - doing.since) * 1000);
    return () => window.clearTimeout(timer);
  }, [doing.since]);
  const line = last?.lines?.at(-1);
  const others = line?.status === "now" && line.says.startsWith("Waiting ") ? line.says : null; // for the AI at another design
  return (
    <div aria-live="polite">
      <button type="button" className="says" onClick={onRead}>
        <b>{inWords(waits) ?? others ?? doing.says}</b>{" "}
        {waits ? null : ( // nothing goes on yet, and when that takes long it says below why
          <small>
            {long ? "This takes long. You can let it go on, or stop it and ask for a simpler shape." : "This usually takes a few minutes."}
            {hosted ? " You can put your phone away: it goes on, and your design is here when you come back." : null}
          </small>
        )}
        {doing.doing === "drawing" ? <Slow /> : null}
      </button>
    </div>
  );
}

/** It comes where Send was. A second tap of an impatient finger must not stop what it has just sent. */
function Stop({ onStop }: { onStop: () => void }) {
  const [came] = useState(() => Date.now());
  return <button type="button" className="done" onClick={() => Date.now() - came > 350 && onStop()}>Stop</button>;
}
