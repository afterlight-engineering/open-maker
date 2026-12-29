import { useEffect, useLayoutEffect, useState, type ReactNode } from "react";
import { Choice } from "../components/Choice";
import type { Filament } from "../api/types";
import { profileFor, type FilamentProfile } from "../filaments/FilamentProfiles";
import { plain } from "../filaments/Swatches";
import { MaterialPicker } from "../filaments/MaterialPicker";
import { useSlicePlan } from "./useSlicePlan";
import { said } from "../state";
import { SliceSettings, type ProcessOption } from "./SliceSettings";
import { usePrinterChoices, type PrinterSetup } from "./usePrinterChoices";
import { mainOf, useColour } from "../lib/colours";
import { Device, Swatch, colourName } from "./PrintOptions";
import { NATIVE_SLICERS, deviceTitle } from "./devices";
import { below } from "../lib/below";
import { SliceDownload, type SliceFile } from "./SliceDownload";
import { usePlates, type PlateOverview } from "./usePlates";
import { usePrinting } from "./usePrinting";
import "./printing.css";

import type { PrintPathProps } from "./PrintPath";
import type { SliceSource } from "./SlicePreview";

interface Props {
  layout?: (panel: ReactNode, path: PrintPathProps) => ReactNode;
  onAdjust?: (slicer: string) => void;
  previewing?: string;
  active?: boolean;
  initialPrinter?: string | undefined;
  initialSlicer?: string | undefined;
  onChooseDevice?: (kind: "printer" | "slicer", id: string) => void;
  onColour?: (one: Filament) => void;
  onArrangement?: ((overview: PlateOverview | null) => void) | undefined;
  onDownload?: (file: SliceFile | null) => void;
  onPreview?: ((source: SliceSource | null) => void) | undefined;
  design: string;
  version: number;
  reviewKey?: string | undefined;
  colour: string | undefined;
  material: string;
  supports: boolean;
  multipart?: boolean;
  sliceBlocked?: boolean;
  filaments?: boolean | undefined;
  filament?: Filament | undefined;
  printerSetup: PrinterSetup;
  checks?: ReactNode;
}

