import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AllDesigns, Deleted as One } from "../api/types";
import { ago } from "../lib/words";
import { clearDesignSlices } from "../printing/sliceSession";
import { said } from "../state";

/** What was deleted, to bring back or to remove for good. Nothing goes from here by itself. */
export function Deleted({ count, onAll, onBack }: { count: number; onAll: (all: AllDesigns) => void; onBack?: (() => void) | undefined }) {
  const [ones, setOnes] = useState<One[] | null>(null);
  const [asked, setAsked] = useState<string[]>([]); // for good? Those that one is asked about
  const [wrong, setWrong] = useState("");
  useEffect(() => {
    let here = true;
    api.deleted().then(({ deleted }) => here && setOnes(deleted), (error: unknown) => here && setWrong(said(error)));
    return () => {
      here = false;
    };
  }, [count]);
  const attempt = (work: () => Promise<unknown>) => void work().then(() => { setWrong(""); setAsked([]); }, (error: unknown) => setWrong(said(error)));
  const remove = (keys: string[]) => attempt(async () => {
    const { deleted } = await api.removeForGood(keys);
    setOnes(deleted);
    const all = await api.designs();
    for (const { design, key } of ones ?? []) {
      if (keys.includes(key) && !deleted.some(one => one.design === design) && !all.designs.some(one => one.id === design)) {
        clearDesignSlices(design);
      }
    }
    onAll(all);
  });
  const sure = (keys: string[], says: string) => (
    <p className="sure" role="alert">{says} This can’t be undone. <button type="button" className="done red" onClick={() => remove(keys)}>Remove for good</button> <button type="button" className="done" onClick={() => setAsked([])}>Keep</button></p>
  );
  const keys = ones?.map((one) => one.key) ?? [];
  return (
    <>
      {wrong ? <p className="red" role="alert">{wrong}</p> : null}
      {ones && !ones.length ? <p className="hint">Nothing is deleted.</p> : null}
      {ones?.length ? (
        <>
          <p className="hint">They take {size(ones.reduce((all, one) => all + one.bytes, 0))} and stay here until you remove them. {ones.length > 1 ? <button type="button" className="link" onClick={() => setAsked(keys)}>Remove all for good</button> : null}</p>
          {asked.length > 1 ? sure(asked, `Remove all ${asked.length}?`) : null}
          <div className="rows">
            {ones.map((one) => (
              <div key={one.key}>
                <p><b>{one.title}</b><small>Deleted {ago(one.at)}, from {one.from}, {size(one.bytes)}</small></p>
                {asked.length === 1 && asked[0] === one.key ? sure([one.key], `Remove “${one.title}”?`) : (
                  <>
                    <button type="button" className="done" onClick={() => attempt(async () => { onAll(await api.bringBack([one.key])); onBack?.(); })}>Bring back</button>
                    <button type="button" className="link" onClick={() => setAsked([one.key])}>Remove for good</button>
                  </>
                )}
              </div>
            ))}
          </div>
        </>
      ) : null}
    </>
  );
}

const size = (bytes: number) => (bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : bytes < 1e9 ? `${(bytes / 1e6).toFixed(1)} MB` : `${(bytes / 1e9).toFixed(1)} GB`);
