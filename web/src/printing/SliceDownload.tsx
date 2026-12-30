import { Icon } from "../components/Icon";
import { below } from "../lib/below";

export interface SliceFile {
  job: string;
  plate?: number;
  bundle?: { id: string; filename: string } | undefined;
  filename: string;
}

export function SliceDownload({ file: { job, filename, plate, bundle }, close }: { file: SliceFile; close?: () => void }) {
  const url = below("/api/printing/download?job=" + encodeURIComponent(job));
  if (bundle) {
    const all = below("/api/printing/download?batch=" + encodeURIComponent(bundle.id));
    return <div className="batch-download">
      <a className="strong" download={bundle.filename} aria-label="Download all plates .gcode.3mf" href={all} onClick={close}>
        <Icon name="save" /> All plates · .gcode.3mf
      </a>
      <a className="done" download={filename} aria-label={`Download plate ${plate} .gcode.3mf`} href={url} onClick={close}>
        Plate {plate} only · .gcode.3mf
      </a>
      <div>
        <a className="link" download aria-label={`Download plate ${plate} .gcode`} href={url + "&format=gcode"} onClick={close}>Plate {plate} .gcode</a>
        <a className="link" download aria-label="Download all G-code files" href={all + "&format=gcode"} onClick={close}>All .gcode files (.zip)</a>
      </div>
    </div>;
  }
  const archive = filename.endsWith(".gcode.3mf");
  return <div className={close ? "slice-menu" : "slice-download"}>
    <a className={close ? undefined : "strong"} href={url} download={filename} onClick={close}>
      {close ? <><b>{archive ? "Sliced 3MF" : "G-code"}</b><span>{filename}</span></> : <><Icon name="save" /> Download {filename}</>}
    </a>
    {archive ? <a className={close ? undefined : "link"} href={url + "&format=gcode"} download={filename.slice(0, -4)} onClick={close}>
      {close ? <><b>G-code</b><span>Only the instructions for this plate</span></> : "Download G-code"}
    </a> : null}
  </div>;
}
