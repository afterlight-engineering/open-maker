import type { CSSProperties } from "react";
import type { Health } from "../api/types";
import { fullRows, useRoom } from "../lib/rows";
import { OnShow } from "../start/OnShow";
import { Page } from "./Page";
import { ON_START, WALL } from "./places";
import { Soon } from "./signs";

/** What other people designed will hang here. Until then it is our own first designs, and each of them opens. */
export function CommunityPage({ examples, onExample, onClose }: { examples: Health["examples"]; onExample: (name: string) => void; onClose: () => void }) {
  // those that don't stand on the start page come first
  const ours = [...examples.slice(ON_START), ...examples.slice(0, ON_START)];
  const [measure, room] = useRoom("--picture-least");
  const { grid, one } = fullRows(ours.length, room);
  return (
    <Page title="Community" name="community" mark={<Soon />} action={ours.length ? <p className="lead">Until then, start from one of ours.</p> : null} onClose={onClose}>
      <p className="lead">Designs by other people, free and paid. Change them, then print them.</p>
      <div className="wall" ref={measure} style={grid}>
        {ours.map(({ name, title, pictures }, at) => (
          <button key={name} type="button" style={{ ...one(at), "--day": WALL[at % WALL.length] } as CSSProperties} onClick={() => onExample(name)}>
            <OnShow pictures={pictures} />
            <b>{title}</b>
          </button>
        ))}
      </div>
    </Page>
  );
}
