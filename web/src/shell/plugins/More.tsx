import { useCallback, useState } from "react";
import type { Plugin } from "../../api/types";
import { Cards, Featured, Rows, type ShownProps } from "./Cards";

const MOST_FEATURED = 3;
/** In the list there is no row of cards to fill, so it is a handful of lines. */
const LINES = 4;

/** How many columns the grid has at the moment, so that one row holds as many cards as fit. The style sheet decides how wide a card is. */
function useColumns() {
  const [columns, setColumns] = useState(MOST_FEATURED);
  const grid = useCallback((here: HTMLDivElement | null) => {
    if (!here) return;
    const count = () => setColumns(getComputedStyle(here).gridTemplateColumns.split(" ").length);
    count();
    const watch = new ResizeObserver(count);
    watch.observe(here);
    return () => watch.disconnect();
  }, []);
  return [grid, columns] as const;
}

interface MoreProps extends Omit<ShownProps, "plugins"> {
  /** All that a search leaves, or simply all. */
  found: Plugin[];
  searching: boolean;
  asList: boolean;
  onAll: (tab: "listed" | "community") => void;
}

/** Below one's own: what else there is, one row of each. Nothing that one has comes here again, and none of the headings stands over nothing. */
export function More({ found, searching, asList, onAll, ...card }: MoreProps) {
  const [large, room] = useColumns();
  const others = found.filter((one) => !one.installed);
  const featured = others.filter((one) => one.listed && one.featured).slice(0, searching ? undefined : Math.min(room, MOST_FEATURED));
  // those that made a difference come first, as in the whole list
  const listed = others.filter((one) => one.listed && !featured.includes(one)).sort((one, other) => Number(other.tried !== "") - Number(one.tried !== ""));
  const community = others.filter((one) => !one.listed);
  const rows = { searching, asList, ...card };
  return (
    <>
      {featured.length ? <section aria-label="Featured"><h2>Featured</h2><Featured plugins={featured} {...card} grid={large} /></section> : null}
      {listed.length ? <OneRow name="Listed by Open Maker" plugins={listed} all={found.filter((one) => one.listed).length} onAll={() => onAll("listed")} {...rows} /> : null}
      {community.length ? <OneRow name="Community" plugins={community} all={found.filter((one) => !one.listed).length} onAll={() => onAll("community")} {...rows} /> : null}
    </>
  );
}

/** As many as fit beside each other, and the way to all of them. Whoever searches sees everything that was found. */
function OneRow({ name, plugins, all, searching, asList, onAll, ...card }: ShownProps & { name: string; all: number; searching: boolean; asList: boolean; onAll: () => void }) {
  const [grid, room] = useColumns();
  const shown = searching ? plugins : plugins.slice(0, asList ? LINES : room);
  return (
    <section aria-label={name}>
      <div className="heading"><h2>{name}</h2><button type="button" className="text-button" aria-label={`See all ${all}: ${name}`} onClick={onAll}>See all {all}</button></div>
      {asList ? <Rows plugins={shown} {...card} /> : <Cards plugins={shown} {...card} grid={grid} />}
    </section>
  );
}
