import { before, Install, Trouble } from "../installs/Install";
import { atWork, useInstalls } from "../installs/useInstalls";
import { OUR_APP } from "../shell/places";
import { Sign } from "../shell/signs";
import { NATIVE_SLICERS } from "./devices";

const downloads: Record<string, string> = {
  OrcaSlicer: "https://github.com/OrcaSlicer/OrcaSlicer/releases/latest",
  "Bambu Studio": "https://bambulab.com/en/download/studio",
};

export function HostedSlicing() {
  return (
    <p className="hint hosted-slicing">
      <b>Slice on your computer</b>
      <a className="link" href={OUR_APP} target="_blank" rel="noopener noreferrer">Download the desktop app</a> and install{" "}
      <a className="link" href={downloads.OrcaSlicer} target="_blank" rel="noopener noreferrer">OrcaSlicer</a> or{" "}
      <a className="link" href={downloads["Bambu Studio"]} target="_blank" rel="noopener noreferrer">Bambu Studio</a>.
    </p>
  );
}

export function SlicerGuide({ installed, onInstalled }: { installed: string[]; onInstalled: () => void }) {
  const does = useInstalls(onInstalled);
  const missing = NATIVE_SLICERS.filter(id => !installed.includes(id));
  if (!missing.length) return null;
  const guide = <div className="slicer-guide">
    <p>{installed.length ? "You can use either of them." : "Slicing needs OrcaSlicer or Bambu Studio. One of them is enough."}</p>
    {does.wrong ? <p className="red" role="alert">{does.wrong}</p> : null}
    {missing.map((id, at) => {
      const program = does.programs.find(one => one.name === id && !one.here);
      return program ? <div key={id}>
        <Install program={program} does={does} words={`Install ${id}`} strong={!installed.length && !at} />
        {atWork(program) ? null : <small>{before(program)}</small>}
        <Trouble program={program} />
      </div> : does.read || does.wrong ? <a key={id} className="link" href={downloads[id]} target="_blank" rel="noopener noreferrer">
        Get {id} <Sign name="out" size="small" />
      </a> : null;
    })}
  </div>;
  return installed.length ? <details open={does.programs.some(one => one.job !== null) || undefined}><summary>Set up {missing[0]}</summary>{guide}</details> : guide;
}

export function SlicerActions({ refresh, disabled, onPlugins }: {
  refresh: () => void; disabled?: boolean; onPlugins?: (() => void) | undefined;
}) {
  return <div className="slicer-actions">
    <button type="button" className="link" disabled={disabled} onClick={refresh}>Refresh slicers</button>
    {onPlugins && <button type="button" className="link" onClick={onPlugins}>Open Plugins</button>}
  </div>;
}
