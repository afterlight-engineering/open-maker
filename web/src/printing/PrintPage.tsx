import { useState } from "react";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { keep } from "../lib/kept";
import { Page } from "../shell/Page";
import { DEFAULT_SLICER } from "./devices";
import { useSlicers } from "./usePrinting";
import "./print-workshop.css";

export function PrintPage({ onPlugins, onClose }: { onPlugins: () => void; onClose: () => void }) {
  const { slicers, slicer, setSlicer, problem } = useSlicers();
  const [saveFailed, setSaveFailed] = useState(false);
  return (
    <Page title="Print" name="print-workshop" onClose={onClose} action={
      <button type="button" className="quiet-press" onClick={onPlugins}>Plugins</button>
    }>
      <section className="workshop-default">
        <h2>Slice on this computer</h2>
        {problem ? <p className="red" role="alert">{problem}</p> : !slicers ? <p role="status">Looking for slicers…</p>
          : slicers.length ? <>
            <Choice label="Default slicer" icon={<Icon name="cut" />} value={slicer}
              options={slicers.map(({ id, name }) => ({ value: id, name: name || id }))}
              choose={(id) => {
                const saved = keep(DEFAULT_SLICER, id);
                setSaveFailed(!saved);
                if (saved) setSlicer(id);
              }} />
            {saveFailed ? <p role="alert">Couldn’t save the default slicer on this device.</p> : null}
            <p>Open a design and choose <b>Prepare</b> to check the fit, select a filament and slice. Review the layers and download the file for your printer.</p>
          </> : <p>Install OrcaSlicer or Bambu Studio, or turn on a slicer in Plugins. You can also download a design as a 3MF and slice it elsewhere.</p>}
      </section>
    </Page>
  );
}
