import { useCallback, useEffect, useState } from "react";
import { ask } from "../api/client";
import { said } from "../state";

type Placement = { name: string; plate: number; center: [number, number, number]; axes: number[] };
type Arrangement = { size: [number, number, number]; placements: Placement[] };
export type PlateOverview = Arrangement & { selected: number; count: number; locked: boolean; choose: (number: number) => void };

interface Plate {
  plate: number;
  parts: string[];
  supports: boolean;
  brim: boolean;
}

type Listing = { plates: Plate[]; nozzle?: number; arrangement?: Arrangement };

export function usePlates(settings: object | null, paused: boolean) {
  const query = settings && JSON.stringify(settings);
  const [result, setResult] = useState<Listing & { query: string; selected?: Plate; problem?: string }>();
  const current = query && result?.query === query ? result : undefined;
  useEffect(() => {
    if (!query || paused || current) return;
    const controller = new AbortController();
    const { signal } = controller;
    void ask<Listing>("/api/printing/plates", JSON.parse(query), signal).then((listing) => {
      const { plates } = listing;
      if (!signal.aborted) setResult({ query, ...listing, selected: plates[0], problem: plates.length ? "" : "No parts fit on this printer." });
    }).catch((error: unknown) => { if (!signal.aborted) setResult({ query, plates: [], problem: said(error) }); });
    return () => controller.abort();
  }, [query, paused, current]);
  return {
    nozzle: current?.nozzle, loading: !!query && !paused && !current, problem: current?.problem, plates: current?.plates, selected: current?.selected,
    arrangement: current?.arrangement,
    choose: useCallback((plate: number) => {
      if (current) setResult({ ...current, selected: current.plates.find((one) => one.plate === plate) });
    }, [current]),
  };
}
