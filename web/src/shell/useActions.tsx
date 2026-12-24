import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { AllDesigns, Version } from "../api/types";
import { IconButton } from "../components/Icon";
import { saveFile, saveStep } from "../components/SaveStep";
import { nameOf, same, type Where } from "../explorer/where";
import { keep, kept } from "../lib/kept";
import { said } from "../state";
import type { Listed } from "./useShell";

/** So long one can take it back with one press. After that it still lies under Deleted. */
const UNDO_SECONDS = 10;

const LAST = "open-maker.last";
/** The design that was opened last, also when a new one is being begun now. */
export const lastOpen = () => {
  const last = kept(LAST);
  return typeof last === "string" ? last : null;
};

export type FileKind = "3mf" | "stl" | "step";

/** What one can do with designs, from the list, from My projects and from the bar over an open one. */
export interface Actions {
  open: (one: Listed) => void;
  rename: (one: Listed, title: string) => Promise<void>;
  duplicate: (one: Listed) => void;
  put: (ones: Listed[], to: Where) => void;
  /** Into a folder that is made for them, where the first one lies. `false`: that could not be done, and it says why. */
  putNew: (ones: Listed[], name: string) => Promise<boolean>;
  show: (one: Listed) => void;
  save: (ones: Listed[], kind: FileKind) => void;
  archive: (ones: Listed[], archived: boolean) => void;
  delete: (ones: Listed[]) => void;
}

interface Told {
  says: string;
  undo?: () => Promise<AllDesigns>;
  bad?: boolean;
  /** It is still going on, so this stays until there is something else to say. */
  going?: boolean;
}

interface Around {
  /** The design that is on the screen. */
  open: string | null;
  onAll: (all: AllDesigns) => void;
  onOpen: (design: string) => void;
  /** The open one is deleted. */
  onGone: () => void;
  onRename: (title: string) => Promise<unknown>;
  /** What was changed on the open one becomes a version. Nothing comes back when it could not be done, and why is said elsewhere. */
  onSave: () => Promise<Version | null>;
}

export function useActions({ open, onAll, onOpen, onGone, onRename, onSave }: Around) {
  const [told, setTold] = useState<Told | null>(null);
  const opens = useRef(onOpen); // Undo comes later, when another design is on the screen
  useEffect(() => {
    opens.current = onOpen;
  });
  useEffect(() => {
    if (open) keep(LAST, open);
  }, [open]);
  useEffect(() => {
    if (!told || told.bad || told.going) return;
    const timer = window.setTimeout(() => setTold(null), UNDO_SECONDS * 1000);
    return () => window.clearTimeout(timer);
  }, [told]);

  const attempt = async (work: () => Promise<AllDesigns | void>) => {
    try {
      setTold(null);
      const all = await work();
      if (all) onAll(all);
      return true;
    } catch (error) {
      setTold({ says: said(error), bad: true });
      api.designs().then(onAll, () => undefined); // with several at once, the first ones may be done
      return false;
    }
  };
  /** The version to take along: the one that is on the screen, or was when the design was left. */
  const last = async (one: Listed) => (one.id === open ? (await onSave())?.number : (await api.settle(one.id)).number);
  const does: Actions = {
    open: (one) => onOpen(one.id),
    rename: async (one, title) => {
      await attempt(async () => {
        await (one.id === open ? onRename(title) : api.rename(one.id, title));
        return api.designs();
      });
    },
    duplicate: (one) => void attempt(async () => (one.versions && !(await last(one)) ? undefined : api.duplicate(one.id))),
    put: (ones, to) => {
      const moves = ones.filter((one) => !same(one, to));
      const [first] = moves;
      if (!first) return;
      const ids = moves.map((one) => one.id);
      void attempt(async () => {
        if (first.root !== to.root) setTold({ says: `Moving ${moves.length === 1 ? `“${first.title}”` : `${moves.length} designs`}. To another disk it may take a moment.`, going: true });
        const all = await api.put(ids, to);
        const back = moves.every((one) => same(one, first)) ? () => api.put(ids, first) : undefined;
        setTold({ says: `${named(moves)} in “${nameOf(to, all.roots)}” now.`, ...(back ? { undo: back } : {}) });
        return all;
      });
    },
    putNew: (ones, name) => attempt(async () => {
      const { root, path } = ones[0]!;
      const made = await api.newFolder({ root, path }, name);
      return api.put(ones.map((one) => one.id), { root, path: made.path });
    }),
    show: (one) => void attempt(async () => void (await api.folder(one.id))),
    save: (ones, kind) => void attempt(async () => {
      for (const one of ones.filter((one) => one.shown)) {
        const number = await last(one);
        if (!number) return;
        if (kind === "step") await saveStep(one.id, number);
        else saveFile(`/api/designs/${one.id}/${number}.${kind}`);
        await new Promise((then) => window.setTimeout(then, ones.length > 1 ? 300 : 0)); // a browser takes them one after the other
      }
    }),
    archive: (ones, archived) => {
      const changes = ones.filter((one) => one.archived !== archived); // or Undo would bring back what lay there before
      if (!changes.length) return;
      const ids = changes.map((one) => one.id);
      void attempt(async () => {
        const all = await api.archive(ids, archived);
        if (archived) setTold({ says: `${named(changes)} archived.`, undo: () => api.archive(ids, false) });
        return all;
      });
    },
    delete: (ones) => void attempt(async () => {
      const all = await api.delete(ones.map((one) => one.id));
      const mine = ones.find((one) => one.id === open);
      if (mine) onGone();
      setTold({
        says: `${named(ones)} deleted.${all.stopped ? " Your AI has stopped." : ""}`,
        undo: async () => {
          const back = await api.bringBack(all.deleted);
          if (mine && back.back.includes(mine.id)) opens.current(mine.id);
          return back;
        },
      });
      return all;
    }),
  };
  const line = told ? (
    <p className={`card news note done-now${told.bad ? " red" : ""}`} role={told.bad ? "alert" : "status"}>
      <span>{told.says}</span>
      {told.undo ? <button type="button" className="link" onClick={() => void attempt(told.undo!)}>Undo</button> : null}
      <IconButton icon="close" label="Close" onClick={() => setTold(null)} />
    </p>
  ) : null;
  return { does, line, hush: () => setTold(null) };
}

const named = (ones: Listed[]) => (ones.length === 1 ? `“${ones[0]!.title}” is` : `${ones.length} designs are`);
