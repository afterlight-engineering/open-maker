import { useEffect, useRef, useState } from "react";
import { Panel } from "../../components/Panel";

/** Any address on GitHub. Here one is asked first, because nobody of us knows what comes. */
export function FromGitHub({ onAdd, onClose }: { onAdd: (repo: string) => Promise<string>; onClose: () => void }) {
  const [typed, setTyped] = useState("");
  const [asking, setAsking] = useState(false);
  const [wrong, setWrong] = useState("");
  const repo = typed.trim();
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => field.current?.focus(), []); // after the sheet, which takes the focus when it opens
  const yes = async () => {
    setAsking(false);
    const says = await onAdd(repo);
    if (says) setWrong(says);
    else onClose();
  };
  return (
    <Panel title="Add one from GitHub" onClose={onClose}>
      <div className="from-github">
        <p>Other people write plugins too. Nobody of us has looked at these.</p>
        <form className="one-line" onSubmit={(event) => { event.preventDefault(); if (repo) setAsking(true); }}>
          <input ref={field} value={typed} placeholder="owner/name" aria-label="Address on GitHub" spellCheck={false} autoCapitalize="off" onChange={(event) => { setTyped(event.target.value); setAsking(false); setWrong(""); }} />
          {asking ? null : <button type="submit" className="done" disabled={!repo}>Add</button>}
        </form>
        {wrong ? <p className="red" role="alert">{wrong}</p> : null}
        {asking ? (
          <div className="permission" role="alertdialog" aria-label="Add it?">
            <p><b>{repo}</b> comes from somebody else. Your AI will read its pages. Open Maker fetches it from GitHub now, and starts none of its programs unless you allow that later.</p>
            <div>
              <button type="button" className="strong" onClick={() => void yes()}>Add it</button>
              <button type="button" className="done" autoFocus onClick={() => setAsking(false)}>Don’t</button>
            </div>
          </div>
        ) : null}
      </div>
    </Panel>
  );
}
