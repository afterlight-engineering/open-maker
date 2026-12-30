import { useEffect, useRef, useState, type ReactNode } from "react";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { SizeSlider } from "../components/SizeSlider";

type AdvancedValue = number | string;
type BaseProcess = { layer_height: number; wall_loops: number; sparse_infill_density: number };
export type Process = BaseProcess & { overrides?: Record<string, AdvancedValue> };
export type Preset = { name: string; use: string; settings: Process; reason: string; supports?: boolean; brim?: boolean };

type AdvancedField = { inherited?: AdvancedValue | undefined; key: string; label: string; group: string };
export type ProcessOption = AdvancedField & (
  { choices: Record<string, string> } | { min: number; max: number; step: number; unit: string }
);

export const standard: Preset[] = [
  { name: "Fine detail", use: "looks", settings: { layer_height: 0.12, wall_loops: 2, sparse_infill_density: 15 }, reason: "Thinner layers for small features and smoother surfaces." },
  { name: "Balanced", use: "every_day", settings: { layer_height: 0.2, wall_loops: 2, sparse_infill_density: 15 }, reason: "A starting point for everyday parts." },
  { name: "Reinforced", use: "strong", settings: { layer_height: 0.2, wall_loops: 4, sparse_infill_density: 40 }, reason: "Extra walls and infill for parts that take more load." },
];

const basic = [
  { key: "layer_height", label: "Layer height", unit: "mm", min: 0.08, max: 0.28, step: 0.01 },
  { key: "wall_loops", label: "Walls", unit: "", min: 1, max: 8, step: 1 },
  { key: "sparse_infill_density", label: "Infill", unit: "%", min: 0, max: 100, step: 1 },
] as const;

interface Props {
  selected: Preset;
  suggestions: Preset[];
  process: Process;
  editable: boolean;
  options: ProcessOption[];
  choose: (preset: Preset) => void;
  change: (settings: Process) => void;
  children: ReactNode;
}

function AdvancedControl({ field, value, change }: {
  field: ProcessOption;
  value: AdvancedValue | undefined;
  change: (value: AdvancedValue | undefined) => void;
}) {
  const [draft, setDraft] = useState<string>();
  const [problem, setProblem] = useState("");
  if ("choices" in field) return <div className="slice-advanced-field">
    <span>{field.label}</span>
    <Choice compact label={field.label} value={String(value ?? field.inherited ?? "")} choose={(next) => change(next === field.inherited ? undefined : next || undefined)}
      options={[...(field.inherited === undefined ? [{ value: "", name: "Set by slicer" }] : []),
        ...Object.entries(field.choices).map(([value, name]) => ({ value, name, note: value === field.inherited ? "From profile" : "" }))]} />
  </div>;
  return <label className="slice-advanced-field">
    <span>{field.label}</span>
    <span className="drop slice-option">
      <input type="number" aria-label={field.label} min={field.min} max={field.max} step={field.step} placeholder={field.inherited === undefined ? "Set by slicer" : String(field.inherited)}
        inputMode={field.step === 1 ? "numeric" : "decimal"} value={draft ?? value ?? field.inherited ?? ""}
        aria-invalid={problem ? true : undefined}
        onChange={(event) => {
          const input = event.target;
          setDraft(input.value);
          setProblem("");
          change(!input.validity.valid ? value : input.value && input.valueAsNumber !== field.inherited ? input.valueAsNumber : undefined);
        }}
        onBlur={({ currentTarget }) => {
          if (currentTarget.validity.valid) setDraft(undefined);
          else setProblem(currentTarget.validationMessage);
        }}
        onKeyDown={(event) => {
          if (event.key !== "Enter") return;
          event.preventDefault();
          if (event.currentTarget.reportValidity()) event.currentTarget.blur();
        }}
        onInvalid={({ currentTarget }) => setProblem(currentTarget.validationMessage)} />
      {field.unit && <span>{field.unit}</span>}
    </span>
    {problem ? <small className="red" role="alert">{problem}</small> : null}
  </label>;
}

export function SliceSettings({ selected, suggestions, process, editable, options, choose, change, children }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, []);
  const byName = new Map(suggestions.map((one) => [one.name, one]));
  byName.set(selected.name, selected);
  const presets = editable ? Array.from(byName.values()) : standard;
  const groups = new Map<string, ProcessOption[]>();
  const recommended: ProcessOption[] = [];
  for (const field of editable ? options : []) {
    if (basic.some(({ key }) => key === field.key)) continue;
    if (selected.settings.overrides?.[field.key] !== undefined) recommended.push(field);
    else groups.set(field.group, [...(groups.get(field.group) ?? []), field]);
  }
  const advanced = (field: ProcessOption) => {
    const update = (value: AdvancedValue | undefined) => {
      const overrides = { ...process.overrides };
      if (value === undefined) delete overrides[field.key];
      else overrides[field.key] = value;
      change({ ...process, overrides });
    };
    const value = process.overrides?.[field.key];
    const initial = selected.settings.overrides?.[field.key];
    if ("step" in field && typeof value === "number" && typeof initial === "number") {
      return <div className="sizes slice-sizes" key={field.key}>
        <SizeSlider label={field.label} unit={field.unit} size={{ ...field, value: initial }}
          value={value} onMove={update} onDone={update} />
      </div>;
    }
    return <AdvancedControl key={field.key} field={field} value={value} change={update} />;
  };

  return <section className="slice-settings" aria-label="Slice settings">
    <h3 tabIndex={-1} ref={heading}>Slice settings</h3>
    {presets.length === 1 ? (
      <p className="hint"><button type="button" className="link" aria-description="Restore these settings"
        data-hint="Restore these settings" onClick={() => choose(selected)}>{selected.name}</button> · <span>{selected.reason}</span></p>
    ) : <div className="slice-presets" role="group" aria-label={editable ? "Suggested presets" : "Print presets"}>
      {presets.map((preset) => <button key={preset.name} type="button" aria-pressed={preset.name === selected.name} onClick={() => choose(preset)}>{preset.name}</button>)}
    </div>}
    {editable ? <>
      {presets.length > 1 ? <p className="hint">{selected.reason}</p> : null}
      <div className="sizes slice-sizes">
        {basic.filter(({ key }) => options.some((field) => field.key === key)).map(({ key, label, unit, ...range }) => {
          const update = (value: number) => change({ ...process, [key]: value });
          const field = options.find((one) => one.key === key);
          const bounds = field && "min" in field ? field : range;
          return <SizeSlider key={key} label={label} unit={unit} size={{ ...bounds, value: selected.settings[key] }}
            value={process[key]} onMove={update} onDone={update} />;
        })}
      </div>
    </> : <p className="hint">Your slicer sets the layer height, walls and infill. Edit the preset there to change them.</p>}
    {children}
    {recommended.length ? <div className="slice-advanced-fields" role="group" aria-label="Recommended settings">{recommended.map(advanced)}</div> : null}
    {groups.size ? <details className="slice-advanced" onInvalid={(event) => { event.currentTarget.open = true; }}>
      <summary>More settings <Icon name="down" size="small" /></summary>
      <div className="slice-advanced-fields">
        {[...groups].map(([group, fields]) => <fieldset key={group}>
          <legend>{group}</legend>
          {fields.map(advanced)}
        </fieldset>)}
      </div>
    </details> : null}
  </section>;
}
