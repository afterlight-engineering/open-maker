import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { WholeDesign } from "../api/types";
import { bring, type Card } from "../bring/api";
import type { Brought } from "../bring/useBrought";
import type { Listed } from "../shell/useShell";
import type { Now } from "../state";
import { creditSession } from "../lib/signIn";
import { claim, giveBack, hold, takeAway, useAll, useThose, wait, without, type Waiting } from "./store";

/** What was written longer ago doesn't go off by itself: somebody opens the page the next morning, and it would cost them something. */
const AN_HOUR = 60 * 60_000;
/** The server says the end of a turn in whole seconds. */
const ABOUT = 2000;

/** What the talk shows of it, and what one can do there. */
export interface Waits {
  ones: Waiting[];
  /** What those wait for that go off by themselves. */
  says: string;
  /** They go off in this very moment. */
  going: boolean;
  /** Sends all of them. Not there while the AI is at work. */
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
  /** The design is further than this window knows: its AI works for another one, or did. */
  onBehind: (whole: WholeDesign) => void;
}

/**
 * What somebody wrote while the AI was at work. When it is done, all of it goes off as one message, so that it is one drawing. Not when the AI
 * was stopped or went wrong: then it stays until somebody presses. After a question it goes with what follows the answer. It belongs to its
 * design, and waits until that is open.
 */
export function useWaits({ now, ready, brought, designs, onOpen, onSend, onBehind }: Given): Waits {
  const design = now.design?.id ?? null;
  const ones = useThose(design);
  const all = useAll();
  const [looked, setLooked] = useState(() => !Object.values(all).some((those) => those.some((one) => one.files.length)));
  useEffect(() => {
    if (!looked) bring.here().then(({ files }) => without(new Set(files.map(({ id }) => id))), () => undefined).finally(() => setLooked(true));
  }, [looked]);

  const last = now.talk.at(-1);
  const asks = Boolean(last?.questions?.length);
  const wrong = Boolean(last?.trouble);
  const rests = !now.working && !now.drawing && !now.settling && !now.permission;
  const leaving = now.health?.update.state === "relaunching"; // as soon as the AI is done. They go off after that
  const session = creditSession(now.health);
  const free = ones.filter((one) => !one.held && one.session === session);
  const whole = free.every((one) => one.files.every(({ id }) => id));
  const going = design !== null && free.length > 0 && rests && ready && looked && whole && !leaving && !asks && !wrong && !now.trouble;
  /** Whether it still holds after a wait, and for which design. */
  const latest = useRef<{ design: string; session?: string } | null>(null);
  useLayoutEffect(() => {
    latest.current = going ? { design, session } : null;
  });

  const send = async (held: boolean) => {
    const mine = design ? claim(design, now.health?.message_chars ?? Infinity, now.health?.takes.files ?? Infinity, held, session) : [];
    if (!design || !mine.length) return; // another window was quicker
    const files = mine.flatMap((one) => one.files);
    brought.lend(files);
    if (!(await onSend(mine.map(({ text }) => text).join("\n\n"), files))) giveBack(design, mine);
  };
  /** Nobody presses for this one. So the server is asked first how it stands: another window may have gone on, or Open Maker ended in the middle. */
  const goByItself = async () => {
    const there = design && (await api.open(design).catch(() => null));
    if (!design || latest.current?.design !== design || latest.current.session !== session) return;
    if (!there) return hold(design);
    if (there.busy || there.version?.number !== now.version?.number || there.talk.length !== now.talk.length) return onBehind(there);
    // Only what was written during a turn that came to its end. After a power cut nobody knows what became of the message before.
    const ended = Date.parse(there.talk.at(-1)?.at ?? "") + ABOUT;
    hold(design, (one) => !(one.at < ended && Date.now() - one.at < AN_HOUR));
    void send(false);
  };
  useEffect(() => {
    if (going) void goByItself();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once each time that it can go, and again when this window has caught up
  }, [going, session, now.version?.number, now.talk.length]);
  useEffect(() => {
    if (design && rests && wrong && free.length) hold(design);
  }, [design, rests, wrong, free.length]);

  const other = designs?.find(({ id }) => id !== design && all[id]);
  return {
    ones,
    says: !rests || going ? "Waits until your AI is done" : leaving ? "Waits until Open Maker is back" : asks ? "Waits for your answer" : "Not sent yet",
    going,
    onNow: rests && ready && !going && !leaving ? () => void send(true) : undefined,
    onAdd: design ? (text) => wait(design, text, brought.take().filter(({ id }) => id), session) : undefined,
    onAway: (key) => design && takeAway(design, key)?.files.forEach(({ id }) => id && void bring.remove(id).catch(() => undefined)),
    onChange: (key) => {
      const one = design ? takeAway(design, key) : undefined;
      brought.giveBack(one?.files.map((file) => ({ ...file, key: file.id || file.name })) ?? []);
      return one?.text ?? "";
    },
    elsewhere: other ? { title: other.title, open: () => onOpen(other.id) } : null,
  };
}
