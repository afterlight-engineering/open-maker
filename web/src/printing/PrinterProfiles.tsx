import { useEffect, useState } from "react";
import { api, ask } from "../api/client";
import type { ListedPrinter } from "../api/types";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { FilamentProfiles, profileFor, shortName, type FilamentProfile } from "../filaments/FilamentProfiles";
import { keep, kept } from "../lib/kept";
import { said } from "../state";
import { NATIVE_SLICERS } from "./devices";
import { Device } from "./PrintOptions";
import { PrinterPicture } from "./PrinterPicture";
import { catalogEntry } from "./usePrinterChoices";

const key = "open-maker.printer-profiles";
export type PrinterProfile = {
  name: string; slicer: string; printer: string; nozzle: number;
  material: string; filament: string; plate: string;
};

export function savedPrinters(): PrinterProfile[] {
  const rows = kept(key);
  if (!Array.isArray(rows)) return [];
  return rows.filter(row => row && NATIVE_SLICERS.includes(row.slicer) &&
    [row.name, row.printer, row.material, row.filament].every(v => typeof v === "string" && v.trim()) &&
    typeof row.plate === "string" && Number.isFinite(row.nozzle) && row.nozzle > 0);
}

export function describeProfile(row: PrinterProfile) {
  return [row.printer, row.nozzle + " mm", row.slicer, shortName(row.filament), row.plate].filter(Boolean).join(" · ");
}

function ProfileEditor({ original, names, initial, save, cancel, duplicate }: {
  original: PrinterProfile | undefined; names: string[]; initial: string;
  save: (profile?: PrinterProfile) => void; cancel: () => void; duplicate: (name: string) => boolean;
}) {
  const [name, setName] = useState(original?.name ?? "");
  const [slicer, setSlicer] = useState(original?.slicer ?? initial);
  const [printer, setPrinter] = useState(original?.printer ?? "");
  const [nozzle, setNozzle] = useState(original?.nozzle);
  const [filament, setFilament] = useState(original?.filament ?? "");
  const [plate, setPlate] = useState(original?.plate ?? "");
  const [removing, setRemoving] = useState(false);
  const [models, setModels] = useState<ListedPrinter[]>();
  const [list, setList] = useState<FilamentProfile[]>();
  const [problem, setProblem] = useState("");
  const installed = names.includes(slicer);
  useEffect(() => {
    if (!installed) return;
    let current = true;
    void api.printers(slicer).then(result => {
      if (current) setModels(result.printers.filter(one => one.kind === "filament" && one.nozzles?.length));
    }, error => { if (current) setProblem(said(error)); });
    return () => { current = false; };
  }, [slicer, installed]);
  const model = models?.find(one => one.name === printer && !one.unavailable);
  const sizes = model?.nozzles ?? [];
  const diameter = nozzle ?? sizes[0];
  const valid = diameter && sizes.includes(diameter);
  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    const { signal } = controller;
    void ask<{ filaments: FilamentProfile[] }>("/api/printing/filaments", { slicer, printer, nozzle: diameter }, signal)
      .then(data => { if (!signal.aborted) setList(data.filaments); })
      .catch(error => { if (!signal.aborted) setProblem(said(error)); });
    return () => controller.abort();
  }, [slicer, printer, diameter, valid]);
  const spool = filament ? list?.find(one => one.name === filament) : list && (profileFor(list, "PLA") ?? list[0]);
  const surface = plate || spool?.plates?.[0] || "";
  const unavailable = problem || (!installed ? `${slicer} isn’t available. Choose an installed slicer.`
    : printer && models && !model ? "This printer is unavailable. Choose another model."
    : model && !valid ? "Choose an available nozzle."
    : list && !spool ? "Choose an available filament profile."
    : spool?.plates && !spool.plates.includes(surface) ? "Choose a compatible build plate." : "");
  const taken = name.trim().toLowerCase() === "custom" || duplicate(name.trim());
  const chooseSpool = (value: string) => { setFilament(value); setPlate(""); };
  const clearFilament = () => { setList(undefined); setProblem(""); chooseSpool(""); };
  return <form className="profile-editor" onSubmit={event => {
    event.preventDefault();
    if (!name.trim() || !spool || !diameter || unavailable || taken || removing) return;
    save({ name: name.trim(), printer, slicer, nozzle: diameter, filament: spool.name, material: spool.material, plate: surface });
  }}>
    <label className="profile-name">Printer name
      <input required maxLength={60} placeholder="e.g. Maya" value={name} onChange={event => setName(event.target.value)} />
    </label>
    {taken && <p role="alert">That name is already in use.</p>}
    <Device name="Slicer" list={names.map(id => ({ id }))} value={slicer} choose={id => {
      setSlicer(id); setModels(undefined); setPrinter(""); setNozzle(undefined); clearFilament();
    }} />
    {installed && models && <div className="print-machine">
      <Device name="Printer" list={models.map(catalogEntry)} value={printer ? "model:" + printer : ""} choose={id => {
        setPrinter(id.slice("model:".length)); setNozzle(undefined); clearFilament();
      }} />
      {model && <Choice label="Nozzle" value={String(diameter)} disabled={sizes.length === 1 && !!valid}
        options={sizes.map(size => ({ name: size + " mm", value: String(size) }))}
        choose={value => { setNozzle(Number(value)); clearFilament(); }} />}
    </div>}
    {unavailable ? <p role="alert">{unavailable}</p>
      : !models || (valid && !list) ? <p role="status">Reading {slicer} profiles…</p> : null}
    {list && <FilamentProfiles list={list} selected={spool} plate={surface} choosePlate={setPlate}
      chooseMaterial={kind => chooseSpool(profileFor(list, kind)?.name ?? "")} chooseProfile={chooseSpool} />}
    {original && removing ? <div className="profile-actions">
      <button type="button" className="quiet-press" onClick={() => setRemoving(false)}>Cancel</button>
      <button type="button" className="strong" onClick={() => save()}>Delete {original.name}</button>
    </div> : <div className="profile-actions">
      {original && <button type="button" className="link" onClick={() => setRemoving(true)}>Delete profile</button>}
      <button type="button" className="quiet-press" onClick={cancel}>Cancel</button>
      <button type="submit" className="strong" disabled={!name.trim() || !spool || !valid || !!unavailable || taken}>Save profile</button>
    </div>}
  </form>;
}

