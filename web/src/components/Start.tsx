import { useEffect, useState } from "react";
import type { Health } from "../api/types";
import { OnShow } from "../start/OnShow";
import type { Maker } from "../state";
import { Lamp } from "../start/Lamp";
import { Title } from "../start/Title";
import { Box } from "./Box";

interface StartProps {
  health: Health | null;
  does: Maker["ai"];
  onExample: (name: string) => void;
  onMore: () => void;
  onSettings: () => void;
  onSend: (message: string) => Promise<boolean>;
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
export function Start({ health, does, onExample, onMore, onSettings, onSend }: StartProps) {
  const ai = health?.ais.find((one) => one.chosen);
  const shelf = health?.examples ?? [];
  const pieces = shelf.slice(0, PIECES);
  return (
    <section className="start" aria-label="A new design">
      <Title>What should we make?</Title>
      <div className="lit">
        <Box large of="start" health={health} does={does} working={false} placeholder="Say it in a sentence" spot={null} onSpot={() => undefined} onSettings={onSettings} onSend={onSend} onStop={() => undefined} />
        <Lamp />
      </div>
      {health?.why_not ? (
        <p className="quiet red" role="alert">Open Maker can’t draw here: {health.why_not}</p>
      ) : health && !ai ? <p className="quiet">It draws with an AI of yours.{shelf.length ? " The designs below open without one." : ""}</p> : null}
      <div className="pieces" role="group" aria-label="Pieces to start from">
        {pieces.map(({ name, title, pictures }) => (
          <button key={name} type="button" onClick={() => onExample(name)}>
            <OnShow pictures={pictures} />
            <b>{title}</b>
          </button>
        ))}
      </div>
      {health && !shelf.length ? <p className="quiet" role="status">{health.examples_state === "coming" ? <OnTheirWay /> : "Our designs come from our website. They stand here as soon as you are online."}</p> : null}
      {shelf.length ? <p className="under-shelf"><button type="button" className="more-there" onClick={onMore}>More in Community</button></p> : null}
    </section>
  );
}
