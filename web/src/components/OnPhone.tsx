import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { OnPhone as Shown, Version } from "../api/types";
import { said } from "../state";
import { Icon, IconButton } from "./Icon";
import { Pop } from "./Pop";

/**
 * The design in the room, through the phone's own AR. Opening the card opens a door in the Wi-Fi and shows its code and link. It
 * stops with Stop, when another design is opened, and after half an hour. `onSave` gives the version that is on the screen.
 */
export function OnPhone({ version, onSave }: { version: Version; onSave: () => Promise<Version | null> }) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [trouble, setTrouble] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState("");
  const on = useRef(false);
  useEffect(() => () => {
    if (on.current) void api.phoneStop().catch(() => undefined);
  }, []);
  useEffect(() => {
    on.current = shown !== null;
    if (!shown) return;
    const over = window.setTimeout(() => setShown(null), shown.minutes * 60_000);
    return () => window.clearTimeout(over);
  }, [shown]);
  useEffect(() => {
    if (!copied) return;
    const back = window.setTimeout(() => setCopied(""), 2000);
    return () => window.clearTimeout(back);
  }, [copied]);
  const show = async () => {
    setBusy(true);
    setTrouble("");
    try {
      const made = await onSave();
      if (made) setShown(await api.phone(made.design, made.number));
    } catch (error) {
      setTrouble(said(error));
    }
    setBusy(false);
  };
  const stop = () => {
    setShown(null);
    void api.phoneStop().catch(() => undefined);
  };
  const copy = (address: string) => navigator.clipboard.writeText(address).then(() => setCopied("Copied"), () => setCopied("Couldn’t copy"));
  return (
    <Pop className="text-button" listClass="have phone" label="View in AR" hint="See it in your room at its real size, with your phone" onOpen={() => { if (!shown && !busy) void show(); }} button={<><Icon name="phone" /> View in AR</>}>
      {(close) => (
        <>
          <h3>Scan with your iPhone or iPad</h3>
          {shown ? (
            <>
              <img className="phone-qr" src={shown.code} alt={`A code for ${shown.address}`} />
              {shown.number !== version.number ? <button type="button" className="link" disabled={busy} onClick={() => void show()}>Show version {version.number} instead</button> : null}
              <div className="phone-link">
                <span data-hint={shown.address}>{shown.address.replace("http://", "")}</span>
                <button type="button" className="text-button" onClick={() => void copy(shown.address)}>{copied || "Copy link"}</button>
              </div>
            </>
          ) : busy ? (
            <p className="phone-qr phone-waiting" aria-busy="true">Getting the code ready <i className="dots" aria-hidden="true"><i /><i /><i /></i></p>
          ) : (
            <p role="alert">{trouble || "It stopped after 30 minutes."}</p>
          )}
          <div className="phone-end">
            <p>Same Wi-Fi as this computer. Stops in 30 min.</p>
            {shown ? <button type="button" className="strong" onClick={() => { stop(); close(); }}>Stop</button> : busy ? null : <button type="button" className="strong" onClick={() => void show()}>Show the code again</button>}
          </div>
          <details>
            <summary>Not working?</summary>
            <p>If your computer asks whether Open Maker may accept incoming connections, allow it. Guest and office Wi-Fi often keep devices apart.</p>
            <p>Anyone on this Wi-Fi with the link can see this version of the design, and nothing else on your computer.</p>
          </details>
          <IconButton icon="close" label="Close" onClick={close} />
        </>
      )}
    </Pop>
  );
}
