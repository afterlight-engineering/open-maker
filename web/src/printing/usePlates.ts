import { useEffect, useState } from "react";
import { ask } from "../api/client";
import { said } from "../state";

interface Plate {
  plate: number;
  parts: string[];
  supports: boolean;
  brim: boolean;
}

export function usePlates(settings: object | null, paused: boolean) {
  const query = settings && JSON.stringify(settings);
  const [result, setResult] = useState<{ query: string; nozzle?: number; plates: Plate[]; selected?: Plate; problem?: string }>();
  const current = query && result?.query === query ? result : undefined;
  useEffect(() => {
    if (!query || paused || current) return;
    const controller = new AbortController();
    const { signal } = controller;
    void ask<{ plates: Plate[]; nozzle: number }>("/api/printing/plates", JSON.parse(query), signal).then(({ plates, nozzle }) => {
      if (!signal.aborted) setResult({ query, plates, nozzle, selected: plates[0], problem: plates.length ? "" : "No parts fit on this printer." });
    }).catch((error: unknown) => { if (!signal.aborted) setResult({ query, plates: [], problem: said(error) }); });
    return () => controller.abort();
  }, [query, paused, current]);
  return {
    nozzle: current?.nozzle, loading: !!query && !paused && !current, problem: current?.problem, plates: current?.plates, selected: current?.selected,
    choose: (plate: number) => {
      if (current) setResult({ ...current, selected: current.plates.find((one) => one.plate === plate) });
    },
  };
}
