import type { ReactNode } from "react";
import { Icon } from "../components/Icon";
import { SliceDownload, type SliceFile } from "./SliceDownload";
import type { Slice } from "./usePrinting";

function SliceWarning({ warning, changeSetup }: { warning: string; changeSetup: () => void }) {
  const raw = warning === "bed temperature too high than filament";
  const title = "High bed temperature.";
  if (!raw && !warning.startsWith(title)) return <p role="alert">{warning}</p>;
  const message = raw ? "The slicer flagged this combination of plate and filament." : warning.slice(title.length).trim();
  const temperatures = message.match(/\d+ °C/g);
  return <details className="slice-warning">
    <summary>
      <span>Bed temperature{temperatures && " · " + temperatures.join(" / ")}</span>
      <span>Slicer warning</span>
      <Icon name="down" size="small" />
    </summary>
    <p>{message}</p>
    <button type="button" className="link" onClick={changeSetup}>Review plate and filament</button>
  </details>;
}

function BatchTotal({ files }: { files: Slice[] }) {
  const minutes = Math.ceil(files.reduce((sum, file) => sum + file.seconds, 0) / 60);
  const grams = Number(files.reduce((sum, file) => sum + file.grams, 0).toFixed(2));
  return <p className="hint">All plates · {minutes} min · {grams} g</p>;
}

export function SliceReview({ children, check, slice, files, download, changeSetup }: {
  children: ReactNode;
  check?: ReactNode;
  slice: Slice & SliceFile;
  files: Slice[] | undefined;
  download: SliceFile | null;
  changeSetup: () => void;
}) {
  return <div className="slice-review">
    <div className="slice-description">{children}</div>
    <div className="print-estimate">
      <p><b>{Math.ceil(slice.seconds / 60)} min</b>Time</p>
      <p><b>{slice.grams} g</b>Filament</p>
      <p><b>{slice.layers}</b>Layers</p>
    </div>
    {slice.bundle && files && <BatchTotal files={files} />}
    {slice.saved === false && <p role="alert">Couldn’t save to the project folder. Download the file to keep it.</p>}
    {slice.saved && <p className="hint">Saved in this version’s folder</p>}
    {check}
    {slice.warnings.map((warning, index) =>
      <SliceWarning key={slice.job + "/" + index} warning={warning} changeSetup={changeSetup} />)}
    {download ? <SliceDownload file={download} /> : <p role="status">Review the print checks before downloading.</p>}
  </div>;
}
