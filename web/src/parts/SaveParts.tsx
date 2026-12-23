import { useEffect, useState, type ReactNode } from "react";
import { aboutParts, type About } from "./about";
import type { PartOfDesign } from "./pose";

/** What one saves of a design in several parts: all of them on the bed, each as a file of its own, or only one. `children`: what is the same for every design. */
export function SaveParts({ revision, parts, onDone, children }: { revision: string; parts: PartOfDesign[]; onDone: () => void; children?: ReactNode }) {
  const [bed, setBed] = useState<About["bed"] | null>(null);
  useEffect(() => {
    let here = true;
    void aboutParts(revision).then((about) => here && setBed(about?.bed ?? null));
    return () => void (here = false);
  }, [revision]);
  const address = `/api/designs/${revision}`;
  return (
    <>
      <a href={`${address}.3mf`} onClick={onDone}><b>3MF</b> <span>All parts side by side on the bed, each with its name</span></a>
      <a href={`${address}/parts.zip`} onClick={onDone}><b>STL</b> <span>A file for each part, together in a ZIP</span></a>
      {children}
      {bed && !bed.fits ? <p role="status" className="too-much">{bed.says}</p> : null}
      <hr />
      <p>Only one part, as an STL</p>
      <div className="only-one">
        {parts.map((part, at) => <a key={part.name} href={`${address}/parts/${at + 1}.stl`} onClick={onDone}>{part.name}</a>)}
      </div>
    </>
  );
}
