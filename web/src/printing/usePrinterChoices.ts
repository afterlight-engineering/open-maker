import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ListedPrinter, Printer } from "../api/types";
import { said } from "../state";
import type { PrintDevice } from "./devices";

export interface PrinterSetup {
  workshop: Printer | null;
  model?: Printer | undefined;
  onChoose: (printer: Printer) => Promise<void>;
}

const details = (model: ListedPrinter) => ({ preview: model, kind: model.kind, bed: model.bed,
  ...(model.slicer ? { slicer: model.slicer } : {}), ...(model.maker ? { maker: model.maker } : {}), ...(model.cover ? { cover: true } : {}) });
export const catalogEntry = (model: ListedPrinter): PrintDevice => ({ id: `model:${model.name}`, name: model.name || "Custom printer",
  model: model.name, ...details(model), nozzles: model.nozzles, unavailable: model.unavailable, reason: model.reason });

export interface Catalogues {
  names: string[];
  active: string;
  viewed: string;
  browse: (name: string) => void;
  rows: PrintDevice[];
  loading: boolean;
  problem?: string;
}

type Catalogue = { printers: ListedPrinter[]; problem?: string };

export function usePrinterChoices(enabled: boolean, setup: PrinterSetup, slicer: string, names: string[]) {
  const active = enabled && names.includes(slicer) ? slicer : "";
  const [browsing, browse] = useState("");
  const viewed = active && names.includes(browsing) ? browsing : active;
  const [catalogues, setCatalogues] = useState(new Map<string, Catalogue>());
  const catalogue = catalogues.get(active);
  const shown = catalogues.get(viewed);
  useEffect(() => {
    if (!enabled || shown) return;
    let current = true;
    const save = (result: Catalogue) => {
      if (current) setCatalogues((all) => new Map(all).set(viewed, result));
    };
    void api.printers(viewed).then(({ printers }) => save({ printers: printers ?? [] }),
      (error: unknown) => save({ printers: [], problem: said(error) }));
    return () => { current = false; };
  }, [enabled, viewed, shown]);
  const knownModels = new Map<string, ListedPrinter>((catalogue?.printers ?? []).map((one) => [one.name, one]));
  // The installed profile owns the bed dimensions. Only plugins use the workshop catalogue.
  if (!active) for (const one of [setup.workshop, setup.model]) {
    if (!one) continue;
    const profile = knownModels.get(one.name);
    knownModels.set(one.name, { ...profile, ...one, ...(profile?.slicer ? { slicer: profile.slicer } : {}) });
  }
  const rows = Array.from(knownModels.values(), catalogEntry);
  const preferred = setup.model ?? setup.workshop;
  const byModel = (model: string) => rows.find((one) => one.model === model && !one.unavailable);
  const first = preferred ? byModel(preferred.name) : undefined;
  const mismatch = active && preferred && catalogue && !first
    ? `${active} has no compatible profile for ${preferred.name || "your custom printer"}. Choose another printer or slicer.`
    : undefined;
  // A saved plate can stay selected without posing as a profile offered by this slicer.
  const catalog: Catalogues | undefined = active ? {
    names, active, viewed, browse, loading: !shown, problem: shown?.problem,
    rows: [...rows.filter((one) => !one.model), ...(shown?.printers ?? []).map(catalogEntry)],
  } : undefined;
  const offered = (device: PrintDevice, automatic: boolean) => {
    if (device.model === undefined) return;
    if (!automatic && device.model && active) return shown?.printers.find((one) => one.name === device.model);
    return knownModels.get(device.model);
  };
  async function lookup(source: string, name: string) {
    let loaded = catalogues.get(source);
    if (!loaded) {
      const { printers } = await api.printers(source);
      loaded = { printers };
      setCatalogues(all => new Map(all).set(source, { printers }));
    }
    return loaded.printers.find(one => one.name === name && !one.unavailable && one.kind === "filament");
  }
  function clear() {
    browse("");
    setCatalogues(new Map());
  }
  return { rows, first, offered, catalog, browse, lookup, clear, problem: catalogue?.problem ?? mismatch, loading: !catalogue };
}
