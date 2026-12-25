import { useEffect, useState } from "react";
import type { Health } from "../api/types";
import { OnShow } from "../start/OnShow";
import type { Maker } from "../state";
import { Lamp } from "../start/Lamp";
import { LineTag } from "../start/Line";
import { Title } from "../start/Title";
import { Box } from "./Box";
import { IconButton } from "./Icon";

interface StartProps {
  health: Health | null;
  does: Maker["ai"];
  onExample: (name: string) => void;
  /** One of our product lines, which come with Open Maker. */
  onLine?: (name: string) => void;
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

/** One line, the box, and designs of ours that open at once. It fits into the window at every size: with less room there are fewer pieces. */
export function Start({ health, does, onExample, onLine, onMore, onSettings, onSend, into = null, onInto }: StartProps) {
  const ai = health?.ais.find((one) => one.chosen);
  const shelf = health?.examples ?? [];
  const lines = health?.lines ?? [];
  // our product lines come with Open Maker and stand among our other designs, first, as the first of ours do in our list
  const pieces = [...lines.map((one) => ({ ...one, open: () => onLine?.(one.name) })), ...shelf.map((one) => ({ ...one, open: () => onExample(one.name) }))].slice(0, PIECES);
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
      ) : health && !ai ? <p className="quiet">It draws with an AI of yours.{pieces.length ? " The designs below open without one." : ""}</p> : null}
      <div className="pieces" role="group" aria-label="Pieces to start from">
        {pieces.map(({ name, title, pictures, kind, open }) => (
          <button key={name} type="button" onClick={open}>
            <OnShow pictures={pictures} />
            <b>{title}</b>
            {kind ? " " : null}
            <LineTag kind={kind} />
          </button>
        ))}
      </div>
      {health && !shelf.length && !lines.length ? <p className="quiet" role="status">{health.examples_state === "coming" ? <OnTheirWay /> : "Our designs come from our website. They stand here as soon as you are online."}</p> : null}
      {shelf.length || lines.length ? <p className="under-shelf"><button type="button" className="more-there" onClick={onMore}>More in Community</button></p> : null}
    </section>
  );
}
