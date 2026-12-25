import type { CSSProperties } from "react";
import type { Health, ProductLine } from "../api/types";
import { evenColumns, useRoom } from "../lib/rows";
import { LineTag } from "../start/Line";
import { OnShow } from "../start/OnShow";
import { Page } from "./Page";
import { ON_START, WALL } from "./places";
import { Soon } from "./signs";

/** What other people designed will hang here. Until then it is our own first designs, and each of them opens. */
export function CommunityPage({ examples, lines = [], onExample, onLine, onClose }: { examples: Health["examples"]; lines?: ProductLine[]; onExample: (name: string) => void; onLine?: (name: string) => void; onClose: () => void }) {
  // our product lines, which come with Open Maker, among the others and first, as on the start page. Those that don't stand there come first here
  const all = [...lines.map((one) => ({ ...one, open: () => onLine?.(one.name) })), ...examples.map((one) => ({ ...one, open: () => onExample(one.name) }))];
  const ours = [...all.slice(ON_START), ...all.slice(0, ON_START)];
  const [measure, room] = useRoom("--picture-least");
  return (
    <Page title="Community" name="community" mark={<Soon />} action={ours.length ? <p className="lead">Until then, start from one of ours.</p> : null} onClose={onClose}>
      <p className="lead">Designs by other people, free and paid. Change them, then print them.</p>
      <div className="wall" ref={measure} style={evenColumns(ours.length, room)}>
        {ours.map(({ name, title, pictures, kind, open }, at) => (
          <button key={name} type="button" style={{ "--day": WALL[at % WALL.length] } as CSSProperties} onClick={open}>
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
