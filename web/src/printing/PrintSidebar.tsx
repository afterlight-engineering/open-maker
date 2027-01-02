import { useEffect, useState, type ComponentProps, type ReactNode, type Ref } from "react";
import { createPortal } from "react-dom";
import type { CheckRow, Filament, Version } from "../api/types";
import { CheckList, type Checks } from "../components/Checks";
import { Icon, IconButton } from "../components/Icon";
import { EstimatedFit } from "../printers/MyPrinter";
import { useSizes } from "../live/live";
import type { SliceSource } from "./SlicePreview";
import { PrintPath } from "./PrintPath";
import { PrintPanel } from "./PrintPanel";
import type { PrinterSetup } from "./usePrinterChoices";
import type { SupportCost } from "./useSupportCost";

interface Props {
  agent?: { panel: ReactNode; adjust: () => void; prepare: () => void } | undefined;
  placement?: { card: HTMLElement | null; path: HTMLElement | null; resume?: () => void; reveal: () => void };
  active?: boolean;
  reviewing?: boolean;
  provider?: ComponentProps<typeof PrintPanel>["provider"];
  aiReady?: boolean | undefined;
  onActivity?: ComponentProps<typeof PrintPanel>["onActivity"];
  chatSetup?: ComponentProps<typeof PrintPanel>["chatSetup"];
  fixing?: boolean;
  version: Version;
  reviewKey?: string;
  filament?: Filament | undefined;
  filaments?: boolean | undefined;
  printerSetup: PrinterSetup;
  checks: Pick<ComponentProps<typeof Checks>, "rows" | "old" | "busy" | "printer" | "onFix"> & { onCheck: () => void | Promise<boolean> };
  unsaved: ReactNode;
  onBack: (slicer: string) => void;
  slicer?: string | undefined;
  previewing?: string;
  onColour?: ComponentProps<typeof PrintPanel>["onColour"];
  onArrangement?: ComponentProps<typeof PrintPanel>["onArrangement"];
  onDownload?: ComponentProps<typeof PrintPanel>["onDownload"];
  onPreview?: ((source: SliceSource | null) => void) | undefined;
  onPlugins?: () => void;
  onFold: () => void;
}

/** So many seconds of supports are worth a look, and so many a design that needs less. */
const SOME = 120, MUCH = 300;
const many = (count: number, what: string) => `${count} ${what}${count === 1 ? "" : "s"}`;
function adds({ seconds, grams }: SupportCost) {
  const minutes = Math.round(seconds / 60);
  return `${seconds < 60 ? many(seconds, "second") : minutes < 60 ? many(minutes, "minute") : `${Math.floor(minutes / 60)} h ${minutes % 60} min`} and ${Number(grams.toFixed(1))} g`;
}

/** What the slicer measured with and without supports. A difference that isn't more says nothing. */
function supportRow(cost: SupportCost): CheckRow | null {
  if (cost.seconds < 0 || cost.grams < 0) return null;
  return { id: "supports", label: `Supports: ${adds(cost)}`, status: cost.seconds < SOME ? "good" : "look", says: `They add that much to ${cost.part}. The slicer measured it with and without them.` };
}

export function PrintCard({ ref, children }: { ref?: Ref<HTMLElement>; children?: ReactNode }) {
  return <section ref={ref} className="card adjust print-sidebar" id="print-sidebar" aria-labelledby="print-heading" tabIndex={-1}>{children}</section>;
}

