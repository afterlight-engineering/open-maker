import { Sign } from "../shell/signs";
import { NATIVE_SLICERS } from "./devices";

const downloads: Record<string, string> = {
  OrcaSlicer: "https://github.com/OrcaSlicer/OrcaSlicer/releases/latest",
  "Bambu Studio": "https://bambulab.com/en/download/studio",
};

export function SlicerGuide({ installed }: { installed: string[] }) {
  const missing = NATIVE_SLICERS.filter(id => !installed.includes(id));
  if (!missing.length) return null;
  const guide = <div className="slicer-guide">
    <p>Download a slicer for your computer, install it and open it once. Then restart Open Maker to find its profiles.</p>
    {missing.map(id => <a key={id} className="link" href={downloads[id]} target="_blank" rel="noopener noreferrer">
      Get {id} <Sign name="out" size="small" />
    </a>)}
  </div>;
  return installed.length ? <details><summary>Set up {missing[0]}</summary>{guide}</details> : guide;
}
