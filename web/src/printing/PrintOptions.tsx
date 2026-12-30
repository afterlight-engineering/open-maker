import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { COLOURS } from "../lib/colours";
import type { PrintDevice } from "./devices";
import type { Catalogues } from "./usePrinterChoices";
import { PrinterPicker } from "./PrinterPicker";
import "./print-options.css";

export function Device({ name, catalog, list, value, choose, refresh, disabled = false }: {
  name: "Printer" | "Slicer";
  list: PrintDevice[];
  catalog?: Catalogues;
  value: string;
  choose: (id: string) => void;
  refresh?: () => void;
  disabled?: boolean;
}) {
  return (
    <div className="print-device">
      {name === "Printer"
        ? <PrinterPicker catalog={catalog} list={list} value={value} choose={choose} disabled={disabled} />
        : <Choice label={name} options={list.map(({ id, name }) => ({ value: id, name: name || id }))} value={value} disabled={disabled} choose={choose} icon={<Icon name="cut" />}
            action={refresh && { name: "Refresh slicers", note: "Find installed slicers and reload their profiles.", run: refresh }} />}
    </div>
  );
}

export function Swatch({ hex }: { hex: string }) {
  return <i className="print-swatch" aria-hidden="true" style={{ backgroundColor: hex }} />;
}

export function colourName(hex: string) {
  return COLOURS.find(([value]) => value === hex.toLowerCase())?.[1] ?? hex.toUpperCase();
}
