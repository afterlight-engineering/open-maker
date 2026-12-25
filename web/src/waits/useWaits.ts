import { useEffect, useState } from "react";
import { bring, type Card } from "../bring/api";
import type { Brought } from "../bring/useBrought";
import type { Listed } from "../shell/useShell";
import type { Now } from "../state";
import { claim, giveBack, hold, takeAway, useAll, useRow, wait, without, type Waiting } from "./store";

/** What was written longer ago doesn't go off by itself: somebody opens the page the next morning, and it would cost them something. */
const AN_HOUR = 60 * 60_000;

/** What the talk shows of it, and what one can do there. */
export interface Waits {
  ones: Waiting[];
  /** What they wait for. */
  says: string;
  /** They go off in this very moment. */
  going: boolean;
  /** Present when they don't go off by themselves. */
  onNow?: (() => void) | undefined;
  /** One more, with the files that lie in the box. Not there until the design has a name of its own. */
  onAdd?: ((text: string) => void) | undefined;
  onAway: (key: string) => void;
  /** Takes it out to change it, and says what it was. Its files lie in the box again. */
  onChange: (key: string) => string;
  /** Another design with something that waits for it. */
  elsewhere: { title: string; open: () => void } | null;
}

interface Given {
  now: Now;
  /** There is an AI that could answer. */
  ready: boolean;
  brought: Brought;
  designs: Pick<Listed, "id" | "title">[] | null | undefined;
  onOpen: (design: string) => void;
  onSend: (text: string, files: Card[]) => Promise<boolean>;
}

/**
 * What somebody wrote while the AI was at work. When it is done, all of it goes off as one message, so that it is one drawing. Not when the AI
 * has asked something, was stopped or went wrong: then it stays until somebody presses. It belongs to its design, and waits until that is open.
 */
export function useWaits({ now, ready, brought, designs, onOpen, onSend }: Given): Waits {
  const design = now.design?.id ?? null;
  const leaving = now.health?.update.state === "relaunching"; // as soon as the AI is done. They go off after that
  const { ones, held } = useRow(design);
  const all = useAll();
  const [looked, setLooked] = useState(() => !Object.values(all).some((row) => row.ones.some((one) => one.files.length)));
  useEffect(() => {
    if (!looked) bring.here().then(({ files }) => without(new Set(files.map(({ id }) => id))), () => undefined).finally(() => setLooked(true));
  }, [looked]);

  const last = now.talk.at(-1);
  const asks = Boolean(last?.questions?.length);
  const rests = !now.working && !now.drawing && !now.settling && !now.permission;
  const whole = ones.every((one) => one.files.every(({ id }) => id));
  const going = design !== null && ones.length > 0 && rests && ready && looked && whole && !held && !leaving && !asks && !last?.trouble && !now.trouble;

  const go = async () => {
    const mine = design ? claim(design, now.health?.message_chars ?? Infinity, now.health?.takes.files ?? Infinity) : [];
    if (!design || !mine.length) return; // another window was quicker
    const files = mine.flatMap((one) => one.files);
    brought.lend(files);
    if (!(await onSend(mine.map(({ text }) => text).join("\n\n"), files))) giveBack(design, mine);
  };
  useEffect(() => {
    if (!going || !design) return;
    if (Date.now() - ones.at(-1)!.at < AN_HOUR) void go();
    else hold(design);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once each time that it can go, with what there is then
  }, [going]);

  const other = designs?.find(({ id }) => id !== design && all[id]);
  return {
    ones,
    says: !rests || going ? "Waits until your AI is done" : leaving ? "Waits until Open Maker is back" : asks ? "Waits for your answer" : "Not sent yet",
    going,
    onNow: rests && ready && !going && !leaving ? () => void go() : undefined,
    onAdd: design ? (text) => wait(design, text, brought.take().filter(({ id }) => id)) : undefined,
    onAway: (key) => design && takeAway(design, key)?.files.forEach(({ id }) => id && void bring.remove(id).catch(() => undefined)),
    onChange: (key) => {
      const one = design ? takeAway(design, key) : undefined;
      brought.giveBack(one?.files.map((file) => ({ ...file, key: file.id || file.name })) ?? []);
      return one?.text ?? "";
    },
    elsewhere: other ? { title: other.title, open: () => onOpen(other.id) } : null,
  };
}
