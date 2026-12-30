import { memo, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { Panel } from "../components/Panel";
import { Sign } from "../shell/signs";
import { deviceTitle, type PrintDevice } from "./devices";
import type { Catalogues } from "./usePrinterChoices";
import { PrinterPicture } from "./PrinterPicture";
import "./printer-picker.css";

const Thumbnail = memo(PrinterPicture);

interface Props {
  list: PrintDevice[];
  catalog?: Catalogues;
  value: string;
  choose: (id: string) => void;
  disabled: boolean;
}

function describe(device: PrintDevice) {
  const { id, model, preview, kind } = device;
  const name = device.name || deviceTitle(id);
  const size = preview?.size.length ? `${preview.size.join(" × ")} mm` : "";
  const status = device.unavailable ? device.reason ?? "Unsupported setup" : kind === "resin" ? "Resin" : "";
  const bed = device.bed === "round" ? "Round bed · safe square" : device.bed === "polygon" ? "Polygonal bed · safe square" : "";
  const summary = [model !== name && model, status, bed].filter(Boolean).join(" · ");
  return { device, name, size, summary, detail: [summary, size].filter(Boolean).join(" · ") };
}

export function PrinterPicker({ catalog, list, value, choose, disabled }: Props) {
  const [open, setOpen] = useState(false);
  // Saving a new build plate can briefly disable the trigger while Panel restores focus.
  const opener = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (open || disabled) return;
    if (document.activeElement === document.body) opener.current?.focus({ preventScroll: true });
    opener.current = null;
  }, [open, disabled]);
  const selected = list.find((one) => one.id === value);
  const current = selected && describe(selected);
  const close = () => { catalog?.browse(""); setOpen(false); };
  return <div className="choice-field">
    <button type="button" className="drop labelled printer-choice" aria-label="Printer" aria-haspopup="dialog" aria-expanded={open}
      aria-description={current && [current.name, current.summary].filter(Boolean).join(" · ")} disabled={disabled}
      onClick={(event) => { opener.current = event.currentTarget; setOpen(true); }}>
      {selected ? <PrinterPicture device={selected} /> : <Icon name="use" />}
      <span><small>Printer</small><b>{current?.name ?? "Choose one"}</b>{current?.summary ? <small>{current.summary}</small> : null}</span>
      <Icon name="fold" size="small" />
    </button>
    {open && createPortal(<Printers catalog={catalog} list={catalog?.rows ?? list} value={value} onClose={close} choose={(id) => {
      if (value !== id || catalog?.viewed !== catalog?.active) choose(id);
      close();
    }} />, document.body)}
  </div>;
}