export function PrinterProfiles({ names, initial }: { names: string[]; initial: string }) {
  const [rows, setRows] = useState(savedPrinters);
  const [editing, edit] = useState<PrinterProfile | "new">();
  const [failed, setFailed] = useState(false);
  const cancel = () => { edit(undefined); setFailed(false); };
  const save = (row?: PrinterProfile) => {
    const next = editing === "new" && row ? [...rows, row] : rows.flatMap(item => item !== editing ? [item] : row ? [row] : []);
    if (!keep(key, next)) return setFailed(true);
    setRows(next);
    cancel();
  };
  if (!names.length && !rows.length) return null;
  return <section className="printer-profiles">
    <div className="profile-heading"><h2>{editing ? editing === "new" ? "Add printer" : "Edit printer" : "My printers"}</h2>
      {!editing && names.length > 0 && <button type="button" className="quiet-press" onClick={() => edit("new")}><Icon name="plus" /> Add printer</button>}
    </div>
    {failed && <p role="alert">Couldn’t save the profiles on this device.</p>}
    {editing ? <ProfileEditor original={editing === "new" ? undefined : editing} initial={names.includes(initial) ? initial : names[0] ?? ""}
      names={names} save={save} cancel={cancel} duplicate={name => rows.some(row => row !== editing && row.name.toLowerCase() === name.toLowerCase())} />
    : <>
      <p className="hint">Save setups on this device and choose one in Prepare. No printer connection needed.</p>
      {rows.map(row => <button type="button" key={row.name} className="profile-row" aria-label={"Edit " + row.name} onClick={() => edit(row)}>
        <PrinterPicture device={{ id: row.printer, model: row.printer, slicer: row.slicer, cover: names.includes(row.slicer) }} />
        <span><b>{row.name}</b><small>{describeProfile(row)}</small>
          {!names.includes(row.slicer) && <small>{row.slicer} unavailable</small>}</span>
        <Icon name="fold" size="small" />
      </button>)}
    </>}
  </section>;
}
