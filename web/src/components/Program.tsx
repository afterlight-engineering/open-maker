import { useState } from "react";
import type { Version } from "../api/types";
import { useTyped } from "../lib/typed";
import { wholeUndo } from "../lib/wholeUndo";
import { Panel } from "./Panel";
import { below } from "../lib/below";

/** The code that draws the design, to read and to change. */
export function Program({ version: newest, busy, trouble, onDraw, onClose }: { version: Version; busy: boolean; trouble: string | null; onDraw: (code: string) => Promise<boolean>; onClose: () => void }) {
  const [version] = useState(newest); // the one whose code stands here, also when an AI goes on meanwhile
  const [code, setCode] = useState(version.code);
  const drawn = useTyped(`code:${version.design}/${version.number}`, code, setCode, version.code);
  return (
    <Panel title={`Code of version ${version.number}`} onClose={onClose} wide>
      <p>It’s written in Python with build123d. Change it and draw it: that makes a new version.</p>
      <textarea ref={wholeUndo} className="code" aria-label="Code" spellCheck={false} value={code} onChange={(event) => setCode(event.target.value)} />
      {trouble ? <p className="red" role="alert">{trouble}</p> : null}
      <p className="row">
        <button type="button" className="strong" disabled={busy || code === version.code} onClick={async () => { if (!(await onDraw(code))) return; drawn(); onClose(); }}>{busy ? "Drawing" : "Draw it"}</button>
        <a className="done" href={below(`/api/designs/${version.design}/${version.number}.py`)}>Download the file</a>
      </p>
    </Panel>
  );
}
