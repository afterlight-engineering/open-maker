import { useEffect, useRef, useState, type ReactNode } from "react";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { SizeSlider } from "../components/SizeSlider";

type AdvancedValue = number | string;
type BaseProcess = { layer_height: number; wall_loops: number; sparse_infill_density: number };
export type Process = BaseProcess & { overrides?: Record<string, AdvancedValue> };
export type Preset = { name: string; use: string; settings: Process; reason: string; supports?: boolean; brim?: boolean };

type AdvancedField = { key: string; label: string; group: string };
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

type Values = { process: Process; supports: boolean; brim: boolean };
interface Props {
  selected: Preset;
  suggestions: Preset[];
  process: Process;
  editable: boolean;
  options: ProcessOption[];
  busy: boolean;
  error: string;
  choose: (preset: Preset) => void;
  change: (settings: Process) => void;
  revision?: undefined | Values & {
    revise: (instruction: string) => Promise<boolean>;
    pending: boolean;
    problem: string;
    review: { previous: Values; undo: () => void } | undefined;
  };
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
    <Choice compact label={field.label} value={String(value ?? "")} choose={(next) => change(next || undefined)}
      options={[{ value: "", name: "Profile default" }, ...Object.entries(field.choices).map(([value, name]) => ({ value, name }))]} />
  </div>;
  return <label className="slice-advanced-field">
    <span>{field.label}</span>
    <span className="drop slice-option">
      <input type="number" aria-label={field.label} min={field.min} max={field.max} step={field.step} placeholder="Default"
        inputMode={field.step === 1 ? "numeric" : "decimal"} value={draft ?? value ?? ""}
        aria-invalid={problem ? true : undefined}
        onChange={(event) => {
          const input = event.target;
          setDraft(input.value);
          setProblem("");
          // An unfinished number still counts as a manual edit when AI advice arrives.
          change(!input.validity.valid ? value : input.value ? input.valueAsNumber : undefined);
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

// Show the changes we actually applied, even if the AI only explains one of them.
function SliceChanges({ revision, options }: { revision: NonNullable<Props["revision"]>; options: ProcessOption[] }) {
  if (!revision.review) return null;
  const { previous, undo } = revision.review;
  const changes: [string, string, string][] = [];
  function compare(label: string, before: string, after: string) {
    if (before !== after) changes.push([label, before, after]);
  }
  for (const { label, key, unit } of basic) {
    compare(label, `${previous.process[key]} ${unit}`, `${revision.process[key]} ${unit}`);
  }
  for (const key of ["supports", "brim"] as const) {
    compare(key === "supports" ? "Supports" : "Brim", previous[key] ? "On" : "Off", revision[key] ? "On" : "Off");
  }
  for (const field of options) {
    const display = (values: Values) => {
      const value = values.process.overrides?.[field.key];
      if (value === undefined) return "Profile default";
      return "choices" in field ? field.choices[value] ?? String(value) : `${value} ${field.unit}`;
    };
    compare(field.label, display(previous), display(revision));
  }
  return <div className="slice-changes">
    <details>
      <summary>{changes.length === 1 ? "1 change" : `${changes.length} changes`}</summary>
      <dl>
        {changes.map(([label, before, after]) => <div key={label}>
          <dt>{label}</dt><dd>{before} → <b>{after}</b></dd>
        </div>)}
      </dl>
    </details>
    <button type="button" className="link" onClick={undo}>Undo</button>
  </div>;
}

function SliceRequest({ revise, pending, problem }: NonNullable<Props["revision"]>) {
  const [text, setText] = useState("");
  const submit = async () => {
    if (await revise(text.trim())) setText("");
  };
  return <div className="slice-request">
    <small>Ask your AI for a preset using this goal and your print setup.</small>
    <div className="drop">
      <input aria-label="Print goal" placeholder="What will you use it for?" maxLength={500}
        value={text} readOnly={pending} onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
          event.preventDefault();
          void submit();
        }} />
      <button type="button" aria-label="Recommend a preset" disabled={pending || !text.trim()} onClick={submit}><Icon name="send" /></button>
    </div>
    {pending && <p className="hint" role="status">Choosing a preset…</p>}
    {problem && <p className="hint" role="status">{problem}</p>}
  </div>;
}

export function SliceSettings({ selected, suggestions, process, editable, options, busy, error, choose, change, revision, children }: Props) {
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
    {busy ? <p className="hint" role="status">Choosing settings for this design…</p> : presets.length === 1 ? (
      <p className="hint"><button type="button" className="link" aria-description="Restore these settings"
        data-hint="Restore these settings" onClick={() => choose(selected)}>{selected.name}</button> · <span>{selected.reason}</span></p>
    ) : <div className="slice-presets" role="group" aria-label={editable ? "Suggested presets" : "Print presets"}>
      {presets.map((preset) => <button key={preset.name} type="button" aria-pressed={preset === selected} onClick={() => choose(preset)}>{preset.name}</button>)}
    </div>}
    {error ? <p className="hint" role="status">{error}</p> : null}
    {editable ? <>
      {presets.length > 1 ? <p className="hint">{selected.reason}</p> : null}
      <div className="sizes slice-sizes">
        {basic.filter(({ key }) => options.some((field) => field.key === key)).map(({ key, label, unit, ...range }) => {
          const update = (value: number) => change({ ...process, [key]: value });
          return <SizeSlider key={key} label={label} unit={unit} size={{ ...range, value: selected.settings[key] }}
            value={process[key]} onMove={update} onDone={update} />;
        })}
      </div>
    </> : <p className="hint">Your slicer sets the layer height, walls and infill. Edit the preset there to change them.</p>}
    {children}
    {recommended.length ? <div className="slice-advanced-fields" role="group" aria-label="Recommended settings">{recommended.map(advanced)}</div> : null}
    {editable && revision && <>
      <SliceRequest {...revision} />
      <SliceChanges revision={revision} options={options} />
    </>}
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
