import { useEffect, useState } from "react";
import { ask } from "../api/client";
import { finished } from "./usePrinting";

export interface SupportCost { seconds: number; grams: number; part: string }
type Answer = { supports: SupportCost | null; later?: boolean };

/** So long a setup has to stay as it is before it is measured. */
const SETTLED = 1500;

/**
 * What supports add to this plate, measured by the slicer in the background: once with them and once without. `null` until it is known, and when
 * it can't be known. It ends when somebody wants the slicer, and is asked for again after that. `setup` is `null` while there is nothing to compare.
 */
export function useSupportCost(setup: object | null): SupportCost | null {
  const key = setup && JSON.stringify(setup);
  const [found, setFound] = useState<{ key: string; cost: SupportCost | null }>();
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    const { signal } = controller;
    const wait = () => new Promise((done) => window.setTimeout(done, SETTLED));
    void (async () => {
      let answer: Answer = { supports: null, later: true };
      while (answer.later) {
        await wait();
        signal.throwIfAborted();
        const { ticket } = await ask<{ ticket: string }>("/api/check/supports", { ...JSON.parse(key) as object, background: true }, signal);
        answer = await finished<Answer>(ticket, signal);
      }
      if (!signal.aborted) setFound({ key, cost: answer.supports });
    })().catch(() => undefined); // then the check stays as it was
    return () => controller.abort();
  }, [key]);
  return found && found.key === key ? found.cost : null;
}
