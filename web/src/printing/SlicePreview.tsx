import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { GcodePanel, type Command, type Ending } from "./GcodePanel";
import { ask, Trouble } from "../api/client";
import { Icon } from "../components/Icon";
import { Pop } from "../components/Pop";
import { Slider } from "../components/Slider";
import { below } from "../lib/below";
import { said } from "../state";
import { pathColour, type SliceLayer } from "./SlicePaths";
import type { PlateOverview } from "./usePlates";
import "./slice-preview.css";

export interface SliceSource {
  job?: string | undefined;
  onExpired?: () => void;
  onInspected?: (loaded: boolean) => void;
  arranged?: PlateOverview | undefined;
  nozzle?: number | undefined;
  colour?: string;
  plate: readonly number[];
  batch?: {
    id: string;
    plates: { name: string; job?: string | undefined; warnings: string[] }[];
    selected: number;
    readOnly?: boolean;
    choose: (plate: number) => void;
  } | undefined;
}

interface SliceView {
  code: boolean;
  layers: SliceLayer[];
  endings?: Ending[] | undefined;
  stride: number;
  layer: number;
  only: boolean;
  progress: number;
  hidden: Set<string>;
  byFeature: boolean;
}

type Result = { job: string; view: SliceView } | { job: string; error: string; expired: boolean };

function failure(error: unknown) {
  return { error: said(error), expired: error instanceof Trouble && error.code === "unknown_slice" };
}

// Keep one full-resolution layer alongside the sampled overview. While scrubbing,
// show indexed moves immediately and fetch full geometry only when it settles.
function useDetail(job: string | undefined, layer: number | undefined) {
  const [detail, setDetail] = useState<{ job: string; layer: number; data?: SliceLayer; commands?: Command[] | undefined; error?: string; expired?: boolean }>();
  const active = detail && detail.job === job && detail.layer === layer ? detail : undefined;
  const loaded = active?.data;
  const failed = !!active?.error;
  useEffect(() => {
    if (!job || !layer || loaded || failed) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void ask<{ layers: [SliceLayer]; commands?: Command[] }>(`/api/printing?preview=${encodeURIComponent(job)}&layer=${layer}`, undefined, controller.signal).then(
        ({ layers, commands }) => { if (!controller.signal.aborted) setDetail({ job, layer, commands, data: layers[0] }); },
        (error: unknown) => { if (!controller.signal.aborted) setDetail({ job, layer, ...failure(error) }); },
      );
    }, 160);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [job, layer, loaded, failed]);
  // Never show commands from another file while the selected layer loads.
  return { active, displayed: detail?.job === job && layer ? detail : undefined, retry: () => setDetail(undefined) };
}

export function useSliceInspection(job: string | undefined, colour: string | undefined, batch?: string) {
  // Remember the controls for this batch. Keep only the active plate’s paths in memory.
  const positions = useRef(new Map<string, Omit<SliceView, "layers" | "stride">>());
  const rememberedBatch = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (batch && rememberedBatch.current !== batch) {
      positions.current.clear();
      rememberedBatch.current = batch;
    }
  }, [batch]);
  const [result, setResult] = useState<Result>();
  // Returning from the design should keep the inspected layer, filters and path position.
  const loaded = result && "view" in result ? result.job : undefined;
  const failed = result && "error" in result ? result.job : undefined;
  useEffect(() => {
    if (!batch || result?.job !== job || !result || !("view" in result)) return;
    const { layer, progress, only, byFeature, hidden, code } = result.view;
    positions.current.set(result.job, { layer, progress, only, byFeature, hidden, code });
  }, [batch, job, result]);
  useEffect(() => {
    if (!job || job === loaded || job === failed) return;
    const controller = new AbortController();
    void ask<{ layers: SliceLayer[]; endings?: Ending[]; stride?: number }>(`/api/printing?preview=${encodeURIComponent(job)}`, undefined, controller.signal).then(
      ({ layers, endings, stride = 1 }) => {
        if (controller.signal.aborted) return;
        if (!layers.length) {
          setResult({ job, error: "No layers are available to preview.", expired: false });
          return;
        }
        setResult({
          job, view: { layers, endings, stride, code: false, layer: layers.length, only: false, progress: 100, hidden: new Set(["Travel"]), byFeature: false, ...positions.current.get(job) },
        });
      },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ job, ...failure(error) }); },
    );
    return () => controller.abort();
  }, [job, loaded, failed]);
  const found = result?.job === job ? result : undefined;
  const view = found && "view" in found ? found.view : undefined;
  // The overview includes every stride-th layer and always the top layer.
  const wanted = view && view.layer !== view.layers.length && view.layer % view.stride ? view.layer : undefined;
  const { active: detail, displayed, retry: again } = useDetail(job, view?.code ? view.layer : wanted);
  const layers = view?.layers;
  const overviewRoles = useMemo(() => [...new Set(layers?.flatMap((one) => Object.keys(one.paths)))].sort(), [layers]);
  // A skipped layer gets its own draw buffers. Never re-upload the overview just to
  // add or remove a single high-resolution layer while scrubbing.
  const extra = wanted ? detail?.data : undefined;
  const overlay = useMemo(() => extra ? { layers: [extra], roles: Object.keys(extra.paths) } : undefined, [extra]);
  const roles = overlay ? [...new Set([...overviewRoles, ...overlay.roles])].sort() : overviewRoles;
  const current = extra ?? view?.layers[view.layer - 1];
  const visible = useMemo(() => pathsThrough(current?.moves ?? [], view?.progress ?? 100), [current, view?.progress]);
  const update = (change: Partial<SliceView>) => {
    setResult((previous) => previous?.job === job && previous && "view" in previous
      ? { ...previous, view: { ...previous.view, ...change } } : previous);
  };
  const expired = detail?.expired || (found && "expired" in found && found.expired);
  const retry = () => { setResult((before) => before && "error" in before ? undefined : before); again(); };
  return { retry, view, expired, roles, overviewRoles, overlay, current, visible, commands: displayed?.commands, commandLayer: displayed?.layer, codeError: detail?.error, filament: view?.byFeature ? undefined : colour, error: found && "error" in found ? found.error : undefined, update };
}

