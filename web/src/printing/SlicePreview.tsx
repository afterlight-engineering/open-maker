import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { GcodePanel, PathSlider, type Command } from "./GcodePanel";
import { ask } from "../api/client";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { Pop } from "../components/Pop";
import { Slider } from "../components/Slider";
import { said } from "../state";
import { pathColour, type SliceLayer } from "./SlicePaths";
import "./slice-preview.css";

export interface SliceSource {
  job: string;
  nozzle?: number | undefined;
  colour?: string;
  plate: readonly number[];
  batch?: {
    id: string;
    plates: { name: string; warning: boolean }[];
    selected: number;
    choose: (plate: number) => void;
  } | undefined;
}

interface SliceView {
  code: boolean;
  layers: SliceLayer[];
  stride: number;
  layer: number;
  only: boolean;
  progress: number;
  hidden: Set<string>;
  byFeature: boolean;
}

type Result = { job: string; view: SliceView } | { job: string; error: string };

// Keep one full-resolution layer alongside the sampled overview. While scrubbing,
// read only the layer where the slider comes to rest.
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
  return active;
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
    void ask<{ layers: SliceLayer[]; stride?: number }>(`/api/printing?preview=${encodeURIComponent(job)}`, undefined, controller.signal).then(
      ({ layers, stride = 1 }) => {
        if (!controller.signal.aborted) setResult({
          job, view: { layers, stride, code: false, layer: layers.length, only: false, progress: 100, hidden: new Set(["Travel"]), byFeature: false, ...positions.current.get(job) },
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
  const detail = useDetail(job, view?.code ? view.layer : wanted);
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
  return { view, roles, overviewRoles, overlay, current, visible, commands: detail?.commands, codeError: detail?.error, filament: view?.byFeature ? undefined : colour, error: found && "error" in found ? found.error : undefined, update };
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

function PlateSwitch({ batch }: { batch: NonNullable<SliceSource["batch"]> }) {
  const { plates, selected, choose } = batch;
  const options = plates.map(({ name, warning }, i) => ({
    value: String(i + 1), name: `Plate ${i + 1}`, note: warning ? name + " · Check warnings" : name, warning,
  }));
  if (plates.length > 3) return <Choice label="Review plate" options={options} value={String(selected)} choose={(value) => choose(Number(value))} />;
  return <div className="slice-presets plate-switch" role="group" aria-label="Review plate">
    {options.map(({ name, note, warning }, i) => <button type="button" key={name} aria-pressed={selected === i + 1}
      aria-description={note} data-hint={note} onClick={() => choose(i + 1)}>
      {name}{warning && <i aria-hidden="true" />}
    </button>)}
  </div>;
}

interface Props {
  batch?: SliceSource["batch"];
  inspection: ReturnType<typeof useSliceInspection>;
  views: ReactNode;
  codeHost: HTMLElement | null;
}

export function SlicePreview({ inspection, views, batch, codeHost }: Props) {
  const { view, error, roles, current, update } = inspection;
  const move = (progress: number) => update({ progress });
  const panel = view?.code && <GcodePanel layer={view.layer} commands={inspection.commands} error={inspection.codeError}
    segment={Array.from(inspection.visible.values()).reduce((a, b) => a + b, 0)}
    progress={view.progress} move={move} close={() => update({ code: false })} />;
  return <>
    {codeHost && panel ? createPortal(panel, codeHost) : panel}
    <div className="card bar slice-tools" role="toolbar" aria-label="Sliced preview">
      {batch && <div className="slice-beds"><PlateSwitch batch={batch} /></div>}
      {view && current ? <>
        <label className="slice-layer">
          <span className="slice-readout"><b>Layer</b>
            <output aria-hidden="true">{view.layer} / {view.layers.length} <span>· {current.height} mm</span></output>
          </span>
          <Slider min={1} max={view.layers.length} value={view.layer} aria-label="Layer"
            aria-valuetext={`${view.layer} of ${view.layers.length}, ${current.height} millimetres`}
            onChange={(event) => update({ layer: event.target.valueAsNumber, progress: 100 })} />
        </label>
        {inspection.codeError && !view.code && <p className="hint" role="alert">{inspection.codeError}</p>}
        <div className="slice-actions">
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
          <button type="button" className="text-button" aria-pressed={view.code} onClick={() => update({ code: !view.code })}><Icon name="code" size="small" /> G-code</button>
        </div>
      </> : <div className="slice-actions">
        <p role={error ? "alert" : "status"}>{error || "Reading the sliced file…"}</p>
      </div>}
    </div>
  </>;
}
