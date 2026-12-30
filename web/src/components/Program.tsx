import { useState } from "react";
import type { Version } from "../api/types";
import { useTyped } from "../lib/typed";
import { wholeUndo } from "../lib/wholeUndo";
import { Panel } from "./Panel";
import { below } from "../lib/below";

const rounded = "# Open Maker: rounded loft mesh\n";

/** The code that draws the design, to read and to change. */
export function Program({ version: newest, busy, trouble, onDraw, onClose }: { version: Version; busy: boolean; trouble: string | null; onDraw: (code: string) => Promise<boolean>; onClose: () => void }) {
  const [version] = useState(newest); // the one whose code stands here, also when an AI goes on meanwhile
  const [code, setCode] = useState(version.code);
  // Only suggest a trial. The locked drawing worker checks the actual operations and the sections.
  const fast = code.startsWith(rounded);
  const loft = code.includes("Edge.make_spline") && code.split("Solid.make_loft", 3).length === 3 && code.includes(".cut(") && code.includes(".fillet(");
  const drawn = useTyped(`code:${version.design}/${version.number}`, code, setCode, version.code);
  return (
    <Panel title={`Code of version ${version.number}`} onClose={onClose} wide>
      <p>It’s written in Python with build123d. Change it and draw it: that makes a new version.</p>
      {fast || loft ? <div>
        <label className="row">
          <input type="checkbox" checked={fast} disabled={busy} onChange={() => setCode(fast ? code.slice(rounded.length) : rounded + code)} />
          Try a faster mesh for rounded lofts
        </label>
        <p>The preview, STL and 3MF use an approximation. Check the rim and walls before printing. STEP uses the original curves.</p>
      </div> : null}
      <textarea ref={wholeUndo} className="code" aria-label="Code" spellCheck={false} value={code} onChange={(event) => setCode(event.target.value)} />
      {trouble ? <p className="red" role="alert">{trouble}</p> : null}
      <p className="row">
        <button type="button" className="strong" disabled={busy || code === version.code} onClick={async () => { if (!(await onDraw(code))) return; drawn(); onClose(); }}>{busy ? "Drawing" : "Draw it"}</button>
        <a className="done" href={below(`/api/designs/${version.design}/${version.number}.py`)}>Download the file</a>
      </p>
    </Panel>
  );
}