function pathsThrough(moves: SliceLayer["moves"], progress: number) {
  let left = Math.floor(moves.reduce((sum, [, count]) => sum + count, 0) * progress / 100 + 1e-7);
  const visible = new Map<string, number>();
  for (const [role, count] of moves) {
    if (left <= 0) break;
    const shown = Math.min(count, left);
    visible.set(role, (visible.get(role) ?? 0) + shown);
    left -= shown;
  }
  return visible;
}

const features = new Map([
  ["Outer wall", "The outside of the print."],
  ["Inner wall", "Extra outlines inside the shell."],
  ["Overhang wall", "Edges that extend past the layer below."],
  ["Bottom surface", "The underside of the print."],
  ["Top surface", "The visible upper skin."],
  ["Sparse infill", "The open pattern inside the print."],
  ["Internal solid infill", "Dense fill inside the print."],
  ["Gap infill", "Fills narrow spaces between walls."],
  ["Bridge", "Strands stretched across a gap."],
  ["Internal Bridge", "Strands spanning a gap inside the print."],
  ["Support", "Removable material under overhangs."],
  ["Support interface", "Where supports meet the print."],
  ["Brim", "A rim that holds the print to the plate."],
  ["Skirt", "A loop that primes the nozzle."],
  ["Travel", "Nozzle movement without printing."],
  ["Extrusion", "Other moves that lay down filament."],
]);

function VisibleFeatures({ roles, filament, hidden, change }: {
  roles: string[]; filament: string | undefined; hidden: Set<string>; change: (next: Set<string>) => void;
}) {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" className="slice-features" aria-expanded={open} onClick={() => setOpen(!open)}>
      Visible features <Icon name={open ? "up" : "down"} size="small" />
    </button>
    {open && roles.map(role => <label key={role} className="switch slice-check">
      <input type="checkbox" aria-label={role} aria-description={features.get(role)} checked={!hidden.has(role)} onChange={(event) => {
        const next = new Set(hidden);
        if (event.target.checked) next.delete(role);
        else next.add(role);
        change(next);
      }} />
      <span>
        <span className="slice-swatch" style={{ backgroundColor: pathColour(role, filament) }} aria-hidden="true" />
        {role}
        {features.has(role) && <small className="hint">{features.get(role)}</small>}
      </span>
    </label>)}
  </>;
}

function PlateThumbnail({ job, number }: { job: string | undefined; number: number }) {
  const [failed, setFailed] = useState(false);
  if (!job || failed) return <span className="plate-placeholder">{job ? "No preview" : "Not sliced"}</span>;
  return <img alt={`Plate ${number} preview`} src={below("/api/printing?thumbnail=" + encodeURIComponent(job))} onError={() => setFailed(true)} />;
}