function Printers({ catalog, list, value, choose, onClose }: Omit<Props, "disabled"> & { onClose: () => void }) {
  const [maker, setMaker] = useState("");
  const [query, setQuery] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const cards = useRef<HTMLDivElement>(null);
  const match = query.trim().toLowerCase();
  const makers = [...new Set(list.flatMap((device) => device.maker ? [device.maker] : []))].sort((a, b) => a.localeCompare(b));
  const groups = new Map<string, ReturnType<typeof describe>[]>();
  for (const device of list) {
    if (maker && maker !== device.maker) continue;
    const card = describe(device);
    if (!`${card.name} ${card.detail} ${device.maker ?? ""}`.toLowerCase().includes(match)) continue;
    const title = device.maker || "Other printers";
    if (!groups.has(title)) groups.set(title, []);
    groups.get(title)!.push(card);
  }
  const resetScroll = () => { if (cards.current) cards.current.scrollTop = 0; };

  useEffect(() => {
    // Keep the phone keyboard out of the way until someone actually starts a search.
    if (!window.matchMedia("(pointer: coarse)").matches) search.current?.focus();
    cards.current?.querySelector("[aria-pressed=true]")?.scrollIntoView?.({ block: "nearest" });
  }, []);

  const navigate = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Tab") {
      const stops = event.currentTarget.querySelectorAll<HTMLElement>("input, button:enabled");
      const first = stops[0], last = stops[stops.length - 1];
      if (event.target !== (event.shiftKey ? first : last)) return;
      event.preventDefault();
      (event.shiftKey ? last : first)?.focus();
    } else if (event.key === "ArrowDown" && event.target === search.current) {
      event.preventDefault();
      cards.current?.querySelector<HTMLButtonElement>("button:enabled")?.focus();
    } else if (cards.current && event.target instanceof HTMLButtonElement && cards.current.contains(event.target)) {
      const buttons = [...cards.current.querySelectorAll<HTMLButtonElement>("button:enabled")];
      const at = buttons.indexOf(event.target);
      // The last row of a maker may be short. Keep the column when crossing a heading.
      const target = event.target;
      const row = (button: HTMLButtonElement) => buttons.filter((other) =>
        other.parentElement === button.parentElement && other.offsetTop === button.offsetTop);
      const vertical = (down: boolean) => {
        const here = row(target);
        const neighbour = down ? at + here.length - here.indexOf(target) : at - here.indexOf(target) - 1;
        if (!buttons[neighbour]) return neighbour;
        const there = row(buttons[neighbour]);
        return buttons.indexOf(there[Math.min(here.indexOf(target), there.length - 1)]!);
      };
      const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1
        : event.key === "ArrowLeft" ? at - 1 : event.key === "ArrowRight" ? at + 1
        : event.key === "ArrowUp" ? vertical(false) : event.key === "ArrowDown" ? vertical(true) : null;
      if (next === null) return;
      event.preventDefault();
      if (next < 0) search.current?.focus();
      else buttons[next]?.focus();
    }
  };
  const section = ([title, printers]: [string, ReturnType<typeof describe>[]]) => (
    <section key={title}>
      <h3>{title}</h3>
      <div className="printer-grid">
        {printers.map(({ device, name, size, summary, detail }) => (
          <button key={device.id} type="button" aria-label={name} aria-description={detail || undefined}
            disabled={device.unavailable} aria-pressed={device.id === value && !device.unavailable} onClick={() => choose(device.id)}>
            <Thumbnail device={device} />
            <b>{name}</b>
            {summary ? <small>{summary}</small> : null}
            {size ? <small>{size}</small> : null}
            {device.id === value && !device.unavailable ? <Icon name="good" size="small" /> : null}
          </button>
        ))}
      </div>
    </section>
  );

  return <div className="printer-picker" onKeyDown={navigate}>
    <Panel title="Choose a printer" wide onClose={onClose}>
      {catalog && catalog.names.length > 1 ? <div className="printer-catalogues">
        <div className="choice" role="group" aria-label="Printer catalogue">
          {catalog.names.map((name) => <button type="button" key={name} aria-label={`Browse ${name}`}
            aria-pressed={catalog.viewed === name} onClick={() => { catalog.browse(name); setMaker(""); resetScroll(); }}>{name}</button>)}
        </div>
        {catalog.active !== catalog.viewed ? <small>Choosing a model switches this design to {catalog.viewed}.</small> : null}
      </div> : null}
      <div className="printer-filters">
        <label className="search"><Sign name="search" /><input ref={search} type="search" aria-label="Search printers" placeholder="Search printers"
          value={query} onChange={(event) => { setQuery(event.target.value); resetScroll(); }} /></label>
        {makers.length > 1 ? <Choice compact label="Manufacturer" value={maker} choose={(name) => { setMaker(name); resetScroll(); }}
          options={[{ name: "All manufacturers", value: "" }, ...makers.map((name) => ({ name, value: name }))]} /> : null}
      </div>
      <div ref={cards} className="printer-results" role="group" aria-label="Printer">
        {Array.from(groups, section)}
        {catalog?.loading ? <p className="hint" role="status">Loading printers…</p>
          : catalog?.problem ? <p role="alert">{catalog.problem}</p>
          : !groups.size ? <p className="hint" role="status">No printers found. Try another name or model.</p> : null}
      </div>
    </Panel>
  </div>;
}