export function PrintSidebar({ agent, onPlugins, reviewing = false, onActivity, aiReady, provider, chatSetup, placement, active = true, fixing = false, reviewKey, version, filament, filaments, slicer, printerSetup, checks, unsaved, onBack, onFold, onArrangement, onDownload, onPreview, onColour, previewing }: Props) {
  const held = useSizes(version);
  const moving = held.sizes !== version.sizes;
  const versionKey = `${version.design}/${version.number}`;
  const [failed, setFailed] = useState<string | null>(null);
  const [selection, setSelection] = useState({ design: version.design, printer: "", slicer: "" });
  const preferred = selection.design === version.design ? selection : undefined;
  const ready = !moving && !checks.busy && !checks.old && !unsaved && !fixing;
  const measure = () => {
    void Promise.resolve(checks.onCheck()).then((okay) => setFailed(okay === false ? versionKey : null));
  };
  const needsMeasurement = !agent && active && ready && checks.rows === null;
  useEffect(() => {
    if (needsMeasurement) measure();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- measure once when a version needs its checks
  }, [needsMeasurement, versionKey]);
  const estimated = !printerSetup.model && !printerSetup.workshop;
  const measured = ready ? checks.rows ?? [] : [];
  // A generic build volume cannot confirm or rule out a fit on the user's printer.
  const rows = estimated ? measured.filter(row => !/^fits(-\d+)?$/.test(row.id)) : measured;
  // A removable support is a slice setting. Keep design repairs separate.
  const concerns = rows.filter((row) => row.status === "look");
  const overhang = (row: typeof rows[number]) => /^hangs(-\d+)?$/.test(row.id);
  const repairs = concerns.filter((row) => !overhang(row));
  const passed = rows.filter((row) => row.status === "good");
  const heading = <h3 id="print-checks-heading">Print checks</h3>;
  const blocked = repairs.some(({ id }) => /^(solid|fits)(-\d+)?$/.test(id));
  const needsSupports = concerns.some(overhang);
  const status = fixing ? "Fixing the design…" : moving || unsaved ? "Save these changes to check the new shape."
    : checks.busy ? "Updating the design…" : failed === versionKey && !rows.length ? "Print checks couldn’t finish." : "Checking the design…";
  const card = placement?.card;
  useEffect(() => {
    if (card && !card.contains(document.activeElement)) card.focus({ preventScroll: true });
  }, [card]);

  function printChecks(supports: boolean | undefined, cost: SupportCost | null) {
    const costs = cost && supportRow(cost);
    const issues = [...(supports === false ? concerns : repairs), ...(costs?.status === "look" ? [costs] : [])];
    const good = costs?.status === "good" ? [...passed, costs] : passed;
    const allPassed = !estimated && good.length > 0 && !issues.length;
    return <section className="print-checks" data-passed={allPassed || undefined} aria-labelledby="print-checks-heading">
      {estimated && <EstimatedFit />}
      {!allPassed && <div className="print-check-heading">
        {heading}
        <span aria-live="polite">{issues.length ? `${issues.length} to review` : null}</span>
      </div>}
      {rows.length ? <>
        {issues.length ? <div className="checks print-issues" aria-label="Checks to review">
          <CheckList rows={issues} />
          {repairs.length > 0 && <button type="button" className="quiet-press" onClick={() =>
            checks.onFix(["Please fix these print checks together.", ...repairs.map(row => row.label + " — " + row.says)].join("\n"))}>Ask to fix</button>}
          {cost && cost.seconds > MUCH && <button type="button" className="quiet-press" onClick={() =>
            checks.onFix(`Can you change it so that it needs less support? The supports of ${cost.part} add ${adds(cost)} to the print.`)}>Ask for a design that needs less</button>}
        </div> : null}
        {good.length ? <details className="print-preflight">
          <summary>
            {allPassed && heading}
            <Icon name="good" size="small" /><span>{good.length} passed</span>
            <Icon name="down" size="small" />
          </summary>
          <div className="checks"><CheckList rows={good} /></div>
        </details> : null}
      </> : <div className="print-check-progress">
        <p role="status">{status}</p>
        {ready && failed === versionKey ? <button type="button" className="quiet-press" onClick={() => { setFailed(null); measure(); }}>Retry checks</button> : null}
      </div>}
    </section>;
  }

  // Keep the same print when its controls move between the sidebar and the phone sheet, or fold away.
  const layout: NonNullable<ComponentProps<typeof PrintPanel>["layout"]> = (panel, path) => {
    const contents = <>
      <div className="head">
        <h2 id="print-heading">Print</h2>
        <IconButton icon="unfold" label="Fold Print away" onClick={onFold} />
      </div>
      <div key={path.current} className="body">{unsaved}{panel}</div>
    </>;
    if (!placement) return <PrintCard>{contents}</PrintCard>;
    const show = (action?: () => void) => action && (() => { placement.reveal(); action(); });
    return <>
      {placement.path && createPortal(<PrintPath current={placement.resume ? "Adjust" : path.current}
        adjust={show(path.adjust)} prepare={placement.resume ? checks.busy ? undefined : placement.resume : show(path.prepare)}
        layers={show(path.layers)} />, placement.path)}
      {card && createPortal(contents, card)}
    </>;
  };

  if (agent) return layout(agent.panel, { current: "Preview", adjust: agent.adjust, prepare: agent.prepare });

  return (
    <PrintPanel onPlugins={onPlugins} reviewing={reviewing} onActivity={onActivity} chatSetup={chatSetup} aiReady={aiReady} provider={provider} reviewKey={reviewKey} layout={layout} active={active} onAdjust={onBack} previewing={previewing} onArrangement={onArrangement} onDownload={onDownload} onPreview={onPreview} onColour={onColour} printerSetup={printerSetup} key={versionKey} design={version.design} version={version.number}
      material={filament?.material || "PLA"} colour={filament?.hexes[0]} designFilament={filament} filaments={filaments}
      multipart={!!version.mesh.parts?.length} supports={needsSupports} sliceBlocked={!ready || !rows.length || blocked} initialPrinter={preferred?.printer} initialSlicer={preferred?.slicer || slicer}
      onChooseDevice={(kind, id) => setSelection((before) => ({
        ...(before.design === version.design ? before : { design: version.design, printer: "", slicer: "" }), [kind]: id,
      }))}
      checks={printChecks} />
  );
}
