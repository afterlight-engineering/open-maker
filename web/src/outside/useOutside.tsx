import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Outside } from "../api/types";
import { IconButton } from "../components/Icon";
import { useHosted } from "../lib/hosted";
import { isTyping } from "../lib/typed";
import { APP } from "../shell/words";
import "./outside.css";

/** When nobody answered, or it could not be understood. */
const AGAIN = 3000;

interface Given {
  /** The design that is on the screen. */
  open: string | null;
  /** Something goes on here that nobody should be taken out of. */
  middle: boolean;
  /** Something on the open design was changed by hand and isn't saved. */
  unsaved: boolean;
  /** Agents went on with these designs. */
  onChanged: (designs: string[]) => void;
  /** Goes to a design. Says whether that worked. */
  onOpen: (design: string) => Promise<boolean>;
}

/**
 * Agents outside, such as Claude, work in the same Open Maker (`open_maker/outside.py`). It says so as soon as something happens: the page asks, and
 * the answer waits until then. When such an agent has finished, the page goes to its design. If somebody is in the middle of something, a line says it.
 */
export function useOutside(given: Given) {
  const [ready, setReady] = useState<Outside["wish"]>(null);
  const latest = useRef(given);
  useLayoutEffect(() => {
    latest.current = given;
  });

  const hosted = useHosted();
  useEffect(() => {
    if (hosted) return; // nobody works from outside there
    const stop = new AbortController();
    // Until somebody has pressed or typed something nobody is in the middle of anything: the page has just come, with the design and the words of the last time.
    let somebody = false;
    for (const does of ["pointerdown", "keydown", "input"]) window.addEventListener(does, () => (somebody = true), { capture: true, once: true, signal: stop.signal });
    // Such as a new name for a design. It is only taken when they leave the field.
    let field: { is: EventTarget | null; said: string } = { is: null, said: "" };
    window.addEventListener("focusin", ({ target }) => (field = { is: target, said: target instanceof HTMLInputElement ? target.value : "" }), { signal: stop.signal });
    const inAField = () => document.activeElement === field.is && field.is instanceof HTMLInputElement && field.is.value !== field.said;
    const goes = async (wish: NonNullable<Outside["wish"]>) => {
      const { open, middle, unsaved, onOpen } = latest.current;
      const stays = open === wish.design ? unsaved : somebody && (middle || isTyping() || inAField());
      const went = stays ? false : open === wish.design || (await onOpen(wish.design)) || null;
      setReady(went ? null : wish);
      await api.wentThere(wish.number, went).catch(() => undefined);
    };
    void (async () => {
      let at: number | undefined;
      let last = 0;
      while (!stop.signal.aborted) {
        await inSight(stop.signal);
        const news = await api.outside(at, stop.signal).catch(() => null);
        if (stop.signal.aborted) return;
        if (typeof news?.at !== "number") {
          await new Promise((then) => window.setTimeout(then, AGAIN));
          continue;
        }
        at = news.at;
        if (news.changed.length) latest.current.onChanged(news.changed);
        if (!news.wish || news.wish.number === last) continue;
        last = news.wish.number;
        void goes(news.wish);
      }
    })();
    return () => stop.abort();
  }, [hosted]);

  const line = ready ? (
    <p className="card news note outside" role="status">
      <span>{ready.by} made “{ready.title}”.</span>
      <button type="button" className="link" onClick={() => { setReady(null); void given.onOpen(ready.design); }}>Open it</button>
      <IconButton icon="close" label="Close" onClick={() => setReady(null)} />
    </p>
  ) : null;
  return { line };
}

/** A browser has only a few lines to one address, and a page in a tab behind others doesn't need one of them. The app has one page, and always listens. */
const inSight = (signal: AbortSignal) =>
  APP || !document.hidden
    ? Promise.resolve()
    : new Promise<void>((then) => {
        document.addEventListener("visibilitychange", () => then(), { once: true, signal });
        signal.addEventListener("abort", () => then());
      });
