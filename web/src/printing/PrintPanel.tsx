import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Trouble } from "../api/client";
import { Choice } from "../components/Choice";
import type { Filament } from "../api/types";
import { matchedShade, otherBrands, profileFor, shortName, type FilamentProfile } from "../filaments/FilamentProfiles";
import { closestShade } from "../filaments/Swatches";
import { MaterialPicker } from "../filaments/MaterialPicker";
import { providerNames, SliceAdvice } from "./SliceAdvice";
import { useSlicePlan, type AdviceProvider } from "./useSlicePlan";
import { useSupportCost, type SupportCost } from "./useSupportCost";
import { said } from "../state";
import { SliceSettings, type ProcessOption } from "./SliceSettings";
import { SlicerActions, SlicerGuide } from "./SlicerGuide";
import { describeProfile, matchingFilament, preferProfile, preferredProfile, savedPrinters, type PrinterProfile } from "./PrinterProfiles";
import { usePrinterChoices, type PrinterSetup } from "./usePrinterChoices";
import { mainOf, useColour } from "../lib/colours";
import { Device, Swatch, colourName } from "./PrintOptions";
import { NATIVE_SLICERS, deviceTitle, preferredSlicer } from "./devices";
import { below } from "../lib/below";
import { Icon } from "../components/Icon";
import type { SliceActivity } from "./SliceNote";
import { FileCheck, useFileCheck } from "./FileCheck";
import { SliceReview } from "./SliceReview";
import type { SliceFile } from "./SliceDownload";
import { useChatSetup, type ChatSetup } from "./useChatSetup";
import { usePlateEditor, usePlates, type PlateOverview } from "./usePlates";
import { completeSlice, forgetSavedSlice, forgetSlice, lastView, pendingSlice, rememberSlice, rememberView, type SliceSession } from "./sliceSession";
import { leave, rejoin, usePrinting, whenAvailable, type Slice } from "./usePrinting";
import "./printing.css";

import type { PrintPathProps } from "./PrintPath";
import type { SliceSource } from "./SlicePreview";

function SliceLoading({ label, detail }: { label: string; detail?: string }) {
  return <div className="slice-working" role="status">
    <b><span className="dots" aria-hidden="true"><i /><i /><i /></span>{label}</b>
    {detail && <p className="hint">{detail}</p>}
    <progress aria-label={label} />
  </div>;
}

type Files = (Slice & SliceFile)[];

// The viewer holds its callback while the sidebar can change settings or close.
function usePlateSwitch() {
  type Switch = (review: Files, plate: number, expired?: boolean) => void;
  const current = useRef<Switch>(undefined);
  return {
    choose: (review: Files, plate: number) => current.current?.(review, plate),
    expire: (review: Files, plate: number) => current.current?.(review, plate, true),
    listen(select: Switch) {
      current.current = select;
      return () => { current.current = undefined; };
    },
  };
}

interface Props {
  layout?: (panel: ReactNode, path: PrintPathProps) => ReactNode;
  onAdjust?: (slicer: string) => void;
  previewing?: string;
  active?: boolean;
  reviewing?: boolean;
  chatSetup?: ChatSetup | undefined;
  provider?: AdviceProvider | undefined;
  aiReady?: boolean | undefined;
  onActivity?: ((message: SliceActivity | null) => void) | undefined;
  onPlugins?: (() => void) | undefined;
  initialPrinter?: string | undefined;
  initialSlicer?: string | undefined;
  onChooseDevice?: (kind: "printer" | "slicer", id: string) => void;
  onColour?: (one: Filament | null) => void;
  onArrangement?: ((overview: PlateOverview | null) => void) | undefined;
  onDownload?: (file: SliceFile | null) => void;
  onPreview?: ((source: SliceSource | null) => void) | undefined;
  design: string;
  version: number;
  reviewKey?: string | undefined;
  colour: string | undefined;
  designFilament?: Filament | undefined;
  material: string;
  supports: boolean;
  multipart?: boolean;
  sliceBlocked?: boolean;
  filaments?: boolean | undefined;
  printerSetup: PrinterSetup;
  checks?: (supports: boolean | undefined, cost: SupportCost | null) => ReactNode;
}

