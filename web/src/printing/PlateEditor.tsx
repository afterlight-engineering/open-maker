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

function PartActions({ overview, title }: { overview: PlateOverview; title: string }) {
  const { edit, placements, count, size } = overview;
  const { menu, index, pick, applyAction, loading, remove, empty, focused, clear } = edit!;
  const item = placements[index]!;
  const full = placements.length >= 64;
  const name = empty ? `Duplicate on plate ${count}` : "Duplicate";
  const canDelete = placements.some((part, i) => i !== index && part.name === item.name);
  const canMove = placements.some((part, i) => i !== index && part.plate === item.plate) && (empty || count < 64);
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
      else applyAction({ action: "duplicate" });
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, [applyAction, loading, full, remove, focused, canDelete]);

  return <>
    <button hidden={!focused} className="text-button plate-selection" type="button" ref={scope} aria-haspopup="menu" aria-expanded={!!menu}
      disabled={loading} onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        pick(index, menu ? undefined : { x: box.left, y: box.top });
      }}>
      <span>{title}</span><Icon name="up" size="small" />
    </button>
    {menu && <Floating list={list} label="Object actions" of="part"
      where={(size, viewport) => aboveOrBelow({ left: menu.x, right: menu.x, top: menu.y, bottom: menu.y }, size, viewport, "below")}
      onKeyDown={(event) => { if (event.key === "Tab") close(); }}>
      <button type="button" role="menuitem" disabled={loading || full} aria-label={name}
        onClick={() => applyAction({ action: "duplicate" })}>
        <b>{name}</b><kbd>{keys("C")}</kbd>
      </button>
      <button type="button" role="menuitem" disabled={loading} onClick={() => applyAction({ action: "move", x: size[0] / 2, y: size[1] / 2 })}>
        Centre on plate
      </button>
      <button type="button" role="menuitem" disabled={loading || !canMove} onClick={() => applyAction({ action: "move", plate: empty ? count : count + 1 })}>
        {empty ? `Move to plate ${count}` : "Move to new plate"}
      </button>
      <button type="button" role="menuitem" disabled={loading || !canDelete} onClick={remove} aria-label="Delete copy"
        data-hint={!canDelete ? "Keep one of each design part" : undefined}>
        <b>Delete copy</b><kbd>⌫</kbd>
      </button>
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
    {open && <section className="card plate-position" aria-label="Object position">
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
    <div className="card bar plate-controls" role="toolbar" aria-label="Build plates">
      {views}
      <PartActions overview={overview} title={options[index]!.name} />
      <button type="button" className="text-button with-sign" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="adjust" size="small" /> Position
      </button>
      <button type="button" className="text-button" onClick={edit.arrange} disabled={disabled}
        data-hint="Centre and space the parts on each plate">Arrange</button>
      {!empty && <button type="button" className="text-button with-sign" disabled={disabled || beds >= 64} onClick={() => applyAction({ action: "add" })}>
        <Icon name="plus" size="small" /> Add plate
      </button>}
    </div>
  </div>;
}