function ReviewPlates({ batch }: { batch: NonNullable<SliceSource["batch"]> }) {
  const { plates, selected, choose } = batch;
  const current = useRef<HTMLDivElement>(null);
  useEffect(() => {
    current.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [selected]);
  return <div className="card review-plates" role="group" aria-label="Build plates">
    {plates.map(({ name, warnings, job }, i) => {
      const number = i + 1;
      const title = `Plate ${number}`;
      const status = job ? "Sliced" : batch.readOnly ? "Not sliced" : "Slice this plate";
      return <div className="review-plate" key={job ?? number} ref={selected === number ? current : undefined}>
        <button type="button" aria-label={title} aria-description={name + " · " + status} data-hint={name + " · " + status}
          disabled={batch.readOnly && !job} aria-pressed={selected === number} onClick={() => { if (selected !== number) choose(number); }}>
          <PlateThumbnail job={job} number={number} />
          <span>{title}</span>
        </button>
        {warnings.length > 0 && <Pop label={title + " warnings"} anchor="toolbar" className="plate-warnings" listClass="plate-notices"
          button={<><Icon name="look" size="small" />{warnings.length} {warnings.length === 1 ? "warning" : "warnings"}</>}>
          {() => <><b>{title} · Slicer warnings</b>{warnings.map((warning, index) => <p key={index}>{warning}</p>)}</>}
        </Pop>}
      </div>;
    })}
  </div>;
}

interface Props {
  source: SliceSource;
  inspection: ReturnType<typeof useSliceInspection>;
  views: ReactNode;
  codeHost: HTMLElement | null;
  compact: boolean;
}

export function SlicePreview({ inspection, views, source, codeHost, compact }: Props) {
  const { view, error, roles, current, update } = inspection;
  const [expanded, setExpanded] = useState(false);
  const { batch, onExpired, onInspected } = source;
  useEffect(() => {
    if (view || error) onInspected?.(!!view?.layers.length && !inspection.expired);
  }, [view, error, inspection.expired, onInspected]);
  useEffect(() => {
    if (inspection.expired) onExpired?.();
  }, [inspection.expired, onExpired]);
  const tools = !compact || expanded;
  const move = (progress: number) => update({ progress });
  const pending = view && inspection.commandLayer !== view.layer;
  const ending = pending && view.progress === 100 ? view.endings?.[view.layer - 1] : undefined;
  const panel = view?.code && <GcodePanel layer={ending ? view.layer : inspection.commandLayer ?? view.layer}
    pending={!!pending} ending={ending} commands={inspection.commands} error={inspection.codeError} retry={inspection.retry}
    segment={Array.from(inspection.visible.values()).reduce((a, b) => a + b, 0)}
    move={move} close={() => update({ code: false })} />;
  return <>
    {codeHost && panel ? createPortal(panel, codeHost) : panel}
    {batch && batch.plates.length > 1 && <ReviewPlates batch={batch} />}
    <div className="slice-tools" role="toolbar" aria-label="Sliced preview">
      {view && current ? <>
        {inspection.codeError && !view.code && <p className="card hint" role="alert">{inspection.codeError} <button type="button" className="link" onClick={inspection.retry}>Try again</button></p>}
        {view.stride > 1 && !view.only && <p className="card hint sampled-preview" role="status" aria-label="Sampled preview">
          Showing every {view.stride} layers. Pause on a layer for full detail.
        </p>}
        {tools && <div className="card bar slice-actions">
          {views}
          <Pop button={<>Toolpaths <Icon name="down" size="small" /></>} className="text-button" label="Toolpaths" listClass="slice-options" anchor="toolbar">
            {() => <>
              <label className="switch slice-check"><input type="checkbox" checked={view.byFeature} onChange={(event) => update({ byFeature: event.target.checked })} /> Colour by feature</label>
              <label className="switch slice-check"><input type="checkbox" checked={view.only} onChange={(event) => update({ only: event.target.checked })} /> Show only this layer</label>
              <VisibleFeatures roles={roles} filament={inspection.filament} hidden={view.hidden} change={(hidden) => update({ hidden })} />
            </>}
          </Pop>
          <button type="button" className="text-button" aria-pressed={view.code} onClick={() => { setExpanded(false); update({ code: !view.code }); }}><Icon name="code" size="small" /> G-code</button>
        </div>}
        <div className="card slice-timeline">
          <span className="slice-readout"><b>Layer</b><output aria-hidden="true">{view.layer} / {view.layers.length}</output></span>
          <Slider min={1} max={view.layers.length} value={view.layer} aria-label="Layer"
            aria-valuetext={`${view.layer} of ${view.layers.length}, ${current.height} millimetres`}
            onChange={(event) => update({ layer: event.target.valueAsNumber, progress: 100 })}>
            <span className="timeline-ticks" aria-hidden="true" />
          </Slider>
          <span className="slice-height">{current.height} mm</span>
          {compact && <button type="button" className="text-button slice-more" aria-label="Layer tools"
            aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
            <Icon name={expanded ? "close" : "adjust"} />
          </button>}
        </div>
      </> : <div className="card bar slice-actions">
        {error ? <p role="alert">{error} {inspection.expired ? null : <button type="button" className="link" onClick={inspection.retry}>Try again</button>}</p> : <div className="loading-layers" role="status">
          <b>Loading layers…</b>
          <progress aria-label="Loading layers" />
        </div>}
      </div>}
    </div>
  </>;
}
