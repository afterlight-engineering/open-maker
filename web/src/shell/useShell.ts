import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { AllDesigns, Design, DesignInList } from "../api/types";
import { said } from "../state";

/** With less than this across, the list stands over the page. */
const WIDE = 1100;
const FOLDED = "open-maker.list";
const SEEN = "open-maker.seen";

export interface Shell {
  folded: boolean;
  /** It stands over what is there, and goes again with the next press. Beside a page it stays. */
  over: boolean;
  onFold: () => void;
}

/** The list at the left: is it there? With a design open it is away, so that the design has the room. */
export function useShell(designOpen: boolean): Shell {
  const [small, setSmall] = useState(() => window.innerWidth < WIDE);
  const [away, setAway] = useState(() => kept(FOLDED) === true);
  const [called, setCalled] = useState(false);
  useEffect(() => {
    const look = () => setSmall(window.innerWidth < WIDE);
    window.addEventListener("resize", look);
    return () => window.removeEventListener("resize", look);
  }, []);
  const over = designOpen || small;
  if (!over && called) setCalled(false);
  const onFold = useCallback(() => {
    if (over) return setCalled((is) => !is);
    setAway(!away);
    keep(FOLDED, !away);
  }, [over, away]);
  return { folded: over ? !called : away, over, onFold };
}

/** What the list and the page say about a design, beyond what its folder says. */
export interface Listed extends DesignInList {
  /** It got a version while one was elsewhere. */
  news: boolean;
}

/**
 * The designs in the folder, newest first. They are read again when the open one or the folder changes, when one comes back to the window, and every
 * few seconds while an AI works on one of them, so that the list shows what goes on without a reload.
 */
export function useDesigns(open: Design | null, working: boolean, folder = ""): { designs: Listed[] | null; groups: string[]; deleted: number; wrong: string; onAll: (all: AllDesigns) => void } {
  const [all, setAll] = useState<AllDesigns | null>(null);
  const designs = all?.designs;
  const [wrong, setWrong] = useState("");
  const [seen, setSeen] = useState(() => kept(SEEN) as Record<string, number> | null); // how many versions of each
  const now = open ? [open.id, open.title, open.shown, open.versions.length].join("|") : "";
  const busy = designs?.some((one) => one.busy) ?? false;
  useEffect(() => {
    let here = true;
    const read = () =>
      api.designs().then(
        (answer) => {
          if (!here) return;
          setAll(answer);
          setSeen((before) => before ?? Object.fromEntries(answer.designs.map((one) => [one.id, one.versions]))); // the first look ever
          setWrong("");
        },
        (error: unknown) => here && setWrong(said(error)),
      );
    void read();
    const timer = busy ? window.setInterval(() => void read(), 4000) : 0;
    window.addEventListener("focus", read);
    return () => {
      here = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", read);
    };
  }, [now, working, busy, folder]);

  if (open && seen && seen[open.id] !== open.versions.length) setSeen({ ...seen, [open.id]: open.versions.length });
  useEffect(() => {
    if (seen) keep(SEEN, seen);
  }, [seen]);
  const listed = designs?.map((one) => {
    const mine = one.id === open?.id;
    const at = one.busy || (working && mine);
    return { ...one, busy: at, news: !mine && !at && seen !== null && one.versions > (seen[one.id] ?? 0) };
  });
  return { designs: listed ?? null, groups: all?.groups ?? [], deleted: all?.deleted_ones ?? 0, wrong, onAll: setAll };
}

/** Which version to picture. */
export const shownOf = (one: Listed) => (one.versions ? one.shown : 0);

function kept(key: string): unknown {
  try {
    return JSON.parse(window.localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function keep(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Then it is as at the first start next time.
  }
}