export function PrintPanel({ layout, onAdjust, previewing, active = true, design, version, reviewKey, material: originalMaterial, colour: initialColour, supports, multipart, filaments, filament, printerSetup, checks, onArrangement, onDownload, onPreview, onColour, initialPrinter, initialSlicer, onChooseDevice, sliceBlocked = false }: Props) {
  const [printer, setPrinter] = useState(initialPrinter || "");
  const { slicers, slicer, setSlicer, step, setStep, measure, native, inspectSlicer, progress, edit, problem } = usePrinting(design, version, initialSlicer || printerSetup.model?.slicer);
  const catalogues = NATIVE_SLICERS.filter((name) => slicers?.some((one) => one.native && one.id === name));
  const choices = usePrinterChoices(!!slicers, printerSetup, slicer, catalogues);
  const selected = choices.rows.find((one) => one.id === printer);
  const [choosing, setChoosing] = useState(false);
  const [setupError, setSetupError] = useState("");
  // A workshop change can replace the design’s printer without a new revision.
  const bed = JSON.stringify(printerSetup.model ?? printerSetup.workshop);
  const [previousBed, setPreviousBed] = useState(bed);
  if (previousBed !== bed) {
    setPreviousBed(bed);
    if (!choosing) setPrinter("");
  }
  const designColour = mainOf(useColour(design));
  const originalColour = (initialColour || designColour).toLowerCase();
  const [material, setMaterial] = useState(originalMaterial);
  const [catalogue, chooseFilament] = useState<Filament | null>(filament ?? null);
  const colour = catalogue?.hexes[0] ?? originalColour;
  const [brand, setBrand] = useState(filament?.maker ?? "");
  // Painting is optimistic. A failed save or a new colour from chat can replace it.
  const [saved, setSaved] = useState(filament);
  if (saved !== filament) {
    setSaved(filament);
    chooseFilament(filament ?? null);
    setMaterial(originalMaterial);
    setBrand(filament?.maker ?? "");
  }
  const target = selected?.model ?? "";
  const machine = native ? JSON.stringify([slicer, target]) : slicer;
  const profile = native ? JSON.stringify([slicer, target, material]) : slicer;
  const [capabilities, setCapabilities] = useState<{ id: string; options: ProcessOption[]; editable: boolean; input?: string; filaments?: FilamentProfile[]; error?: string }>();
  const currentCapabilities = capabilities?.id === (capabilities?.filaments ? machine : profile) ? capabilities : undefined;
  if (capabilities && !currentCapabilities) setCapabilities(undefined);
  const profiles = currentCapabilities?.filaments;
  const spool = profiles && profileFor(profiles, material, catalogue);
  const paint = (one: Filament) => {
    chooseFilament(one);
    onColour?.(one);
  };
  const changeProfile = (next: FilamentProfile | undefined) => {
    if (!next || next === spool) return;
    setMaterial(next.material);
    const shade = next.colours?.find((one) => one.hexes.join() === (catalogue?.hexes.join() ?? colour));
    paint({ ...(shade ?? plain(colour, colourName(colour), next.material)), profile: next.name });
    resetPlan();
  };
  const [plates, setPlates] = useState(new Map<string, string>());
  const manualPlate = plates.get(target);
  const plateType = manualPlate ? spool?.plates?.find((name) => name === manualPlate) : spool?.plates?.[0];
  const plateError = spool?.plates && !plateType
    ? spool.plates.length ? `${manualPlate} doesn’t match this filament. Choose a compatible build plate.` : "No compatible build plates. Choose another filament profile."
    : "";
  const checkingProfile = native && !!target && !!selected && !selected.unavailable && selected.kind !== "resin";
  const profileError = currentCapabilities?.error || plateError || (profiles && !spool
    ? profiles.length ? `No profile for ${material} on this printer. Choose a supported material.` : "No compatible filament profiles. Choose another printer or slicer."
    : "");
  const profileBlocked = selected?.unavailable || (native && (!selected || !currentCapabilities || !!profileError)) || (!native && step === "settings" && (!currentCapabilities || !!currentCapabilities.error));
  const editable = currentCapabilities?.editable === true;
  const setup = checkingProfile && spool && !plateError && !choosing && !choices.loading
    ? { design, number: version, printer: target, slicer, material, filament_profile: spool.name, plate_type: plateType } : null;
  const initial = usePlates(setup, sliceBlocked);
  const base = initial.selected;
  const visual = selected?.preview;
  const materialBrand = profiles ? spool?.vendor ?? "" : catalogue?.maker || brand;
  const plan = useSlicePlan(active && step === "settings" && editable && !!target, {
    design, number: version, printer: target, material,
    supports: initial.plates?.some((one) => one.supports) ?? supports, brim: initial.plates?.some((one) => one.brim) ?? false,
    slicer, filament_profile: spool?.name, plate_type: plateType,
  });
  const { preset, process, supports: support, brim, reset: resetPlan } = plan;
  // A brim changes how many parts fit. Keep the settings while the server packs them again.
  const width = brim ? process.overrides?.brim_width : undefined;
  const repack = multipart && base && (brim !== initial.plates?.some((one) => one.brim) || width !== undefined);
  const revised = usePlates(repack && setup ? { ...setup, brim, process: { brim_width: width } } : null, sliceBlocked);
  const layoutPlates = repack ? revised : initial;
  const plate = layoutPlates.selected;
  const { arrangement, choose: choosePlate } = layoutPlates;
  const count = layoutPlates.plates?.length ?? 0;
  const arranging = !sliceBlocked && step !== "review";
  const locked = plan.pending || step === "slicing";
  useLayoutEffect(() => {
    if (!arranging || !arrangement || !plate || !onArrangement) return;
    onArrangement({ ...arrangement, selected: plate.plate, count, locked, choose: choosePlate });
    return () => onArrangement(null);
  }, [arranging, arrangement, plate, count, locked, choosePlate, onArrangement]);
  const plateSummary = plate && plate.parts.length > 0 && <p className="hint">Plate {plate.plate} · {plate.parts.join(", ")}</p>;
  const plateChoice = layoutPlates.loading ? <p role="status">Arranging parts on plates…</p>
    : plate && layoutPlates.plates && layoutPlates.plates.length > 1 ? <Choice label="Plate to slice" value={String(plate.plate)}
      options={layoutPlates.plates.map(({ plate, parts }) => ({ value: String(plate), name: `Plate ${plate}`, note: parts.join(", "), summary: parts.join(", ") }))}
      choose={(value) => { plan.change({}); layoutPlates.choose(Number(value)); }} /> : plateSummary;
  async function choosePrinter(id: string, automatic = false) {
    const one = (!automatic && choices.catalog?.rows.find((row) => row.id === id)) || choices.rows.find((row) => row.id === id);
    if (!one || one.unavailable || choosing) return;
    setChoosing(true);
    setSetupError("");
    try {
      const model = choices.offered(one, automatic);
      const before = printerSetup.model ?? printerSetup.workshop;
      const source = automatic ? (before?.slicer ? choices.catalog?.active : undefined) : choices.catalog?.viewed;
      if (model && (before?.name !== model.name || before?.size.join() !== model.size.join() || (source && before?.slicer !== source))) {
        const { name, size, kind } = model;
        const nativeModel = source || model.slicer;
        await printerSetup.onChoose(nativeModel ? { name, size, kind, slicer: nativeModel } : model);
      }
      choices.browse("");
      if (source && source !== slicer) {
        setSlicer(source);
        onChooseDevice?.("slicer", source);
      }
      setPrinter(id);
      resetPlan();
      onChooseDevice?.("printer", id);
      onPreview?.(null);
    } catch (error) {
      setSetupError(said(error));
    } finally {
      setChoosing(false);
    }
  }
  useEffect(() => {
    const first = choices.first;
    if (!slicer || printer || !first || choices.loading || setupError) return;
    const pending = window.setTimeout(() => void choosePrinter(first.id, true), 0);
    return () => window.clearTimeout(pending);
    // The initial selection should apply once. Explicit choices use the same path.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [printerSetup, printer, choices.first?.id, choices.loading, setupError, slicer]);
  const inspectProfile = !currentCapabilities && !!target && active && !choosing && (checkingProfile || step === "settings");
  useEffect(() => {
    if (!inspectProfile || !slicer) return;
    let current = true;
    void inspectSlicer(target).then((here) => {
      const list = native ? here.filaments : undefined;
      if (current) setCapabilities({ id: list ? machine : profile, filaments: list, input: here.input, options: here.options, editable: here.options.length > 0 });
    }).catch((error: unknown) => {
      if (current) setCapabilities({ id: profile, options: [], editable: false, error: said(error) });
    });
    return () => { current = false; };
  }, [inspectProfile, inspectSlicer, slicer, profile, target, material, machine, native]);
  const settings = {
    design, number: version, material, use: preset.use, supports: support, brim, plate: plate?.plate,
    filament_profile: spool?.name, plate_type: plateType, colour: native ? colour : undefined,
    process: editable ? Object.fromEntries((currentCapabilities?.options ?? []).flatMap(({ key }) => {
      const value = process.overrides?.[key] ?? process[key as keyof Omit<typeof process, "overrides">];
      return value === undefined ? [] : [[key, value]];
    })) : undefined,
  };
  // Selecting another member of a batch changes the view, not the slice inputs.
  type Files = NonNullable<Awaited<ReturnType<typeof measure>>>;
  const [result, setResult] = useState<{ inputs: string; all: boolean; files?: Files }>();
  const keyFor = (all: boolean) => JSON.stringify([reviewKey, all ? { ...settings, plate: undefined } : settings,
    target, bed, slicer, materialBrand, colour, catalogue?.id, layoutPlates.plates]);
  const inputs = keyFor(result?.all ?? false);
  const files = result?.inputs === inputs ? result.files : undefined;
  const slice = files?.length === 1 ? files[0] : files?.find((one) => one.plate === plate?.plate);
  const preview = (review: Files, number = plate?.plate ?? 1) => {
    const file = review.length === 1 ? review[0] : review.find((one) => one.plate === number);
    if (!visual || !file) return;
    const batch = file.bundle && {
      id: file.bundle.id, selected: number,
      plates: review.map((one) => ({ name: one.parts?.join(", ") ?? "", warning: !!one.warnings.length })),
      choose: (next: number) => { choosePlate(next); preview(review, next); },
    };
    onPreview?.({ job: file.job, plate: visual.size, colour, batch });
  };
  const needsLayout = multipart && currentCapabilities?.input === "stl";
  const canConfigure = !needsLayout && !!target && !!slicer && !choosing && !sliceBlocked && !profileBlocked
    && !layoutPlates.loading && !layoutPlates.problem && !(native && !plate) && selected?.kind !== "resin";
  const download = step === "review" && canConfigure && slice ? slice : null;
  // The menu stays accessible while the phone sheet is folded away.
  useLayoutEffect(() => {
    onDownload?.(download);
    return () => onDownload?.(null);
  }, [download, onDownload]);
  const returnToLayers = files && slice && canConfigure && !plan.pending
    ? () => { setStep("review"); preview(files); } : undefined;
  const changeSetup = () => { onPreview?.(null); setStep("choose"); };
  const changeSettings = () => { onPreview?.(null); edit(); };
  // A saved colour can change while the local slicer is still working.
  useEffect(() => {
    if (step === "settings" && !target) changeSetup();
    if ((step === "slicing" || step === "review") && inputs !== result?.inputs) {
      changeSettings();
      if (!target) setStep("choose");
    }
  });
  const multiple = native && count > 1;
  const inspect = async (all: boolean) => {
    if (!canConfigure || (all && !multiple)) return;
    onPreview?.(null);
    const request = { inputs: keyFor(all), all };
    setResult(request);
    const expected = all ? layoutPlates.plates : multipart && plate ? [plate] : undefined;
    const reviewed = await measure(settings, target, expected);
    if (reviewed) {
      setResult({ ...request, files: reviewed });
      preview(reviewed);
    }
  };
  const missingSlicer = slicers && !slicers.length;
  const modelFile = <a className="quiet-press" href={below(`/api/designs/${design}/${version}.3mf`)} download>Download 3MF</a>;
  const printerName = deviceTitle(printer, choices.rows);
  const issue = problem || setupError || (!native && currentCapabilities?.error) || choices.problem || layoutPlates.problem ||
    (needsLayout && "This plugin takes one STL. Choose OrcaSlicer or Bambu Studio for separate parts, or download the 3MF.");
  const panel = (
    <section className="print-panel" aria-label="Prepare a print">
      {issue ? <p role="alert">{issue}</p> : null}
      {!slicers && !problem ? <p role="status">Looking for slicers…</p> : null}
      {step === "choose" && !!slicer && (choices.rows.length || choices.catalog) ? (
        <Device name="Printer" catalog={choices.catalog} list={choices.rows} value={printer} choose={(id) => void choosePrinter(id)} disabled={choosing} />
      ) : null}
      {step === "choose" && checks}
      {missingSlicer ? <p>Install OrcaSlicer or Bambu Studio, choose a slicer in Plugins, or download the 3MF to slice it elsewhere.</p> : null}
      {step === "choose" && slicers?.length ? <>
        <Device name="Slicer" disabled={choosing} list={slicers} value={slicer} choose={(id) => { if (id === slicer) return; choices.browse(""); setSetupError(""); setPrinter(""); setSlicer(id); resetPlan(); onChooseDevice?.("slicer", id); }} />
        {plateChoice}
        {native && (!currentCapabilities || currentCapabilities.error) ? null : <MaterialPicker profiles={profiles && {
          list: profiles, selected: spool, plate: plateType,
          choosePlate: (name) => { setPlates((before) => new Map(before).set(target, name)); resetPlan(); },
          chooseMaterial: (kind) => changeProfile(profileFor(profiles, kind)),
          chooseProfile: (name) => changeProfile(profiles.find((one) => one.name === name)),
        }} catalogued={filaments === true} chosen={catalogue} hex={colour} material={material} designMaterial={originalMaterial} currentBrand={profiles ? materialBrand : brand} defaultBrand={selected?.model?.startsWith("Bambu Lab") ? "Bambu Lab" : undefined}
          onMaterial={(kind, maker) => { setMaterial(kind); setBrand(maker); chooseFilament(null); resetPlan(); }}
          onChoose={(one, maker) => {
            if (!profiles) {
              if (one.material !== material || (one.maker || maker) !== materialBrand) resetPlan();
              setMaterial(one.material);
              setBrand(maker);
            }
            paint(one);
          }} />}
        {selected?.kind === "resin" ? <p className="hint">Open this design in your resin slicer.</p> :
          sliceBlocked ? <p className="hint">Review the print checks before slicing.</p> : null}
        {selected && !target ? <p>Choose a printer model to use its slicer profile.</p> : null}
        {checkingProfile && profileBlocked && (profileError ? <p role="alert">{profileError}</p> : <p role="status">Checking the slicer profile…</p>)}
        <button type="button" className="strong" disabled={!canConfigure} onClick={() => setStep("settings")}>Slice settings</button>
        {layoutPlates.nozzle ? <small>Selected profile · {layoutPlates.nozzle} mm nozzle</small> : null}
      </> : null}
      {step === "settings" ? <form className="print-panel" onSubmit={(event) => {
        event.preventDefault();
        if (plan.pending) return;
        const all = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "all";
        if (returnToLayers && !all) returnToLayers();
        else void inspect(all);
      }}
        onKeyDown={(event) => {
          if (event.key === "Enter" && event.target instanceof HTMLInputElement && event.target.closest(".size")) event.preventDefault();
        }}>
        {plateChoice}
        <div className="print-setup-summary"><span>{printerName} · {material}</span>
          <button type="button" className="link" onClick={changeSetup}>Change setup</button></div>
        <SliceSettings selected={preset} process={process} suggestions={plan.suggestions} options={currentCapabilities?.options ?? []}
          editable={editable} busy={false} error="" choose={plan.choose}
          revision={native && plate ? { ...plan, revise: (intent) => plan.revise(intent, plate.plate) } : undefined} change={(next) => plan.change({ process: next })}>
          <div className="print-options">
            <label className="switch"><input type="checkbox" checked={support} onChange={(event) => plan.change({ supports: event.target.checked })} /> Supports</label>
            <label className="switch"><input type="checkbox" checked={brim} onChange={(event) => plan.change({ brim: event.target.checked })} /> Brim</label>
          </div>
        </SliceSettings>
        {multiple && !slice?.bundle ? <div className="batch-actions">
          <small>Slice one plate or use these settings for all {count} plates.</small>
          <button type="submit" className="quiet-press" disabled={!canConfigure || plan.pending}>{returnToLayers ? "Return to layers" : `Slice plate ${plate?.plate}`}</button>
          <button type="submit" value="all" className="strong" disabled={!canConfigure || plan.pending}>Slice all</button>
        </div> : <button type="submit" className="strong" disabled={!canConfigure || plan.pending}>{returnToLayers ? "Return to layers" : "Slice"}</button>}
      </form> : null}
      {step === "slicing" ? <>
        <p role="status">{progress.state === "waiting" ? "Waiting for the slicer…" : result?.all
          ? `Slicing plate ${progress.plate ?? 1} of ${count}…` : "Slicing…"} {printerName} · {material}</p>
        <progress aria-label="Slicing" max={count || 1} value={result?.all && progress.plate ? progress.plate - 1 : undefined} />
        {result?.all ? <p className="hint">{layoutPlates.plates?.[(progress.plate ?? 1) - 1]?.parts.join(", ")}</p> : plateSummary}
        <button type="button" className="link" onClick={changeSettings}>Back to settings</button>
      </> : null}
      {slice && step === "review" ? <>
        <b>{printerName} · {preset.name}</b>
        {plateSummary}
        <p className="print-spool-summary"><Swatch hex={colour} /> {catalogue?.name || colourName(colour)} · {spool?.name ?? material}</p>
        <p className="hint">{[slicer, plateType].filter(Boolean).join(" · ")}</p>
        <div className="print-estimate">
          <p><b>{Math.ceil(slice.seconds / 60)} min</b>Time</p>
          <p><b>{slice.grams} g</b>Filament</p>
          <p><b>{slice.layers}</b>Layers</p>
        </div>
        {slice.bundle && files && <p className="hint">
          All plates · {Math.ceil(files.reduce((sum, file) => sum + file.seconds, 0) / 60)} min · {Number(files.reduce((sum, file) => sum + file.grams, 0).toFixed(2))} g
        </p>}
        {slice.warnings.map((warning, index) => {
          const raw = warning === "bed temperature too high than filament";
          if (!raw && !warning.startsWith("High bed temperature.")) return <p key={index} role="alert">{warning}</p>;
          return <div key={index} className="slice-warning" role="alert">
            <b>High bed temperature</b>
            <p>{raw ? "The slicer flagged this combination of plate and filament." : warning.slice("High bed temperature.".length).trim()}</p>
            <button type="button" className="link" onClick={changeSetup}>Review plate and filament</button>
          </div>;
        })}
        {download ? <SliceDownload file={download} /> : <p role="status">Review the print checks before downloading.</p>}
        {onPreview && visual && files && previewing !== slice.job ? <button type="button" className="quiet-press" onClick={() => preview(files)}>Preview layers</button> : null}
        <button type="button" className="link" onClick={changeSettings}>Edit slice settings</button>
        {multiple && !slice.bundle ? <button type="button" className="link" onClick={changeSetup}>Choose another plate</button> : null}
      </> : null}
      {issue || missingSlicer || profileError || selected?.kind === "resin" || (selected && !target) ? modelFile : null}
    </section>
  );
  if (!layout) return panel;
  return layout(panel, {
    current: step === "slicing" || step === "review" ? "Layers" : "Prepare",
    adjust: () => {
      if (step === "slicing") edit();
      changeSetup();
      onAdjust?.(slicer);
    },
    prepare: step === "review" || step === "slicing" ? changeSettings : undefined,
    layers: returnToLayers,
  });
}
