import { kept } from "../lib/kept";
import type { ListedPrinter, PrinterPreview } from "../api/types";

export const DEFAULT_SLICER = "open-maker.default-slicer";
export const NATIVE_SLICERS = ["OrcaSlicer", "Bambu Studio"];

export type SlicerDevice = PrintDevice & { native?: boolean; allowed?: boolean };

export function preferredSlicer(slicers: SlicerDevice[], selected?: string) {
  const saved = kept(DEFAULT_SLICER);
  for (const name of [selected, saved, ...NATIVE_SLICERS]) {
    const found = slicers.find(({ id }) => id === name);
    if (found) return found;
  }
  return slicers[0];
}

export interface PrintDevice extends Pick<ListedPrinter, "maker" | "cover" | "slicer" | "bed" | "nozzles" | "unavailable" | "reason"> {
  id: string;
  name?: string;
  model?: string;
  kind?: "filament" | "resin";
  preview?: PrinterPreview;
}

export function deviceTitle(id: string, devices?: readonly PrintDevice[]) {
  return devices?.find((one) => one.id === id)?.name || id;
}
