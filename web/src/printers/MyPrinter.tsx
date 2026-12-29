import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { FoundInSlicers, ListedPrinter, Printer, PrinterWanted } from "../api/types";
import { Icon } from "../components/Icon";
import { isHosted } from "../lib/hosted";
import { said } from "../state";
import "./printers.css";

const NONE = "none";
/** “Bambu Lab A1 mini, 180 × 180 × 180 mm” */
const inWords = ({ name, size, kind }: Printer) => `${name || "My own"}, ${size.join(" × ")} mm${kind === "resin" ? ", resin" : ""}`;

interface PickPrinterProps {
  /** The one for all designs. */
  printer: Printer | null;
  /** The one that is open. It can have a printer of its `own`. */
  design?: string;
  own?: Printer | undefined;
  /** Nothing can be chosen for a moment. */
  rests?: boolean;
  onChoose: (wanted: PrinterWanted, design?: string) => Promise<void>;
}

/** All printers in one list. The browser’s own one: whoever types “prusa” there is at the first Prusa. */
export function PickPrinter({ printer, design, own, rests = false, onChoose }: PickPrinterProps) {
  const [all, setAll] = useState<ListedPrinter[]>([]);
  const [trouble, setTrouble] = useState("");
  useEffect(() => {
    let here = true;
    void api.printers().then(({ printers }) => here && setAll(printers), (error: unknown) => here && setTrouble(said(error)));
    return () => void (here = false);
  }, []);
  const chosen = own ?? printer;
  const its = all.find((one) => chosen && inWords(one) === inWords(chosen)); // a slicer may say that it prints less high
  const choose = (wanted: PrinterWanted, alone = Boolean(own)) => {
    setTrouble("");
    onChoose(wanted, alone ? design : undefined).catch((error: unknown) => setTrouble(said(error)));
  };
  return (
    <div className="pick-printer">
      <span className="drop">
        <select aria-label="My printer" disabled={rests} value={its?.name ?? (chosen ? "" : NONE)} onChange={({ target: { value } }) => choose(value === NONE ? { none: true } : { name: value })}>
          <option value={NONE}>{own ? "The one for all designs" : "Choose my printer"}</option>
          {chosen && !its ? <option value="">{inWords(chosen)}</option> : null}
          {all.map((one) => <option key={one.name} value={one.name}>{inWords(one)}</option>)}
        </select>
        <Icon name="down" size="small" />
      </span>
      {design && chosen ? <label className="switch"><input type="checkbox" checked={Boolean(own)} disabled={rests} onChange={(event) => choose(event.target.checked ? chosen : { none: true }, true)} /><span>Only for this design</span></label> : null}
      {its && !design ? <a className="link" href={its.from} target="_blank" rel="noopener noreferrer">Its maker’s page</a> : null}
      {trouble ? <p className="red" role="alert">{trouble}</p> : null}
    </div>
  );
}

/** In the settings, with the two ways for a printer that somebody can’t or needn’t look for in the list. */
export function MyPrinter({ printer, onChoose }: Pick<PickPrinterProps, "printer" | "onChoose">) {
  const [way, setWay] = useState<"slicer" | "sizes" | null>(null);
  const [trouble, setTrouble] = useState("");
  const go = (to: typeof way) => {
    setTrouble("");
    setWay(way === to ? null : to);
  };
  const take = (wanted: PrinterWanted) => onChoose(wanted).then(() => go(null), (error: unknown) => setTrouble(said(error)));
  return (
    <section className="my-printer">
      <h3>My printer</h3>
      <PickPrinter printer={printer} onChoose={onChoose} />
      <p className="hint">{printer ? "“Will it print?” goes by it, and your AI hears which one it is and how large it prints." : "Until you choose one, “Will it print?” goes by 256 × 256 × 256 mm."}</p>
      <div className="ways">
        {isHosted() ? null : <button type="button" className="quiet-press" aria-expanded={way === "slicer"} onClick={() => go("slicer")}>From my slicer</button>}
        <button type="button" className="quiet-press" aria-expanded={way === "sizes"} onClick={() => go("sizes")}>By its size</button>
      </div>
      {way === "slicer" ? <InSlicers onTake={take} /> : way === "sizes" ? <OwnSizes onTake={take} /> : null}
      {trouble ? <p className="red" role="alert">{trouble}</p> : null}
    </section>
  );
}

/** It looks there because somebody pressed the button. */
function InSlicers({ onTake }: { onTake: (wanted: PrinterWanted) => void }) {
  const [there, setThere] = useState<FoundInSlicers | null>(null);
  const [trouble, setTrouble] = useState("");
  useEffect(() => {
    let here = true;
    void api.printersInSlicers().then((there) => here && setThere(there), (error: unknown) => here && setTrouble(said(error)));
    return () => void (here = false);
  }, []);
  if (trouble) return <p className="red" role="alert">{trouble}</p>;
  if (!there) return <p className="hint" role="status">Looking</p>;
  return (
    <div role="status">
      {there.found.map(({ slicer, ...printer }) => (
        <p key={slicer} className="found">
          <span>{slicer} is set to {inWords({ ...printer, name: printer.name || "your own printer" })}.</span>
          <button type="button" className="done" onClick={() => onTake(printer)}>Take it</button>
        </p>
      ))}
      <p className="hint">{there.found.length ? "Only its name and its size were read there. Your AI gets both when you take it." : `No printer was found in ${there.looked.join(" or ")} on this computer. Other slicers can’t be read yet.`}</p>
    </div>
  );
}

function OwnSizes({ onTake }: { onTake: (wanted: PrinterWanted) => void }) {
  const [typed, setTyped] = useState({ Wide: "", Deep: "", High: "" });
  const size = Object.values(typed).map((one) => Number(one.trim().replace(",", ".")));
  const use = (event: FormEvent) => {
    event.preventDefault();
    onTake({ size });
  };
  return (
    <form className="one-line" onSubmit={use}>
      {(Object.keys(typed) as (keyof typeof typed)[]).map((side, at) => (
        <label key={side}>{side}<input inputMode="decimal" autoComplete="off" autoFocus={at === 0} placeholder="mm" value={typed[side]} onChange={(event) => setTyped({ ...typed, [side]: event.target.value })} /></label>
      ))}
      <button type="submit" className="strong" disabled={!size.every((one) => one > 0)}>Use it</button>
    </form>
  );
}
