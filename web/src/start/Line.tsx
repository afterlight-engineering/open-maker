import type { OurDesign } from "../api/types";

/** Said on the tile of a design of ours that is a product line: its options are no guesses, each was printed and sold. */
export function LineTag({ kind }: { kind?: OurDesign["kind"] }) {
  return kind === "product line" ? <span className="line-tag" data-hint="Every option printed, fitted and sold by us">Product line</span> : null;
}
