import { useEffect, useRef, useState, type ReactNode } from "react";
import { first, Floating, usePressElsewhere } from "../bring/Floating";
import { keys } from "../bring/context";
import { aboveOrBelow } from "../bring/place";
import { useEscape } from "../lib/keyboard";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { SizeSlider } from "../components/SizeSlider";
import type { PlateOverview } from "./usePlates";
import "./plate-editor.css";

function PartActions({ overview, title, children, views }: { overview: PlateOverview; title: string; children: ReactNode; views: ReactNode }) {
  const { edit, placements, count } = overview;
  const { menu, index, pick, actOnSelection, loading, remove, empty, selection, clear } = edit!;
  const focused = selection.length > 0;
  const full = placements.length + Math.max(1, selection.length) > 64;
  const name = empty ? `Duplicate on plate ${count}` : "Duplicate";
  const remaining = placements.filter((_, i) => !selection.includes(i));
  const canDelete = selection.every(i => remaining.some(part => part.name === placements[i]!.name));
  const canMove = (empty || count < 64) && selection.some(i => remaining.some(part => part.plate === placements[i]!.plate));
  const list = useRef<HTMLDivElement>(null);
  const scope = useRef<HTMLButtonElement>(null);
  const close = () => pick(index);
  useEscape(menu ? close : () => clear?.(), !!menu || !!focused);
  usePressElsewhere(!!menu, [list, scope], close);
  useEffect(() => {
    if (menu) first(list.current);
  }, [menu]);
  useEffect(() => {
    if (loading) return;
    function shortcut(event: KeyboardEvent) {
      if (event.defaultPrevented || event.repeat || event.isComposing || event.altKey || event.shiftKey) return;
      const modifier = event.ctrlKey || event.metaKey;
      const copy = modifier && event.key.toLowerCase() === "c" && !full;
      const deleting = !modifier && focused && canDelete && (event.key === "Delete" || event.key === "Backspace");
      if (!copy && !deleting) return;
      if (scope.current?.closest("[inert]") || document.querySelector("dialog[open]") || !window.getSelection()?.isCollapsed) return;
      if (event.target instanceof Element && event.target.closest("textarea,input,select,[contenteditable],[role=textbox]")) return;
      event.preventDefault();
      if (deleting) remove();
      else actOnSelection("duplicate");
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, [actOnSelection, loading, full, remove, focused, canDelete]);

  const actions = [
    { label: name, short: "Duplicate", disabled: full, run: () => actOnSelection("duplicate"), key: keys("C") },
    { label: "Centre on plate", short: "Centre", run: () => actOnSelection("centre") },
    { label: empty ? `Move to plate ${count}` : "Move to new plate", short: empty ? `To plate ${count}` : "New plate", disabled: !canMove, run: () => actOnSelection("move") },
    { label: selection.length > 1 ? "Delete copies" : "Delete copy", short: "Delete", disabled: !canDelete, run: remove, key: "⌫" },
  ];
  const buttons = (inMenu: boolean) => actions.map(({ label, short, disabled, run, key }) =>
    <button type="button" key={short} aria-label={label} disabled={loading || disabled} onClick={run}
      className={inMenu ? undefined : "text-button"} role={inMenu ? "menuitem" : undefined}
      data-hint={disabled && run === remove ? "Keep one of each design part" : inMenu ? undefined : label}>
      {inMenu && key ? <><b>{label}</b><kbd>{key}</kbd></> : inMenu ? label : short}
    </button>);
  return <>
    {focused && !menu && <div className="card bar selection-actions" role="toolbar" aria-label="Selected objects">{buttons(false)}</div>}
    <div className="card bar plate-controls" role="toolbar" aria-label="Build plates">
      {views}
      <button hidden={!focused} className="text-button plate-selection" type="button" ref={scope} aria-haspopup="menu" aria-expanded={!!menu}
        disabled={loading} onClick={(event) => {
          const box = event.currentTarget.getBoundingClientRect();
          pick(index, menu ? undefined : { x: box.left, y: box.top });
        }}>
        <span>{selection.length > 1 ? `${selection.length} selected` : title}</span><Icon name="up" size="small" />
      </button>
      {children}
    </div>
    {menu && <Floating list={list} label="Object actions" of="part"
      where={(size, viewport) => aboveOrBelow({ left: menu.x, right: menu.x, top: menu.y, bottom: menu.y }, size, viewport, "below")}
      onKeyDown={(event) => { if (event.key === "Tab") close(); }}>
      {buttons(true)}
    </Floating>}
  </>;
}

export function PlateEditor({ overview, views }: { overview: PlateOverview; views: ReactNode }) {
  const { edit, placements: items, count: beds } = overview;
  const [open, setOpen] = useState(false);
  useEscape(() => setOpen(false), open);
  const item = edit && items[edit.index];
  if (!edit || !item?.size || overview.locked) return <div className="card bar" role="toolbar" aria-label="Build plates">{views}</div>;
  const { index, loading: disabled, changed, empty, error, applyAction } = edit;
  const multiple = edit.selection.length > 1;
  const copies = items.filter((one) => one.name === item.name).length;
  const alone = items.filter((one) => one.plate === item.plate).length === 1;
  const seen = new Map<string, number>();
  const destinations = empty && alone ? beds - 1 : beds;
  const options = items.map((part, i) => {
    const ordinal = (seen.get(part.name) ?? 0) + 1;
    seen.set(part.name, ordinal);
    const name = ordinal === 1 ? part.name : `${part.name} · Copy ${ordinal}`;
    return { name, value: String(i), note: `Plate ${part.plate}` };
  });
  return <div className="plate-editor">
    {error && <p className="card plate-error" role="alert">{error}</p>}
    {open && !multiple && <section className="card plate-position" aria-label="Object position">
      {items.length > 1 && <Choice label="Object" options={options} value={String(index)} choose={(id) => edit.pick(Number(id))} disabled={disabled} />}
      <div className="sizes slice-sizes">
        {([0, 1] as const).map((axis) => {
          const side = overview.size[axis];
          const inset = Math.ceil(item.size![axis] * 5) / 10;
          return <SizeSlider key={axis} label={axis ? "Y position" : "X position"} unit="mm" disabled={disabled}
            size={{ value: side / 2, min: inset, max: Math.max(inset, side - inset), step: 0.1 }}
            value={item.center[axis]} onMove={(value) => edit.slide(axis, value)}
            onDone={(value) => applyAction(axis ? { action: "move", y: value } : { action: "move", x: value })} />;
        })}
      </div>
      {destinations > 1 &&
        <Choice label="Move to plate" options={Array.from({ length: destinations }, (_, i) => ({ name: `Plate ${i + 1}`, value: String(i + 1) }))}
          value={String(item.plate)} disabled={disabled} choose={(id) => applyAction({ action: "move", plate: Number(id) })} />}
      {(changed || empty) && <div className="print-setup-summary">
        <button type="button" className="link" disabled={disabled} onClick={edit.reset}>Reset arrangement</button>
        {copies > 1 && <button type="button" className="link" disabled={disabled} onClick={edit.remove}>Remove copy</button>}
      </div>}
    </section>}
    <PartActions overview={overview} title={options[index]!.name} views={views}>
      <button type="button" className="text-button with-sign" disabled={multiple} aria-expanded={open && !multiple} onClick={() => setOpen(!open)}>
        <Icon name="adjust" size="small" /> Position
      </button>
      <button type="button" className="text-button" onClick={edit.arrange} disabled={disabled}
        data-hint="Centre and space the parts on each plate">Arrange</button>
      {!empty && <button type="button" className="text-button with-sign" disabled={disabled || beds >= 64} onClick={() => applyAction({ action: "add" })}>
        <Icon name="plus" size="small" /> Add plate
      </button>}
    </PartActions>
  </div>;
}
