import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { GcodePanel, PathSlider, type Command, type Ending } from "./GcodePanel";
import { ask } from "../api/client";
import { Icon } from "../components/Icon";
import { Pop } from "../components/Pop";
import { Slider } from "../components/Slider";
import { said } from "../state";
import { pathColour, type SliceLayer } from "./SlicePaths";
import type { PlateOverview } from "./usePlates";
import "./slice-preview.css";

export interface SliceSource {
  job: string;
  arranged?: PlateOverview | undefined;
  nozzle?: number | undefined;
  colour?: string;
  plate: readonly number[];
  batch?: {
    id: string;
    plates: { name: string; warning: boolean; ready?: boolean; placements?: PlateOverview["placements"] | undefined }[];
    selected: number;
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

type Result = { job: string; view: SliceView } | { job: string; error: string };

// Keep one full-resolution layer alongside the sampled overview. While scrubbing,
// show indexed moves immediately and fetch full geometry only when it settles.
function useDetail(job: string | undefined, layer: number | undefined) {
  const [detail, setDetail] = useState<{ job: string; layer: number; data?: SliceLayer; commands?: Command[] | undefined; error?: string }>();
  const active = detail && detail.job === job && detail.layer === layer ? detail : undefined;
  const loaded = active?.data;
  useEffect(() => {
    if (!job || !layer || loaded) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void ask<{ layers: [SliceLayer]; commands?: Command[] }>(`/api/printing?preview=${encodeURIComponent(job)}&layer=${layer}`, undefined, controller.signal).then(
        ({ layers, commands }) => { if (!controller.signal.aborted) setDetail({ job, layer, commands, data: layers[0] }); },
        (error: unknown) => { if (!controller.signal.aborted) setDetail({ job, layer, error: said(error) }); },
      );
    }, 160);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [job, layer, loaded]);
  // Never show commands from another file while the selected layer loads.
  return { active, displayed: detail?.job === job && layer ? detail : undefined };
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
  useEffect(() => {
    if (!batch || result?.job !== job || !result || !("view" in result)) return;
    const { layer, progress, only, byFeature, hidden, code } = result.view;
    positions.current.set(result.job, { layer, progress, only, byFeature, hidden, code });
  }, [batch, job, result]);
  useEffect(() => {
    if (!job || job === loaded) return;
    const controller = new AbortController();
    void ask<{ layers: SliceLayer[]; endings?: Ending[]; stride?: number }>(`/api/printing?preview=${encodeURIComponent(job)}`, undefined, controller.signal).then(
      ({ layers, endings, stride = 1 }) => {
        if (!controller.signal.aborted) setResult({
          job, view: { layers, endings, stride, code: false, layer: layers.length, only: false, progress: 100, hidden: new Set(["Travel"]), byFeature: false, ...positions.current.get(job) },
        });
      },
      (error: unknown) => { if (!controller.signal.aborted) setResult({ job, error: said(error) }); },
    );
    return () => controller.abort();
  }, [job, loaded]);
  const found = result?.job === job ? result : undefined;
  const view = found && "view" in found ? found.view : undefined;
  // The overview includes every stride-th layer and always the top layer.
  const wanted = view && view.layer !== view.layers.length && view.layer % view.stride ? view.layer : undefined;
  const { active: detail, displayed } = useDetail(job, view?.code ? view.layer : wanted);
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
  return { view, roles, overviewRoles, overlay, current, visible, commands: displayed?.commands, commandLayer: displayed?.layer, codeError: detail?.error, filament: view?.byFeature ? undefined : colour, error: found && "error" in found ? found.error : undefined, update };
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

function PlateSwitch({ source }: { source: SliceSource }) {
  if (!source.batch) return null;
  const { plates, selected, choose } = source.batch;
  const [width, depth] = source.plate;
  return <Pop button={<>Plate {selected} <Icon name="down" size="small" /></>} label="Review plate"
    className="text-button" listClass="review-plates" anchor="toolbar">
    {(close) => plates.map(({ name, warning, ready, placements }, i) => {
      const number = i + 1;
      const status = ready === false ? "Slice this plate" : warning ? "Check warnings" : "Sliced";
      return <button key={number} type="button" aria-label={`Plate ${number}`} aria-description={`${name} · ${status}`}
        aria-pressed={selected === number} onClick={() => { close(); if (selected !== number) choose(number); }}>
        {placements && width && depth ? <svg aria-hidden="true" viewBox={`0 0 ${width} ${depth}`}>
          {placements.map(({ center: [x, y], size }, j) => size && <rect key={j} x={x - size[0] / 2} y={depth - y - size[1] / 2}
            width={size[0]} height={size[1]} rx={2} fill={source.colour || "white"} stroke="white" />)}
        </svg> : null}
        <span>Plate {number}<small>{name}</small></span>
        <small>{status}</small>
      </button>;
    })}
  </Pop>;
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
  const { batch } = source;
  const tools = !compact || expanded;
  const move = (progress: number) => update({ progress });
  const pending = view && inspection.commandLayer !== view.layer;
  const ending = pending && view.progress === 100 ? view.endings?.[view.layer - 1] : undefined;
  const panel = view?.code && <GcodePanel layer={ending ? view.layer : inspection.commandLayer ?? view.layer}
    pending={!!pending} ending={ending} commands={inspection.commands} error={inspection.codeError}
    segment={Array.from(inspection.visible.values()).reduce((a, b) => a + b, 0)}
    move={move} close={() => update({ code: false })} />;
  return <>
    {codeHost && panel ? createPortal(panel, codeHost) : panel}
    <div className="slice-tools" role="toolbar" aria-label="Sliced preview">
      {view && current ? <>
        {inspection.codeError && !view.code && <p className="card hint" role="alert">{inspection.codeError}</p>}
        {tools && <div className="card bar slice-actions">
          <PlateSwitch source={source} />
          {views}
          <Pop button={<>Toolpaths <Icon name="down" size="small" /></>} className="text-button" label="Toolpaths" listClass="slice-options" anchor="toolbar">
            {() => <>
              <label className="switch slice-check"><input type="checkbox" checked={view.byFeature} onChange={(event) => update({ byFeature: event.target.checked })} /> Colour by feature</label>
              <label className="switch slice-check"><input type="checkbox" checked={view.only} onChange={(event) => update({ only: event.target.checked })} /> Show only this layer</label>
              {!view.code && <PathSlider progress={view.progress} move={move} />}
              {view.stride > 1 && <p className="hint">The overview samples every {view.stride} layers. Pause on a layer to see its full path.</p>}
              <p className="hint slice-legend">Show or hide paths in the preview. Travel is a move without printing.</p>
              {roles.map((role) => <label key={role} className="switch slice-check">
                <input type="checkbox" checked={!view.hidden.has(role)} onChange={(event) => {
                  const hidden = new Set(view.hidden);
                  if (event.target.checked) hidden.delete(role);
                  else hidden.add(role);
                  update({ hidden });
                }} />
                <span><span className="slice-swatch" style={{ backgroundColor: pathColour(role, inspection.filament) }} aria-hidden="true" />{role}</span>
              </label>)}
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
            {batch && !expanded && <span>Plate {batch.selected}</span>}<Icon name={expanded ? "close" : "adjust"} />
          </button>}
        </div>
      </> : <div className="card bar slice-actions">
        <PlateSwitch source={source} />
        {error ? <p role="alert">{error}</p> : <div className="loading-layers" role="status">
          <b>Loading layers…</b>
          <progress aria-label="Loading layers" />
        </div>}
      </div>}
    </div>
  </>;
}