export function PrintPanel({ onPlugins, reviewing = false, chatSetup, aiReady, provider, onActivity, layout, onAdjust, previewing, active = true, design, version, reviewKey, material: originalMaterial, colour: initialColour, designFilament, supports, multipart, filaments, printerSetup, checks, onArrangement, onDownload, onPreview, onColour, initialPrinter, initialSlicer, onChooseDevice, sliceBlocked = false }: Props) {
  const [destination] = useState(() => lastView(design, version, reviewKey));
  const [recovery, setRecovery] = useState(() => {
    const saved = active && !reviewing && !chatSetup ? pendingSlice(design, version) : undefined;
    return saved && saved.design === design && saved.version === version && saved.reviewKey === reviewKey ? saved : undefined;
  });
  const [recovered, setRecovered] = useState<Files>();
  const [restored, setRestored] = useState(false);
  const [printer, setPrinter] = useState(recovery?.printer || initialPrinter || "");
  const designColour = mainOf(useColour(design));
  const originalColour = (initialColour || designColour).toLowerCase();
  const { slicers, slicer, setSlicer, refreshSlicers, step, setStep, setProgress, measure, native, inspectSlicer, progress, edit, resume, problem } = usePrinting(design, version, originalColour, !!filaments, recovery?.slicer || initialSlicer || printerSetup.model?.slicer, active, !!recovery);
  const restoringSetup = recovery?.saved && destination !== "preview" && destination !== undefined;
  const inPreview = !restoringSetup && (step === "slicing" || step === "review");
  const [restoreSettings, setRestoreSettings] = useState(!recovery && destination === "settings");
  useLayoutEffect(() => {
    if (!active || reviewing || recovery || restoreSettings) return;
    rememberView(design, version, inPreview ? "preview" : step === "settings" ? "settings" : "prepare", reviewKey);
  }, [active, reviewing, recovery, restoreSettings, design, version, inPreview, step, reviewKey]);
  const catalogues = NATIVE_SLICERS.filter((name) => slicers?.some((one) => one.native && one.id === name));
  const choices = usePrinterChoices(!!slicer, printerSetup, slicer, catalogues);
  const selected = choices.rows.find((one) => one.id === printer);
  const [choosing, setChoosing] = useState(false);
  const [setupError, setSetupError] = useState("");
  // undefined allows an initial setup. null keeps a manual setup Custom.
  const [loaded, setLoaded] = useState<PrinterProfile | null | undefined>(recovery ? null : undefined);
  const [profileFailure, setProfileProblem] = useState("");
  // A workshop change can replace the design’s printer without a new revision.
  const bed = JSON.stringify(printerSetup.model ?? printerSetup.workshop);
  const [previousBed, setPreviousBed] = useState(bed);
  if (previousBed !== bed) {
    setPreviousBed(bed);
    if (!choosing) {
      setPrinter("");
      setLoaded(undefined);
      setProfileProblem("");
    }
  }
  // Print can edit a profile while this panel stays mounted behind it.
  const defaultSlicer = preferredSlicer(slicers ?? [])?.id ?? "";
  const [lastDefault, setLastDefault] = useState(defaultSlicer);
  if (defaultSlicer !== lastDefault && active) {
    setLastDefault(defaultSlicer);
    if (loaded?.slicer === "" && step === "choose") setLoaded(undefined);
    setProfileProblem("");
  }
  const [setups, setSetups] = useState(savedPrinters);
  const [wasActive, setWasActive] = useState(active);
  if (wasActive !== active) {
    setWasActive(active);
    if (active) {
      const next = savedPrinters();
      setSetups(next);
      if (loaded && !next.some(row => JSON.stringify(row) === JSON.stringify(loaded))) setLoaded(undefined);
      if (profileFailure && JSON.stringify(next) !== JSON.stringify(setups)) setProfileProblem("");
    }
  }
  const savedModel = printerSetup.model ?? printerSetup.workshop;
  const modelId = savedModel ? "model:" + savedModel.name : initialPrinter;
  const preferred = loaded === undefined && setups.length && native && active && step === "choose"
    ? preferredProfile(setups, catalogues, defaultSlicer, modelId, initialSlicer || printerSetup.model?.slicer) : undefined;
  function custom() {
    setLoaded(null);
    setProfileProblem("");
  }
  const [requested, setMaterial] = useState(recovery?.material ?? originalMaterial);
  const [brand, setBrand] = useState(recovery?.brand ?? "");
  const [profileName, setProfileName] = useState("");
  const [picked, chooseFilament] = useState<Filament | "design" | null>(null);
  const target = selected?.model ?? "";
  const nozzles = native ? selected?.nozzles : undefined;
  const [diameters, setDiameters] = useState(() => new Map<string, number>(recovery?.nozzle ? [[JSON.stringify([recovery.slicer, recovery.target]), recovery.nozzle]] : []));
  const modelKey = JSON.stringify([slicer, target]);
  const nozzle = nozzles?.find((size) => size === diameters.get(modelKey)) ?? nozzles?.[0];
  const profileProblem = profileFailure || (loaded && slicer && !choices.loading &&
    ((loaded.slicer || defaultSlicer) !== slicer || loaded.printer !== target || loaded.nozzle !== nozzle)
    ? "The saved printer setup is unavailable. Choose another profile or Custom." : "");
  const machine = native ? JSON.stringify([slicer, target, nozzle, originalColour, !!filaments]) : slicer;
  const profile = native ? JSON.stringify([machine, requested]) : slicer;
  const [capabilities, setCapabilities] = useState<{ id: string; options: ProcessOption[]; editable: boolean; input?: string; filaments?: FilamentProfile[]; error?: string }>();
  const currentCapabilities = capabilities?.id === (capabilities?.filaments ? machine : profile) ? capabilities : undefined;
  if (capabilities && !currentCapabilities) setCapabilities(undefined);
  const profiles = currentCapabilities?.filaments;
  const saved = !profileName && designFilament?.maker && designFilament.line && profiles?.find((row) =>
    (row.material === requested || row.material + "+" === requested) &&
    row.colours?.[0]?.maker === designFilament.maker && row.colours[0].line === designFilament.line);
  const spool = loaded && profiles ? matchingFilament(profiles, loaded) : saved || (profiles && profileFor(profiles, requested, profileName));
  const material = spool?.material ?? requested;
  // A print choice belongs to one setup. Always match from the original design.
  const palette = JSON.stringify([machine, originalColour, originalMaterial]);
  const [previousPalette, setPreviousPalette] = useState(palette);
  if (previousPalette !== palette) {
    setPreviousPalette(palette);
    chooseFilament(recovery?.picked ?? null);
    setProfileName(recovery?.filament ?? (loaded?.printer === target && (loaded.slicer || defaultSlicer) === slicer ? loaded.filament : ""));
  }
  const nearest = spool?.colours && (matchedShade(spool) ?? closestShade(originalColour, spool.colours));
  const exact = nearest?.hexes[0]?.toLowerCase() === originalColour ? nearest : undefined;
  const automatic = spool?.match?.close ? nearest : exact;
  const catalogue = picked === "design" ? null : picked ?? automatic ?? null;
  const colour = catalogue?.hexes[0] ?? originalColour;
  useLayoutEffect(() => { onColour?.(catalogue); }, [catalogue, onColour]);
  const changeProfile = (next: FilamentProfile | undefined) => {
    if (!next || next === spool) return;
    custom();
    setMaterial(next.material);
    setProfileName(next.name);
    chooseFilament(null);
    resetPlan();
  };
  const [plates, setPlates] = useState(() => new Map<string, string>(recovery?.plateType ? [[recovery.target, recovery.plateType]] : []));
  const manualPlate = plates.get(target);
  const plateType = manualPlate ? spool?.plates?.find((name) => name === manualPlate) : spool?.plates?.[0];
  const alternatives = profiles && spool && step === "choose" ? otherBrands(profiles, spool, colour, plateType) : [];
  const plateError = spool?.plates && !plateType
    ? spool.plates.length ? `${manualPlate} doesn’t match this filament. Choose a compatible build plate.` : "No compatible build plates. Choose another filament profile."
    : "";
  const checkingProfile = native && !!target && !!selected && !selected.unavailable && selected.kind !== "resin";
  const mismatch = loaded && profiles && (!spool || (plateType ?? "") !== loaded.plate);
  const profileError = currentCapabilities?.error || plateError || (mismatch && "This saved filament or plate is unavailable. Edit the profile in Print or choose Custom.") || (profiles && !spool
    ? profiles.length ? `No profile for ${material} on this printer. Choose a supported material.` : "No compatible filament profiles. Choose another printer or slicer."
    : "");
  const profileBlocked = !!preferred || !!profileProblem || selected?.unavailable || (native && (!selected || !currentCapabilities || !!profileError)) || (!native && step === "settings" && (!currentCapabilities || !!currentCapabilities.error));
  const editable = currentCapabilities?.editable === true;
  const setup = checkingProfile && spool && !preferred && !profileError && !profileProblem && !choosing && !choices.loading
    ? { design, number: version, printer: target, nozzle, slicer, material, filament_profile: spool.name, plate_type: plateType } : null;
  const initial = usePlates(setup, sliceBlocked);
  const mixedBrims = initial.plates?.some((one) => one.brim) && initial.plates.some((one) => !one.brim);
  const defaultBrim = mixedBrims ? undefined : initial.selected?.brim ?? false;
  const visual = selected?.preview;
  const materialBrand = profiles ? spool?.vendor ?? "" : catalogue?.maker || brand;
  const plan = useSlicePlan(active && !sliceBlocked && editable && !!target, {
    design, number: version, printer: target, nozzle, material,
    supports: native ? undefined : supports, brim: defaultBrim,
    slicer, filament_profile: spool?.name, plate_type: plateType,
  }, currentCapabilities?.options, provider);
  const { preset, process, supports: support, brim, reset: resetPlan } = plan;
  // A brim changes how many parts fit. Keep the settings while the server packs them again.
  const width = brim !== false ? process.overrides?.brim_width : undefined;
  const layoutPlates = usePlateEditor(initial, setup, brim, width, sliceBlocked);
  const plate = layoutPlates.selected;
  const { arrangement, choose: choosePlate } = layoutPlates;
  const count = layoutPlates.plates?.length ?? 0;
  const supported = layoutPlates.plates?.filter((one) => one.supports).map((one) => one.plate);
  const affected = supported?.length ? (supported.length === 1 ? `Plate ${supported[0]}` : `Plates ${supported.join(", ")}`) : "";
  const supportNote = !native || layoutPlates.loading || layoutPlates.problem ? ""
    : support === true ? (count > 1 ? "Supports enabled for all plates" : "Supports enabled")
    : !affected ? "" : support === false ? `Supports are off. Check the overhangs on ${affected}.`
    : count > 1 ? `Automatic supports · ${affected}` : "Automatic supports for steep overhangs";
  const arranging = !sliceBlocked && !recovery?.saved && step !== "review";
  const locked = plan.pending || step === "slicing";
  const plateSummary = plate && plate.parts.length > 0 && <p className="hint">Plate {plate.plate} · {plate.parts.join(", ")}</p>;
  const plateChoice = layoutPlates.loading ? <SliceLoading label="Arranging parts on plates…" />
    : plate && layoutPlates.plates && layoutPlates.plates.length > 1 ? <Choice label="Plate to slice" value={String(plate.plate)}
      options={layoutPlates.plates.map(({ plate, parts }) => ({ value: String(plate), name: `Plate ${plate}`, note: parts.join(", "), summary: parts.join(", ") }))}
      choose={(value) => layoutPlates.choose(Number(value))} /> : plateSummary;
  async function choosePrinter(id: string, automatic = false, row?: PrinterProfile) {
    const one = (!automatic && choices.catalog?.rows.find((row) => row.id === id)) || choices.rows.find((row) => row.id === id);
    if ((!row && (!one || one.unavailable)) || choosing) return;
    setChoosing(true);
    setSetupError("");
    try {
      const engine = row?.slicer || defaultSlicer;
      if (row && !catalogues.includes(engine)) {
        setProfileProblem(`${engine} has no available printer profiles. Choose Custom or another slicer.`);
        return;
      }
      const model = row ? await choices.lookup(engine, row.printer) : choices.offered(one!, automatic);
      if (row && !model?.nozzles?.includes(row.nozzle)) {
        setProfileProblem("This printer or nozzle is unavailable. Edit the profile in Print or choose Custom.");
        return;
      }
      const before = printerSetup.model ?? printerSetup.workshop;
      const source = row ? engine : (automatic ? (before?.slicer ? choices.catalog?.active : undefined) : choices.catalog?.viewed);
      if (reviewing && (!model || before?.name !== model.name || before.size.join() !== model.size.join())) {
        setSetupError("Choose a compatible printer in Prepare.");
        return;
      }
      if (!reviewing && model && (before?.name !== model.name || before?.size.join() !== model.size.join() || (source && before?.slicer !== source))) {
        const { name, size, kind } = model;
        const nativeModel = source || model.slicer;
        await printerSetup.onChoose(nativeModel ? { name, size, kind, slicer: nativeModel } : model);
      }
      setProfileProblem("");
      if (row || !automatic) setLoaded(row ?? null);
      if (!automatic && row) preferProfile(row.name);
      if (row) {
        setDiameters(before => new Map(before).set(JSON.stringify([engine, row.printer]), row.nozzle));
        setMaterial(row.material);
        setProfileName(row.filament);
        setPlates(before => new Map(before).set(row.printer, row.plate));
        chooseFilament(null);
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
      if (row) setProfileProblem(said(error));
      else setSetupError(said(error));
    } finally {
      setChoosing(false);
    }
  }
  useEffect(() => {
    const id = preferred ? "model:" + preferred.printer : !printer && choices.first?.id;
    if (!slicer || !id || choices.loading || choosing || setupError || profileProblem || (reviewing && !native)) return;
    const pending = window.setTimeout(() => void choosePrinter(id, true, preferred), 0);
    return () => window.clearTimeout(pending);
    // The initial selection should apply once. Explicit choices use the same path.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [printerSetup, printer, preferred?.name, defaultSlicer, choices.first?.id, choices.loading, choosing, setupError, profileProblem, slicer, reviewing, native]);
  const [waitingFor, setWaitingFor] = useState<string>();
  const inspectProfile = (!recovery || !!recovered) && !preferred && !currentCapabilities && !!target && active && !choosing && (checkingProfile || step === "settings" || !!recovery);
  useEffect(() => {
    if (!inspectProfile || !slicer) return;
    const controller = new AbortController();
    const { signal } = controller;
    void whenAvailable(() => inspectSlicer(target, nozzle), signal, () => setWaitingFor(profile)).then((here) => {
      const list = native ? here.filaments : undefined;
      if (!signal.aborted) setCapabilities({ id: list ? machine : profile, filaments: list, input: here.input, options: here.options, editable: here.options.length > 0 });
    }).catch((error: unknown) => {
      if (!signal.aborted) setCapabilities({ id: profile, options: [], editable: false, error: said(error) });
    });
    return () => controller.abort();
  }, [inspectProfile, inspectSlicer, slicer, profile, target, nozzle, material, machine, native]);
  const settingsFor = (use: string, values: typeof process) => ({
    design, number: version, nozzle, material, use, supports: support, brim, plate: plate?.plate, layout: layoutPlates.layout,
    filament_profile: spool?.name, plate_type: plateType, colour: native ? colour : undefined,
    process: editable ? Object.fromEntries((currentCapabilities?.options ?? []).flatMap(({ key }) => {
      const value = values.overrides?.[key] ?? values[key as keyof Omit<typeof values, "overrides">];
      return value === undefined ? [] : [[key, value]];
    })) : undefined,
  });
  const settings = settingsFor(preset.use, process);
  // Only where supports are needed and on. Another colour takes as long as this one.
  const supportCost = useSupportCost(active && checks && native && step === "choose" && !plan.pending && !choosing && !sliceBlocked && !profileBlocked
    && !layoutPlates.loading && !layoutPlates.problem && plate?.supports && support !== false
    ? { ...settings, supports: undefined, colour: undefined, printer: target, slicer } : null);
  // Each reviewed job belongs to a plate within the same layout and settings.
  const [result, setResult] = useState<{ inputs: string; all: boolean; files: Files }>();
  const slicing = step === "slicing" && progress.state === "running" ? (result?.all ? progress.plate ?? 1 : plate?.plate) : undefined;
  useLayoutEffect(() => {
    if (!arranging || !arrangement || !plate || !onArrangement) return;
    const { edit, ...view } = arrangement;
    onArrangement({
      ...view, selected: slicing ?? plate.plate, count: layoutPlates.beds, locked, choose: choosePlate,
      ...(slicing ? { slicing } : {}),
      ...(edit && step === "choose" && !locked ? { edit } : {}),
    });
    return () => onArrangement(null);
  }, [arranging, arrangement, plate, layoutPlates.beds, locked, choosePlate, onArrangement, slicing, step]);
  const keyFor = (values = settings) => JSON.stringify([reviewKey, { ...values, plate: undefined },
    target, bed, slicer, materialBrand, colour, catalogue?.id, layoutPlates.plates, arrangement?.placements]);
  const inputs = keyFor();
  const multiple = native && count > 1;
  const files = result?.inputs === inputs ? result.files : undefined;
  const slice = multiple ? files?.find((one) => one.plate === plate?.plate) : files?.[0];
  const check = useFileCheck(slice, provider);
  const needsLayout = multipart && currentCapabilities?.input === "stl";
  const canConfigure = !needsLayout && !!target && !!slicer && !choosing && !sliceBlocked && !profileBlocked
    && !layoutPlates.loading && !layoutPlates.problem && !(native && !plate) && selected?.kind !== "resin";
  if (restoreSettings && (canConfigure || setupError || profileError || problem || choices.problem)) {
    setRestoreSettings(false);
    if (canConfigure) setStep("settings");
  }
  const switchPlate = usePlateSwitch();
  function preview(review: Files, number = plate?.plate ?? 1, scanning = false) {
    const file = multiple ? review.find((one) => one.plate === number) : review[0];
    if (!visual || !file) return;
    const batch = multiple && layoutPlates.plates ? {
      id: file.bundle?.id ?? review[0]!.job, selected: number,
      plates: layoutPlates.plates.map(({ plate, parts }) => {
        const ready = review.find((one) => one.plate === plate);
        return { name: parts.join(", "), job: ready?.job, warnings: ready?.warnings ?? [] };
      }),
      choose: (next: number) => switchPlate.choose(review, next),
    } : undefined;
    // Only continue an actual scan. Opening an existing file starts with the plate alone.
    const placements = scanning && arrangement?.placements.filter((part) => part.plate === number).map((part) => ({ ...part, plate: 1 }));
    const arranged = arrangement && placements && placements.length ? {
      size: arrangement.size, placements, selected: 1, count: 1, locked: true, slicing: 1, choose: () => {},
    } : undefined;
    onPreview?.({ job: file.job, plate: visual.size, colour, nozzle, batch, arranged, onExpired: () => switchPlate.expire(review, number) });
  }
  const download = step === "review" && canConfigure && slice ? slice : null;
  // The menu stays accessible while the phone sheet is folded away.
  useLayoutEffect(() => {
    onDownload?.(download);
    return () => onDownload?.(null);
  }, [download, onDownload]);
  const returnToLayers = files && slice && canConfigure && !locked
    ? () => { resume(); preview(files); } : undefined;
  const changeSetup = () => { onPreview?.(null); setStep("choose"); };
  const stopRecovery = () => {
    if (recovery) {
      forgetSlice(recovery.design, recovery.version, recovery.ticket);
      if (!recovery.saved && !recovered) leave(recovery.ticket);
    }
    setRecovery(undefined);
  };
  const changeSettings = () => { plan.cancel(); onPreview?.(null); edit(); };
  const leaveSlice = () => { stopRecovery(); changeSettings(); };
  // A saved colour can change while the local slicer is still working.
  useEffect(() => {
    if (step === "settings" && !target) changeSetup();
    if (!recovery && (step === "slicing" || step === "review") && inputs !== result?.inputs) {
      changeSettings();
      if (!target) setStep("choose");
    }
  });
  // While a job is running the native slicer can be busy. Rejoin first,
  // then resolve profiles and check the plate layout against the original inputs.
  useEffect(() => {
    if (!recovery) return;
    const controller = new AbortController();
    void rejoin(recovery, controller.signal, setProgress).then(files => {
      if (!controller.signal.aborted) setRecovered(files);
    }).catch((error: unknown) => {
      if (controller.signal.aborted) return;
      if (error instanceof Trouble && error.code === "saved_slice_changed") forgetSavedSlice(recovery);
      forgetSlice(recovery.design, recovery.version, recovery.ticket);
      setRecovery(undefined);
      setSetupError(said(error));
      setStep("choose");
    });
    return () => controller.abort();
  }, [recovery, setProgress, setStep]);

  const invalid = recovery && (recovery.reviewKey !== reviewKey || problem || choices.problem || profileError || layoutPlates.problem
    || (slicers && (!slicer || (!choices.loading && (slicer !== recovery.slicer || target !== recovery.target || selected?.unavailable)))));
  const ready = currentCapabilities && !sliceBlocked && !layoutPlates.loading && (!native || initial.plates);
  const phase = !recovery || !recovered ? null : invalid ? "invalid" : !ready ? null : !restored ? "settings" : "preview";
  // Advance only when a server response makes the next step possible. The
  // callbacks read the latest panel state, including changes during the job.
  const reconnect = useEffectEvent(() => {
    if (!recovery || !recovered) return;
    if (phase === "settings") {
      plan.change(recovery.plan);
      if (recovery.layout) layoutPlates.restore(recovery.layout);
      setRestored(true);
      return;
    }
    if (phase === "invalid" || !canConfigure || inputs !== recovery.inputs) {
      stopRecovery();
      setStep("choose");
      setSetupError("The print setup changed. Check the settings and slice again.");
      return;
    }
    completeSlice(recovery, recovered[0]?.saved);
    setRecovery(undefined);
    if (recovery.plate) choosePlate(recovery.plate);
    setResult({ inputs, all: recovered.length > 1, files: recovered });
    if (restoringSetup) setStep(destination === "settings" ? "settings" : "choose");
    else {
      resume();
      preview(recovered, recovery.plate, !recovery.saved);
    }
  });
  useEffect(() => {
    if (!phase) return;
    const frame = requestAnimationFrame(reconnect);
    return () => cancelAnimationFrame(frame);
  }, [phase]);
  const printerName = deviceTitle(printer, choices.rows);
  const recommended = plan.advice?.layout === layoutPlates.layout ? plan.advice : undefined;
  const useAdvice = !!aiReady && native && editable && !plan.manual && !recommended;
  const canReview = reviewing && active && canConfigure && useAdvice && !plan.pending && !plan.problem;
  const reviewed = useRef(false);
  useEffect(() => {
    if (!reviewing) reviewed.current = false;
    if (!canReview || !plate || reviewed.current) return;
    const timer = window.setTimeout(() => {
      reviewed.current = true;
      void plan.recommend(plate.plate, layoutPlates.layout);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [reviewing, canReview, plate, layoutPlates.layout, plan]);
  const reviewProblem = reviewing && (!native && slicers
    ? catalogues.length ? "Select OrcaSlicer or Bambu Studio in Prepare for AI settings."
      : "AI settings need OrcaSlicer or Bambu Studio. Install one and refresh the slicer list in Prepare."
    : !canConfigure && (setupError || profileError || layoutPlates.problem || choices.problem ||
      (sliceBlocked && "Review the print checks in Prepare.") ||
      (slicers && !choices.loading && (!choices.first || !printer && !choosing && !target) && "Choose a compatible printer in Prepare.")));
  const adviceStatus = recommended ? "AI recommendation" : plan.manual ? "Your slice settings" : "";
  const showSettings = () => {
    setStep("settings");
    if (!provider && useAdvice && !plan.problem && plate && !returnToLayers) void plan.recommend(plate.plate, layoutPlates.layout);
  };
  const activity = plan.pending ? "Checking slice settings…" : step !== "slicing" ? ""
    : recovery?.saved ? "Opening saved slice…" : recovery && recovered ? "Checking the sliced file…" : progress.state === "waiting" ? "Waiting for the slicer…" : multiple
      ? `Slicing plate ${slicing} of ${count}…` : `Slicing with ${slicer}…`;
  const status = plan.pending ? "Checking part sizes, bed contact and overhangs for this setup…"
    : plan.problem || problem || reviewProblem || (step === "review" && slice
      ? check.note?.pending ? "Reviewing the final G-code summary…" : (multiple ? `Plate ${slice.plate} ready · ${slice.layers} layers` : `Slice ready · ${slice.layers} layers`)
      : activity || (canConfigure ? adviceStatus : ""));
  const machineLabel = [slicer, printerName, nozzle && nozzle + " mm nozzle", material].filter(Boolean).join(" · ");
  const values = editable && !plan.pending && !plan.problem && !problem && !reviewProblem
    ? `${recommended ? "AI chose " : ""}${preset.name} · ${process.layer_height} mm layers · ${process.wall_loops} wall${process.wall_loops === 1 ? "" : "s"} · ${process.sparse_infill_density}% infill`
    : "";
  // The server has already verified the file. Decode it while the editor
  // refreshes its controls. Downloads still wait for the full setup match.
  const opening = recovery?.saved && !restoringSetup ? recovery : undefined;
  useLayoutEffect(() => {
    onActivity?.(status ? {
      opening: opening ? {
        job: (recovered?.find(one => one.plate === opening.plate) ?? recovered?.[0])?.job,
        colour: opening.colour ?? originalColour, nozzle: opening.nozzle,
      } : undefined,
      busy: locked || !!check.note?.pending, status, setup: machineLabel, values, reason: recommended?.reason, plates: recommended?.plates,
    } : null);
    return () => onActivity?.(null);
  }, [onActivity, status, locked, machineLabel, values, recommended, check.note?.pending, opening, recovered, originalColour]);
  async function inspect(all: boolean, recommend = false, selectedPlate = plate) {
    if (locked || !canConfigure || (all && !multiple)) return;
    onPreview?.(null);
    let values = settings;
    let chosenProcess = process;
    let chosenPreset = preset;
    if (recommend && plate) {
      const choice = await plan.recommend(plate.plate, layoutPlates.layout);
      if (!choice) return;
      chosenPreset = choice;
      chosenProcess = choice.settings;
      values = settingsFor(choice.use, choice.settings);
    }
    const key = keyFor(values);
    const previous = files && key === inputs ? files : [];
    const request = { inputs: key, all, files: previous };
    setResult(request);
    const expected = all ? layoutPlates.plates : (multiple || multipart || layoutPlates.layout) && selectedPlate ? [selectedPlate] : undefined;
    let running: SliceSession | undefined;
    const reviewed = await measure({ ...values, plate: selectedPlate?.plate }, target, expected, (id) => {
      running = {
        ticket: id, design, version, reviewKey, colour, inputs: key, expected, printer, target, slicer, nozzle, material, brand,
        filament: spool?.name, picked, plateType, plate: selectedPlate?.plate, layout: layoutPlates.layout,
        plan: { preset: chosenPreset, process: chosenProcess, supports: support, brim },
      };
      rememberSlice(running);
    });
    if (running && reviewed) completeSlice(running, reviewed[0]?.saved);
    if (reviewed) {
      const latest = reviewed[0]!;
      // Each version has one saved file. Older plates may still be available for download.
      const kept = all || !multiple ? [] : previous
        .filter((one) => one.plate !== latest.plate && (!latest.retained || (one.plate && latest.retained.includes(one.plate))))
        .map((one) => latest.saved && one.saved ? { ...one, saved: undefined } : one);
      const ready = [...kept, ...reviewed];
      setResult({ ...request, files: ready });
      preview(ready, selectedPlate?.plate, true);
      if (recommend && reviewed[0]) void check.review(reviewed[0]);
    }
  }
  // Use the current settings when the viewer asks to switch. Ignore requests from old reviews.
  useLayoutEffect(() => switchPlate.listen((review, next, expired) => {
    if (step !== "review" || review !== files) return;
    if (expired) {
      if (next !== (plate?.plate ?? 1)) return;
      setResult({ inputs, all: false, files: slice?.bundle || !multiple ? [] : review.filter(one => one.plate !== next) });
      onPreview?.(null);
      return edit("This slice has expired. Slice again.");
    }
    const selected = layoutPlates.plates?.find((one) => one.plate === next);
    if (!canConfigure || !selected || next === plate?.plate) return;
    choosePlate(next);
    if (review.some((one) => one.plate === next)) preview(review, next);
    else void inspect(false, false, selected);
  }));
  const askProvider = useAdvice && canConfigure && !returnToLayers && provider;
  const missingSlicer = slicers && !slicers.length;
  function refresh() {
    choices.clear();
    setCapabilities(undefined);
    setSetupError("");
    refreshSlicers();
  }
  const needsPrinter = !!slicer && !target && (!printerSetup.model && !printerSetup.workshop || !!selected);
  const modelFile = <a className="quiet-press" href={below(`/api/designs/${design}/${version}.3mf`)} download>Download 3MF</a>;
  const chatProblem = useChatSetup(chatSetup, {
    design, version, active, step: plan.pending ? "slicing" : step, slicers, native, target, choosing, nozzles, nozzle,
    setNozzle: (size) => { custom(); setDiameters((before) => new Map(before).set(modelKey, size)); },
    options: currentCapabilities?.options, layoutPlates, sliceBlocked, plan, changeSetup, changeSettings,
    slice: (all) => {
      if (!canConfigure || locked) return false;
      if (returnToLayers && (!all || !multiple || slice?.bundle)) returnToLayers();
      else void inspect(all && multiple);
      return true;
    },
  });
  const issue = profileProblem || chatProblem || problem || setupError || (!native && currentCapabilities?.error) || choices.problem || layoutPlates.problem ||
    (needsLayout && "This plugin takes one STL. Choose OrcaSlicer or Bambu Studio for separate parts, or download the 3MF.");
  const panel = (
    <section className="print-panel" aria-label="Prepare a print">
      {issue ? <p role="alert">{issue} {issue === layoutPlates.problem && layoutPlates.retry ? <button type="button" className="link" onClick={layoutPlates.retry}>Try again</button> : null}</p> : null}
      {!slicers && !problem ? <SliceLoading label="Looking for slicers…" /> : null}
      {!plan.pending && step === "choose" && !!slicer && setups.length > 0 && <Choice label="Printer profile"
        disabled={choosing} value={profileProblem ? "invalid" : loaded?.name ?? preferred?.name ?? ""} placeholder="Choose a profile"
        options={[
          ...setups.map(row => ({ value: row.name, name: row.name, note: describeProfile(row, defaultSlicer) })),
          { value: "", name: "Custom", note: "Choose the printer and settings manually.", divider: true },
        ]}
        choose={name => {
          const row = setups.find(one => one.name === name);
          if (row) void choosePrinter("model:" + row.printer, false, row);
          else { preferProfile(""); custom(); }
        }} />}
      {!plan.pending && step === "choose" && !!slicer && (choices.rows.length || choices.catalog) ? (
        <div className="print-machine">
          <Device name="Printer" catalog={choices.catalog} list={choices.rows} value={printer} choose={(id) => void choosePrinter(id)} disabled={choosing} />
          {nozzles && nozzle !== undefined && <Choice label="Nozzle" disabled={choosing || nozzles.length === 1}
            value={String(nozzle)} options={nozzles.map((size) => ({ name: size + " mm", value: String(size) }))}
            choose={(value) => {
              custom();
              setDiameters((before) => new Map(before).set(modelKey, Number(value)));
              onPreview?.(null);
            }} />}
        </div>
      ) : null}
      {native && choices.loading && <p role="status">Reading printer profiles…</p>}
      {!plan.pending && step === "choose" && !slicers?.length && checks?.(support, null)}
      {missingSlicer && <p role="status">No slicers available. You can enable one in Plugins.</p>}
      {!plan.pending && step === "choose" && slicers?.length ? <>
        <Device name="Slicer" refresh={refresh} disabled={choosing} list={slicers} value={slicer} choose={(id) => { if (id === slicer) return; custom(); choices.browse(""); setSetupError(""); setPrinter(""); setSlicer(id); resetPlan(); onChooseDevice?.("slicer", id); }} />
        {native && <SlicerGuide installed={catalogues} onInstalled={refresh} />}
        {plateChoice}
        {native && (!currentCapabilities || currentCapabilities.error) ? null : <MaterialPicker profiles={profiles && {
          list: profiles, selected: spool, plate: plateType,
          choosePlate: (name) => { custom(); setPlates((before) => new Map(before).set(target, name)); resetPlan(); },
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
            chooseFilament(one);
          }} />}
        {spool && <div className="filament-match">
          <span><Swatch hex={originalColour} /> Design {originalColour.toUpperCase()}</span>
          {spool.colour_source && <span>Colours from {spool.colour_source}</span>}
          {!spool.colours?.length ? <span>No colour chart for this profile</span>
            : catalogue && (picked || !exact) ? <button type="button" className="link" onClick={() => chooseFilament("design")}>Use design colour</button>
            : exact ? <span>Exact match</span>
            : nearest ? <span>Closest <button type="button" className="link" onClick={() => chooseFilament({ ...nearest, profile: spool.name })}>
              <Swatch hex={nearest.hexes[0]!} /> Use {nearest.name}
            </button></span> : null}
        </div>}
        {spool && !plateError && <fieldset className="other-brands">
          <legend>Other brands</legend>
          {!alternatives.length && <p className="hint">No other compatible brands have a colour chart for this setup.</p>}
          {alternatives.map(({ profile, shade }) =>
            <button key={profile.name} type="button" className="quiet-press" onClick={() => {
              if (plateType) setPlates((before) => new Map(before).set(target, plateType));
              changeProfile(profile);
              chooseFilament({ ...shade, profile: profile.name });
            }}>
              <Swatch hex={shade.hexes[0]!} /> {shortName(profile.name)} · {shade.name}
            </button>)}
        </fieldset>}
        {selected?.kind === "resin" ? <p className="hint">Open this design in your resin slicer.</p> :
          sliceBlocked && !checks ? <p className="hint">Review the print checks before slicing.</p> : null}
        {selected && !target ? <p>Choose a printer model to use its slicer profile.</p> : null}
        {checkingProfile && !profileProblem && profileBlocked && (profileError ? <p role="alert">{profileError}</p> : <SliceLoading label={waitingFor === profile ? "Waiting for the slicer…" : "Checking the slicer profile…"} />)}
        {plan.problem && <p role="alert">{plan.problem}</p>}
        <div className="slice-start">
          {supportNote && (support !== false || !checks) && <p className="hint">{supportNote}</p>}
          {recommended && !returnToLayers && <p className="hint">AI recommendation · {process.layer_height} mm · {process.wall_loops} walls · {process.sparse_infill_density}% infill</p>}
          {askProvider ? <SliceAdvice provider={askProvider} final /> : useAdvice && canConfigure && !returnToLayers && <p className="hint">{plan.problem
            ? "Use the current settings or try the AI check again."
            : "AI will check the settings and review the G-code summary."}</p>}
          {checks?.(support, supportCost)}
          <div className="slice-buttons">
            <button type="button" className={native || returnToLayers ? "quiet-press" : "strong"} disabled={!canConfigure} onClick={showSettings}>
              <Icon name="adjust" size="small" /> Slice settings
            </button>
            {returnToLayers ? <button type="button" className="strong" onClick={returnToLayers}>Download sliced file</button>
              : native && <button type="button" className="strong" disabled={!canConfigure} onClick={() => void inspect(multiple, useAdvice && !plan.problem)}>
                {multiple ? "Slice all" : "Slice"}{plan.problem ? " without AI" : askProvider ? ` with ${providerNames[askProvider]}` : ""}
              </button>}
          </div>
          {askProvider && !plan.problem && <button type="button" className="link" disabled={!canConfigure} onClick={() => void inspect(multiple)}>
            {multiple ? "Slice all" : "Slice"} without AI
          </button>}
          {useAdvice && !returnToLayers && plan.problem && <button type="button" className="link" disabled={!canConfigure} onClick={() => void inspect(multiple, true)}>{askProvider ? `Retry with ${providerNames[askProvider]}` : "Retry AI check"}</button>}
        </div>
      </> : null}
      {!plan.pending && step === "settings" ? <form className="print-panel" onSubmit={(event) => {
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
        {plan.problem && <p role="alert">{plan.problem}</p>}
        {recommended && <b className="hint">AI recommendation</b>}
        <SliceSettings selected={preset} process={process} suggestions={plan.suggestions} options={currentCapabilities?.options ?? []}
          editable={editable} choose={plan.choose}
          change={(next) => plan.change({ process: next })}>
          <div className="print-options">
            {native ? <Choice label="Supports" value={support === undefined ? "auto" : support ? "on" : "off"}
              options={[
                { value: "auto", name: "Automatic", note: "Check each plate for steep overhangs" },
                { value: "on", name: "On", note: "Enable supports on every plate" },
                { value: "off", name: "Off", note: "Disable supports on every plate" },
              ]}
              choose={(value) => plan.change({ supports: value === "auto" ? undefined : value === "on" })} />
              : <label className="switch"><input type="checkbox" checked={support} onChange={(event) => plan.change({ supports: event.target.checked })} /> Supports</label>}
            <label className="switch"><input type="checkbox" checked={brim ?? plate?.brim ?? false} onChange={(event) => plan.change({ brim: event.target.checked })} /> Brim</label>
          </div>
          {supportNote && <small>{supportNote}</small>}
          {mixedBrims && (brim === undefined ? <small>Brim is automatic for each plate. Changing it applies to all plates.</small>
            : <button type="button" className="link" onClick={() => plan.change({ brim: undefined })}>Use automatic brims</button>)}
        </SliceSettings>
        {multiple && !slice?.bundle ? <div className="batch-actions">
          <small>Slice one plate or use these settings for all {count} plates.</small>
          <button type="submit" className="quiet-press" disabled={!canConfigure || plan.pending}>{returnToLayers ? "Download sliced file" : `Slice plate ${plate?.plate}`}</button>
          <button type="submit" value="all" className="strong" disabled={!canConfigure || plan.pending}>Slice all</button>
        </div> : <button type="submit" className="strong" disabled={!canConfigure || plan.pending}>{returnToLayers ? "Download sliced file" : "Slice"}</button>}
      </form> : null}
      {activity && <>
        <SliceLoading label={activity} detail={plan.pending ? "Reviewing layer height, walls and infill." : machineLabel} />
        {result?.all ? <p className="hint">{layoutPlates.plates?.[(progress.plate ?? 1) - 1]?.parts.join(", ")}</p> : plateSummary}
        <button type="button" className="link" onClick={leaveSlice}>Back to settings</button>
      </>}
      {slice && step === "review" ? <>
        <SliceReview slice={slice} files={files} download={download} changeSetup={changeSetup}
          check={<FileCheck key={slice.job} slice={slice} note={check.note} provider={provider} retry={aiReady ? () => void check.review(slice) : undefined} />}>
          <b>{printerName} · {preset.name}</b>
          {plateSummary}
          <p className="print-spool-summary"><Swatch hex={colour} /> {catalogue?.name || colourName(colour)} · {spool?.name ?? material}</p>
          <p className="hint">{[slicer, plateType].filter(Boolean).join(" · ")}</p>
          {slice.readback?.support_layers ? <p>Support paths on {slice.readback.support_layers} {slice.readback.support_layers === 1 ? "layer" : "layers"}</p>
            : support === false && plate?.supports ? <p>Supports off · Check the overhangs on this plate.</p> : null}
        </SliceReview>
        {onPreview && visual && files && previewing !== slice.job ? <button type="button" className="quiet-press" onClick={() => preview(files)}>Preview layers</button> : null}
        <button type="button" className="link" onClick={changeSettings}>Edit slice settings</button>
        {multiple && !slice.bundle ? <button type="button" className="link" onClick={changeSetup}>Choose another plate</button> : null}
      </> : null}
      {!plan.pending && step === "choose" && !slicers?.length && (missingSlicer || problem) ? <>
        {missingSlicer && <SlicerGuide installed={catalogues} onInstalled={refresh} />}
        <SlicerActions refresh={refresh} disabled={choosing} onPlugins={missingSlicer ? onPlugins : undefined} />
      </> : null}
      {missingSlicer || needsLayout || (!native && (problem || currentCapabilities?.error)) || selected?.kind === "resin" || needsPrinter ? modelFile : null}
    </section>
  );
  if (!layout) return panel;
  return layout(panel, {
    current: inPreview ? "Preview" : "Prepare",
    adjust: () => {
      stopRecovery();
      plan.cancel();
      if (step === "slicing") edit();
      changeSetup();
      onAdjust?.(slicer);
    },
    prepare: step === "review" || step === "slicing" ? leaveSlice : undefined,
    layers: returnToLayers,
  });
}
