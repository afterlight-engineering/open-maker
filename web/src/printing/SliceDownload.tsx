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
    const zip = below("/api/printing/download?batch=" + encodeURIComponent(bundle.id));
    return <div className="batch-download">
      <div><b>Plate {plate}</b>
        <a download={filename} aria-label={`Download plate ${plate} sliced 3MF`} href={url} onClick={close}>Sliced 3MF</a>
        <a download aria-label={`Download plate ${plate} G-code`} href={url + "&format=gcode"} onClick={close}>G-code</a>
      </div>
      <div><b>All plates</b>
        <a download={bundle.filename} aria-label="Download all sliced 3MFs" href={zip} onClick={close}>3MF ZIP</a>
        <a download aria-label="Download all G-code files" href={zip + "&format=gcode"} onClick={close}>G-code ZIP</a>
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
