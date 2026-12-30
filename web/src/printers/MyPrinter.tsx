import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { FoundInSlicers, ListedPrinter, Printer, PrinterWanted } from "../api/types";
import { Choice } from "../components/Choice";
import { DEFAULT_SLICER, NATIVE_SLICERS } from "../printing/devices";
import { kept } from "../lib/kept";
import { isHosted } from "../lib/hosted";
import { said } from "../state";
import "./printers.css";

const NONE = "none";
/** “Bambu Lab A1 mini, 180 × 180 × 180 mm” */
const inWords = ({ name, size, kind }: Printer) => `${name || "My own"}, ${size.join(" × ")} mm${kind === "resin" ? ", resin" : ""}`;

const WORKSHOP = "workshop";
const DEFAULT_VOLUME = "256 × 256 × 256 mm";

export function EstimatedFit() {
  return <p className="hint">No printer selected. Fit is estimated using a {DEFAULT_VOLUME} build volume.</p>;
}

interface PickPrinterProps {
  printer: Printer | null;
  forDesign?: boolean;
  workshop?: Printer | null;
  rests?: boolean;
  onChoose: (wanted: PrinterWanted) => Promise<void>;
}

async function workshopModels() {
  const saved = kept(DEFAULT_SLICER);
  if (!isHosted()) {
    const names = new Set([saved, ...NATIVE_SLICERS]);
    for (const name of names) {
      if (typeof name !== "string" || !NATIVE_SLICERS.includes(name)) continue;
      const { printers } = await api.printers(name);
      if (printers.length) return printers.filter((one) => !one.unavailable);
    }
  }
  return (await api.printers()).printers;
}

/** The same catalogue serves the workshop and each design. */
function PickPrinter({ printer, forDesign = false, workshop, rests = false, onChoose }: PickPrinterProps) {
  const [all, setAll] = useState<ListedPrinter[]>([]);
  const [trouble, setTrouble] = useState("");
  useEffect(() => {
    let here = true;
    void workshopModels().then((printers) => here && setAll(printers), (error: unknown) => here && setTrouble(said(error)));
    return () => void (here = false);
  }, []);
  const inList = (one: Printer) => all.find((entry) => inWords(entry) === inWords(one));
  const its = printer && inList(printer);
  // The workshop printer may have custom dimensions or a smaller size from a slicer.
  const extra = workshop && !inList(workshop) ? workshop : null;
  const extraChosen = extra && printer && inWords(extra) === inWords(printer);
  const options = [
    { value: NONE, name: forDesign ? "Use workshop default" : "Choose my printer" },
    ...(printer && !its && !extraChosen ? [{ value: "", name: inWords(printer) }] : []),
    ...(extra ? [{ value: WORKSHOP, name: inWords(extra) }] : []),
    ...all.map((one) => ({ value: one.name, name: inWords(one) })),
  ];
  const choose = (value: string) => {
    setTrouble("");
    const entry = all.find((one) => one.name === value);
    const wanted: PrinterWanted = value === NONE ? { none: true } : value === WORKSHOP && extra ? extra
      : entry?.slicer ? { name: entry.name, size: entry.size, kind: entry.kind, slicer: entry.slicer } : { name: value };
    onChoose(wanted).catch((error: unknown) => setTrouble(said(error)));
  };
  return (
    <div className="pick-printer">
      <Choice compact label={forDesign ? "Printer for this design" : "My printer"} disabled={rests}
        value={its ? its.name : extraChosen ? WORKSHOP : printer ? "" : NONE}
        options={options} search={options.length > 8 ? "Search printers" : undefined} choose={choose} />
      {its?.from && !forDesign ? <a className="link" href={its.from} target="_blank" rel="noopener noreferrer">Its maker’s page</a> : null}
      {trouble ? <p className="red" role="alert">{trouble}</p> : null}
    </div>
  );
}

interface DesignPrinterProps {
  printer: Printer | null;
  design: string;
  own?: Printer | undefined;
  rests?: boolean;
  onChoose: (wanted: PrinterWanted, design: string) => Promise<void>;
}

/** The fit check shows the active printer. The picker changes only the open design. */
export function DesignPrinter({ printer, design, own, rests = false, onChoose }: DesignPrinterProps) {
  const [changing, setChanging] = useState(false);
  const active = own ?? printer;
  return (
    <div className="design-printer">
      {active ? <p className="hint">{own ? "Printer for this design: " : "Workshop printer: "}{inWords(active)}</p> : <EstimatedFit />}
      <button type="button" className="quiet-press" disabled={rests} aria-expanded={changing} onClick={() => setChanging(!changing)}>Change printer for this design</button>
      {changing ? <PickPrinter printer={own ?? null} forDesign workshop={printer} rests={rests} onChoose={(wanted) => onChoose(wanted, design)} /> : null}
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
      <p className="hint">{printer ? "“Will it print?” goes by it, and your AI hears which one it is and how large it prints." : "Until you choose one, “Will it print?” goes by " + DEFAULT_VOLUME + "."}</p>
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
  const [enclosed, setEnclosed] = useState(false);
  const size = Object.values(typed).map((one) => Number(one.trim().replace(",", ".")));
  const use = (event: FormEvent) => {
    event.preventDefault();
    onTake(enclosed ? { size, enclosed } : { size });
  };
  return (
    <form className="own-printer-sizes" onSubmit={use}>
      <div className="one-line">
        {(Object.keys(typed) as (keyof typeof typed)[]).map((side, at) => (
          <label key={side}>{side}<input inputMode="decimal" autoComplete="off" autoFocus={at === 0} placeholder="mm" value={typed[side]} onChange={(event) => setTyped({ ...typed, [side]: event.target.value })} /></label>
        ))}
        <button type="submit" className="strong" disabled={!size.every((one) => one > 0)}>Use it</button>
      </div>
      <label className="printer-enclosure"><input type="checkbox" checked={enclosed} onChange={(event) => setEnclosed(event.target.checked)} /> Enclosed printer</label>
    </form>
  );
}
