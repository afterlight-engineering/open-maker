import { useEffect, useState } from "react";
import type { Health } from "../api/types";
import { OnShow } from "../start/OnShow";
import type { Maker } from "../state";
import { Lamp } from "../start/Lamp";
import { Title } from "../start/Title";
import { Box } from "./Box";
import { IconButton } from "./Icon";
import { keep, kept } from "../lib/kept";
import { usePhone } from "../lib/small";

interface StartProps {
  health: Health | null;
  does: Maker["ai"];
  onExample: (name: string) => void;
  onMore: () => void;
  onSettings: () => void;
  onSend: (message: string) => Promise<boolean>;
  /** The folder that the design will lie in, when it isn't the first one, and how to take that away. */
  into?: string | null;
  onInto?: () => void;
}

/** As many stand on the shelf of a large screen; a narrow one shows the first of them (start.css). */
const PIECES = 8;

/** They take two seconds. When it takes long, Open Maker itself may be held up: a guard program stops it until somebody answers. */
function OnTheirWay() {
  const [long, setLong] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setLong(true), 8000);
    return () => window.clearTimeout(timer);
  }, []);
  return long ? "Our designs are still being downloaded. Is a security program asking about Open Maker? Then it’s waiting for your answer." : "Our designs are being downloaded.";
}

const PHONE_LINE = "open-maker.phone-line";

/** Quietly, for whoever comes with a phone. Its cross is for good in this browser. */
function OnAPhone() {
  const phone = usePhone();
  const [gone, setGone] = useState(() => kept(PHONE_LINE) === "gone");
  if (!phone || gone) return null;
  return (
    <p className="on-a-phone">
      <span>Open Maker works best on a computer. We’re still working on the phone version.</span>
      <IconButton icon="close" label="Close" onClick={() => { keep(PHONE_LINE, "gone"); setGone(true); }} />
    </p>
  );
}

/** One line, the box, and designs of ours that open at once. It fits into the window at every size: with less room there are fewer pieces. */
export function Start({ health, does, onExample, onMore, onSettings, onSend, into = null, onInto }: StartProps) {
  const ai = health?.ais.find((one) => one.chosen);
  const shelf = health?.examples ?? [];
  const pieces = shelf.slice(0, PIECES);
  const coming = health?.hosted === true && health.version === ""; // their place is kept, so that nothing moves when they come
  return (
    <section className="start" aria-label="A new design">
      <Title>What should we make?</Title>
      <div className="lit">
        <Box large of="start" health={health} does={does} working={false} placeholder="Say it in a sentence" spot={null} onSpot={() => undefined} onSettings={onSettings} onSend={onSend} onStop={() => undefined}>
          {into ? <span className="into"><span>in {into}</span> <IconButton icon="close" label={`Not in ${into}`} onClick={onInto} /></span> : null}
        </Box>
        <Lamp />
      </div>
      {health?.why_not ? (
        <p className="quiet red" role="alert">Open Maker can’t draw here: {health.why_not}</p>
      ) : health && !ai && !health.hosted ? <p className="quiet">It draws with an AI of yours.{shelf.length ? " The designs below open without one." : ""}</p> : null}
      <div className="pieces" role="group" aria-label="Pieces to start from" aria-busy={coming || undefined}>
        {coming ? Array.from({ length: PIECES }, (_, at) => <button key={at} type="button" disabled aria-hidden="true"><span className="stands" /><b>&nbsp;<br />&nbsp;</b></button>) : null}
        {pieces.map(({ name, title, pictures }) => (
          <button key={name} type="button" onClick={() => onExample(name)}>
            <OnShow pictures={pictures} />
            <b>{title}</b>
          </button>
        ))}
      </div>
      {health && !shelf.length && !health.hosted ? <p className="quiet" role="status">{health.examples_state === "coming" ? <OnTheirWay /> : "Our designs come from our website. They stand here as soon as you are online."}</p> : null}
      {coming ? <p className="under-shelf" aria-hidden="true"><span className="more-there coming">&nbsp;</span></p> : null}
      {shelf.length ? <p className="under-shelf"><button type="button" className="more-there" onClick={onMore}>More in Community</button></p> : null}
      {health?.hosted ? <OnAPhone /> : null}
    </section>
  );
}
