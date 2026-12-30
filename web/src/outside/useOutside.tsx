import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, ask } from "../api/client";
import type { AgentReview } from "../printing/AgentReview";
import type { Outside } from "../api/types";
import { IconButton } from "../components/Icon";
import { useHosted } from "../lib/hosted";
import { isTyping } from "../lib/typed";
import { APP } from "../shell/words";
import "./outside.css";

type Wish = NonNullable<Outside["wish"]>;
type Notice = { wish: Wish; open: () => void };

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
  onOpen: (design: string, expected?: number) => Promise<boolean>;
  printBusy?: boolean;
  reviewBlocked?: boolean;
  onReview?: (review: AgentReview, inspected: (loaded: boolean) => void) => void;
}

/**
 * Agents outside, such as Claude, work in the same Open Maker (`open_maker/outside.py`). It says so as soon as something happens: the page asks, and
 * the answer waits until then. When such an agent has finished, the page goes to its design. If somebody is in the middle of something, a line says it.
 */
export function useOutside(given: Given) {
  const [queue, setQueue] = useState<Notice[]>([]);
  const [opening, setOpening] = useState(false);
  const [problem, setProblem] = useState("");
  const latest = useRef(given);
  const notices = useRef(queue);
  useLayoutEffect(() => {
    latest.current = given;
    notices.current = queue;
  });
  const dismiss = (wish: Wish) => setQueue(all => all.filter(item => item.wish !== wish));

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
    const { signal } = stop;
    const blocked = () => latest.current.middle || latest.current.unsaved || latest.current.reviewBlocked;
    const busy = () => blocked() || latest.current.printBusy || isTyping() || inAField() || notices.current.length > 0;
    const reviewSlice = async (wish: Wish) => {
      // A tab with work in progress gives an idle tab a chance to answer first.
      if (busy()) await new Promise(done => setTimeout(done, 300));
      if (signal.aborted) return;
      const claim = await ask<{ claimed: boolean }>("/api/outside", { claim: wish.number }, signal).catch(() => null);
      if (!claim?.claimed || signal.aborted) return;
      let replied = false;
      const reply = (went: boolean | null) => {
        if (signal.aborted || replied) return;
        replied = true;
        void api.wentThere(wish.number, went).catch(() => undefined);
      };
      const later = () => {
        // Keep each claimed review with its own callback. Only the server retains the files.
        if (!notices.current.some(item => item.wish.review === wish.review)) {
          if (notices.current.length >= 32) return reply(null);
          setQueue(all => [...all, { wish, open: () => void show(true) }]);
        }
        reply(false);
      };
      const show = async (manual: boolean) => {
        if (signal.aborted) return;
        const before = latest.current.open;
        const waiting = () => manual ? blocked() : busy();
        if (waiting()) return later();
        setOpening(true);
        try {
          const data = await ask<AgentReview>("/api/printing/review", { design: wish.design, review: wish.review }, signal);
          if (signal.aborted) return;
          if (waiting() || (latest.current.open !== before && latest.current.open !== wish.design)) return later();
          if (data.design !== wish.design || !data.files.length || !data.arrangement?.size?.length || !latest.current.onReview) throw new Error();
          if (!await latest.current.onOpen(data.design, data.number)) throw new Error();
          if (signal.aborted) return;
          if (manual) dismiss(wish);
          latest.current.onReview?.(data, loaded => reply(loaded || null));
        } catch {
          if (signal.aborted) return;
          if (manual) dismiss(wish);
          reply(null);
          setProblem("Couldn’t open this slice. Check the saved design in Prepare.");
        } finally {
          if (!signal.aborted) setOpening(false);
        }
      };
      await show(false);
    };
    const goes = async (wish: Wish) => {
      if (wish.review) return reviewSlice(wish);
      const { open, middle, unsaved, onOpen } = latest.current;
      const stays = open === wish.design ? unsaved : somebody && (middle || isTyping() || inAField());
      const went = stays ? false : open === wish.design || (await onOpen(wish.design)) || null;
      setQueue(all => {
        const reviews = all.filter(item => item.wish.review);
        return went ? reviews : [...reviews, { wish, open: () => { dismiss(wish); void latest.current.onOpen(wish.design); } }];
      });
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

  const [notice] = queue;
  const ready = notice?.wish;
  const line = problem ? (
    <p className="card news note outside" role="alert">{problem}
      <IconButton icon="close" label="Close" onClick={() => setProblem("")} />
    </p>
  ) : ready ? (
    <p className="card news note outside" role="status">
      {ready.review ? <>
        <span>{ready.by} sliced “{ready.title}”.</span>
        <button type="button" className="link" disabled={opening || given.middle || given.unsaved || given.reviewBlocked} onClick={notice.open}>Review slice</button>
      </> : <>
        <span>{ready.by} made “{ready.title}”.</span>
        <button type="button" className="link" onClick={notice.open}>Open it</button>
      </>}
      {queue.length > 1 && <span>{queue.length - 1} more</span>}
      <IconButton icon="close" label="Close" disabled={opening} onClick={() => dismiss(ready)} />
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
