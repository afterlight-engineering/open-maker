import type { CSSProperties } from "react";
import type { Health } from "../api/types";
import { evenColumns, useRoom } from "../lib/rows";
import { LineTag } from "../start/Line";
import { OnShow } from "../start/OnShow";
import { Page } from "./Page";
import { ON_START, WALL } from "./places";
import { Soon } from "./signs";

/** What other people designed will hang here. Until then it is our own first designs, and each of them opens. */
export function CommunityPage({ examples, onExample, onClose }: { examples: Health["examples"]; onExample: (name: string) => void; onClose: () => void }) {
  // those that don't stand on the start page come first
  const ours = [...examples.slice(ON_START), ...examples.slice(0, ON_START)];
  const [measure, room] = useRoom("--picture-least");
  return (
    <Page title="Community" name="community" mark={<Soon />} action={ours.length ? <p className="lead">Until then, start from one of ours.</p> : null} onClose={onClose}>
      <p className="lead">Designs by other people, free and paid. Change them, then print them.</p>
      <div className="wall" ref={measure} style={evenColumns(ours.length, room)}>
        {ours.map(({ name, title, pictures, kind }, at) => (
          <button key={name} type="button" style={{ "--day": WALL[at % WALL.length] } as CSSProperties} onClick={() => onExample(name)}>
            <OnShow pictures={pictures} />
            <b>{title}</b>
            {kind ? " " : null}
            <LineTag kind={kind} />
          </button>
        ))}
      </div>
    </Page>
  );
}
