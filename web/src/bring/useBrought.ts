import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { said } from "../state";
import { bring, type Card, type Kind, type Takes } from "./api";

/** A card in the box. Until the server has looked at its file it has no number of its own. */
export interface Shown extends Card {
  key: string;
  reading?: boolean;
}

export interface Brought {
  /** What goes along with the next message. */
  waiting: Shown[];
  /** The folders that the AI may look into for this design, until their card is taken away. */
  lent: Card[];
  note: string;
  /** Something is still being read: what is sent now would go without it. */
  reading: boolean;
  takes: Takes | undefined;
  add: (files: File[]) => void;
  folder: () => void;
  design: (design: string) => void;
  remove: (key: string) => void;
  say: (note: string) => void;
  /** The ones that go along. They leave the box, and come back with `giveBack` when the message could not be sent. */
  take: () => Shown[];
  /** They go now, so the AI may look into the folders among them. */
  lend: (cards: Card[]) => void;
  giveBack: (cards: Shown[]) => void;
}

export const megabytes = (bytes: number) => `${Math.round(bytes / 1_000_000)} MB`;
export const kindOf = (file: File, takes: Takes): Kind => takes.kinds[/\.([^.]+)$/.exec(file.name)?.[1]?.toLowerCase() ?? ""] ?? (/^image\/(png|jpeg|webp|heic|heif)$/.test(file.type) ? "picture" : "other");
let numbers = 0;

/** What somebody added: files by button, paste or drop, folders, and designs of their own. */
export function useBrought(takes: Takes | undefined, design: string | null): Brought {
  const [waiting, setWaiting] = useState<Shown[]>([]);
  const [lent, setLent] = useState<Card[]>([]);
  const [note, setNote] = useState("");
  const now = useRef(waiting);
  const change = useCallback((next: (cards: Shown[]) => Shown[]) => {
    now.current = next(now.current); // what is asked for right after sees it already
    setWaiting(now.current);
  }, []);

  // A folder that went along with a message belongs to its design from then on.
  useEffect(() => {
    let here = true;
    const show = (cards: Card[]) => here && setLent(cards.filter(({ kind }) => kind === "folder"));
    if (design) bring.of(design).then(({ files }) => show(files), () => show([]));
    else void Promise.resolve([]).then(show);
    return () => {
      here = false;
    };
  }, [design]);

  /** A card that stands there at once, and says more as soon as the server has looked at it. */
  const wait = useCallback((name: string, kind: Kind, looked: Promise<{ file: Card | null }>) => {
    const key = `card-${++numbers}`;
    change((cards) => [...cards, { key, id: "", name, kind, says: "Reading it", trouble: "", picture: false, reading: true }]);
    looked.then(
      ({ file }) => {
        const wanted = now.current.some((card) => card.key === key);
        if (file && !wanted) void bring.remove(file.id).catch(() => undefined); // its card was taken away meanwhile
        change((cards) => cards.flatMap((card) => (card.key !== key ? [card] : file ? [{ ...file, key }] : [])));
      },
      (error: unknown) => change((cards) => cards.map((card) => (card.key === key ? { ...card, says: "", trouble: said(error), reading: false } : card))),
    );
  }, [change]);

  return useMemo<Brought>(() => {
    /** The note, when there is no room for one more. */
    const full = () => {
      const is = takes !== undefined && now.current.length >= takes.files;
      setNote(is ? `Up to ${takes.files} files go along with one message.` : "");
      return is;
    };
    return {
      waiting,
      lent,
      note,
      takes,
      reading: waiting.some((card) => card.reading),
      add: (files) => {
        if (!takes) return;
        setNote("");
        for (const file of files) {
          if (full()) return;
          const kind = kindOf(file, takes);
          const most = takes.bytes[kind] ?? 0;
          wait(file.name || "file", kind, file.size > most ? Promise.resolve({ file: { id: "", name: file.name, kind, says: "", trouble: `It is larger than ${megabytes(most)}, so it isn’t added.`, picture: false } }) : bring.file(file));
        }
      },
      folder: () => {
        if (full()) return;
        bring.folder().then(({ file }) => file && change((cards) => [...cards, { ...file, key: file.id }]), (error: unknown) => setNote(said(error)));
      },
      design: (from) => {
        if (!full()) wait("Your design", "design", bring.design(from));
      },
      remove: (key) => {
        setNote("");
        const card = [...now.current, ...lent.map((one) => ({ ...one, key: one.id }))].find((one) => one.key === key);
        change((cards) => cards.filter((one) => one.key !== key));
        setLent((cards) => cards.filter(({ id }) => id !== key));
        if (card?.id) bring.remove(card.id).catch((error: unknown) => setNote(said(error)));
      },
      say: setNote,
      take: () => {
        const cards = now.current;
        setNote("");
        change(() => []);
        return cards;
      },
      lend: (cards) => setLent((before) => [...before, ...cards.filter(({ kind, trouble }) => kind === "folder" && !trouble)]),
      giveBack: (cards) => {
        setLent((before) => before.filter(({ id }) => !cards.some((card) => card.id === id)));
        change((more) => [...cards, ...more]);
      },
    };
  }, [change, lent, note, takes, wait, waiting]);
}
