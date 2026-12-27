import { useRef, useState } from "react";
import { Trouble } from "../api/client";
import type { Version } from "../api/types";
import { said } from "../state";
import { below } from "../lib/below";

/** It is made at the first press, and then the browser fetches it under its own name. */
export async function saveStep(design: string, number: number) {
  const address = below(`/api/designs/${design}/${number}.step`);
  const answer = await fetch(address);
  if (!answer.ok) throw new Trouble(((await answer.json()) as { error?: { message?: string } }).error?.message ?? "The STEP file could not be made.");
  await answer.arrayBuffer();
  saveFile(address);
}

export function saveFile(address: string) {
  const link = document.createElement("a");
  link.href = address;
  link.download = "";
  link.click();
}

/** The exact shape, for other CAD programs and for workshops. `onSave` gives the version that is on the screen. It is made at the first press, which takes as long as a drawing. */
export function SaveStep({ version, onSave, onTrouble, onDone }: { version: Version; onSave: () => Promise<Version | null>; onTrouble: (message: string) => void; onDone: () => void }) {
  const [making, setMaking] = useState(false);
  const row = useRef<HTMLButtonElement>(null);
  const save = async () => {
    if (making) return;
    setMaking(true);
    try {
      const made = await onSave();
      if (made) await saveStep(made.design, made.number);
    } catch (error) {
      onTrouble(said(error));
    }
    setMaking(false);
    if (row.current) onDone(); // the list may be shut already, and then nothing takes the focus from what one is doing
  };
  return (
    <button ref={row} type="button" disabled={!version.ours} aria-busy={making} onClick={() => void save()}>
      <b>STEP {making ? <i className="dots" aria-hidden="true"><i /><i /><i /></i> : null}</b>
      <span>{making ? "Making it, a few seconds" : version.ours ? "For CAD programs and workshops" : "Only for designs made in this Open Maker"}</span>
    </button>
  );
}
