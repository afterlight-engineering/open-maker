import limits from "./limits.json";

/** One change by hand, as the server keeps it (open_maker/edits). So far there is one kind: all of it larger or smaller. */
export interface Edit {
  id: number;
  kind: "scale";
  part: string;
  at: number[];
  normal: number[];
  face: number[];
  numbers: Record<string, number>;
  word: string;
}

/** The slider that comes first on every design. Open Maker makes it, and no program and no AI does. */
export const SIZE = { value: 100, min: 50, max: 200, step: 1 };
/** Whoever types may go further. A test on the server compares these with its own. */
export const ENDS = { min: limits.scale.percent[0]!, max: limits.scale.percent[1]!, step: 0.01 };

export const percentOf = (edits: readonly Edit[] | undefined) => edits?.find((one) => one.kind === "scale")?.numbers.percent ?? 100;

/** A design as its program draws it has no entry. */
export const atPercent = (percent: number): Edit[] => (percent === 100 ? [] : [{ id: 1, kind: "scale", part: "", at: [0, 0, 0], normal: [0, 0, 1], face: [], numbers: { percent }, word: "" }]);
