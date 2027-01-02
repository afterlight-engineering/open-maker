import { useState } from "react";
import { Choice } from "../components/Choice";
import { Icon } from "../components/Icon";
import { keep } from "../lib/kept";
import { Page } from "../shell/Page";
import { PrinterProfiles } from "./PrinterProfiles";
import { SlicerActions, SlicerGuide } from "./SlicerGuide";
import { DEFAULT_SLICER, NATIVE_SLICERS } from "./devices";
import { useSlicers } from "./usePrinting";
import "./print-workshop.css";

export function PrintPage({ onPlugins, onClose }: { onPlugins: () => void; onClose: () => void }) {
  const { slicers, slicer, setSlicer, problem, refresh, looking, scan } = useSlicers();
  const [saveFailed, setSaveFailed] = useState(false);
  const names = NATIVE_SLICERS.filter(id => slicers?.some(one => one.native && one.id === id));
  return (
    <Page title="Print" name="print-workshop" onClose={onClose} action={
      <button type="button" className="quiet-press" onClick={onPlugins}>Plugins</button>
    }>
      {slicers && <PrinterProfiles names={names} initial={slicer} />}
      <section className="workshop-default">
        <h2>Slice on this computer</h2>
        {problem ? <p className="red" role="alert">{problem}</p> : looking || !slicers ? <p role="status">Looking for slicers…</p>
          : slicers.length ? <>
            <Choice label="Default slicer" icon={<Icon name="cut" />} value={slicer}
              options={slicers.map(({ id, name }) => ({ value: id, name: name || id }))}
              choose={(id) => {
                const saved = keep(DEFAULT_SLICER, id);
                setSaveFailed(!saved);
                if (saved) setSlicer(id);
              }} />
            {saveFailed ? <p role="alert">Couldn’t save the default slicer on this device.</p> : null}
          </> : <p role="status">{scan ? "Still no slicers available." : "No slicers available."} Install one here, enable one in Plugins, or download a 3MF from your design.</p>}
        {slicers && !problem && <SlicerGuide installed={names} onInstalled={refresh} />}
        <SlicerActions refresh={refresh} disabled={looking} />
      </section>
    </Page>
  );
}
