import { useState } from "react";
import { FileCheck } from "./FileCheck";
import { SliceReview } from "./SliceReview";
import type { SliceFile } from "./SliceDownload";
import type { SliceSource } from "./SlicePreview";
import type { Slice } from "./usePrinting";

type ReviewedFile = Slice & SliceFile & {
  plate: number; printer: string; slicer: string; material: string; brim: boolean;
};

export interface AgentReview {
  design: string;
  number: number;
  files: ReviewedFile[];
  arrangement: { size: number[] };
  plates: { plate: number; parts: string[] }[];
  colour?: string;
  nozzle: number;
}

type Opened = { review: AgentReview; file: ReviewedFile; inspected: (loaded: boolean) => void; hidden?: boolean; setup?: string };

// Keep this read-only. Prepare owns editable settings, session recovery and advice.
// An agent can leave just plate 2, so the other plates must never start a slice.
export function useAgentReview(design: string | undefined, version: number | undefined, setup: string, problem: (text: string) => void) {
  const [opened, setOpened] = useState<Opened>();
  const current = opened && opened.review.design === design && opened.review.number === version
    && (opened.setup === undefined || opened.setup === setup) ? opened : undefined;
  // Bind the review to the settings after the requested design opens.
  if (current && current.setup === undefined) setOpened({ ...current, setup });
  if (opened && !current) setOpened(undefined);

  function open(review: AgentReview, inspected: Opened["inspected"]) {
    setOpened({ review, file: review.files[0]!, inspected });
  }
  const close = () => setOpened(undefined);
  if (!current) return { open, close };
  const { review, file, inspected } = current;
  const { files, plates } = review;
  function expired() {
    close();
    problem("This preview is no longer available. Open Prepare to slice again.");
  }
  const source: SliceSource = {
    job: file.job, plate: review.arrangement.size, colour: review.colour, nozzle: review.nozzle,
    onInspected: inspected, onExpired: expired,
    batch: {
      id: file.bundle?.id ?? file.job, selected: file.plate, readOnly: true,
      plates: plates.map(({ plate, parts }) => {
        const row = files.find(one => one.plate === plate);
        return { name: parts.join(", "), job: row?.job, warnings: row?.warnings ?? [] };
      }),
      choose: (number) => {
        const next = files.find(one => one.plate === number);
        if (next) setOpened(before => before === current ? { ...current, file: next } : before);
      },
    },
  };
  return { open, close, current, source: current.hidden ? undefined : source,
    show: (visible: boolean) => setOpened({ ...current, hidden: !visible }) };
}

export function AgentPanel({ opened: { review, file, hidden }, prepare, preview }: {
  opened: Opened; prepare: () => void; preview: () => void;
}) {
  return <section className="print-panel" aria-label="Review a sliced file">
    <SliceReview slice={file} files={review.files} download={file} changeSetup={prepare}
      check={<FileCheck slice={file} note={undefined} retry={undefined} provider={undefined} />}>
      <b>{file.printer} · {file.slicer}</b>
      <p>Version {review.number} · Plate {file.plate} of {review.plates.length}</p>
      <p>{file.material} · {review.nozzle} mm nozzle</p>
      <p>Supports {file.supports ? "on" : "off"} · Brim {file.brim ? "on" : "off"}</p>
    </SliceReview>
    {hidden && <button type="button" className="quiet-press" onClick={preview}>Preview layers</button>}
  </section>;
}
