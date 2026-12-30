import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { AllDesigns, Version } from "../api/types";
import { IconButton } from "../components/Icon";
import { saveFile, saveStep } from "../components/SaveStep";
import { nameOf, same, type Where } from "../explorer/where";
import { keep, kept } from "../lib/kept";
import { said } from "../state";
import type { Listed } from "./useShell";
import { below } from "../lib/below";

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
  /** `from`: where all of them lay, so that Undo can put back those that went. `back`: that is what it does now, and nobody needs to be told. */
  const move = async (ones: Listed[], to: Where, from?: Where, back = false) => {
    const all = await api.put(ones.map((one) => one.id), to);
    const gone = ones.filter((one) => all.moved.includes(one.id));
    const undo = from ? { undo: () => move(gone, from, undefined, true) } : {};
    if (all.trouble) setTold({ says: halfWay(ones, all, nameOf(to, all.roots)), bad: true, ...undo });
    else if (!back) setTold({ says: `${named(ones)} in “${nameOf(to, all.roots)}” now.`, ...undo });
    return all;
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
    duplicate: (one) => void attempt(async () => {
      if (one.versions && !(await last(one))) return;
      const made = await api.duplicate(one.id);
      opens.current(made.design);
      return made;
    }),
    put: (ones, to) => {
      const moves = ones.filter((one) => !same(one, to));
      const [first] = moves;
      if (!first) return;
      void attempt(async () => {
        if (first.root !== to.root) setTold({ says: `Moving ${moves.length === 1 ? `“${first.title}”` : `${moves.length} designs`}. To another disk it may take a moment.`, going: true });
        return move(moves, to, moves.every((one) => same(one, first)) ? first : undefined);
      });
    },
    putNew: (ones, name) => attempt(async () => {
      const { root, path } = ones[0]!;
      const made = await api.newFolder({ root, path }, name);
      const all = await api.put(ones.map((one) => one.id), { root, path: made.path });
      if (all.trouble) setTold({ says: halfWay(ones, all, name), bad: true });
      return all;
    }),
    show: (one) => void attempt(async () => void (await api.folder(one.id))),
    save: (ones, kind) => void attempt(async () => {
      for (const one of ones.filter((one) => one.shown)) {
        const number = await last(one);
        if (!number) return;
        if (kind === "step") await saveStep(one.id, number);
        else saveFile(below(`/api/designs/${one.id}/${number}.${kind}`));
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
      const removed = all.removed;
      const gone = removed ? ones.filter((one) => removed.includes(one.id)) : ones;
      const mine = gone.find((one) => one.id === open);
      if (mine) onGone();
      setTold({
        says: `${named(gone)} deleted.${all.trouble ? " " + all.trouble + " No other designs were deleted." : ""}${all.stopped ? " Your AI has stopped." : ""}`,
        bad: !!all.trouble,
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

/** Which ones have gone, by their names as long as there are few, when one of them couldn’t. */
function halfWay(ones: Listed[], { moved, trouble }: { moved: string[]; trouble: string }, where: string) {
  const names = ones.filter((one) => moved.includes(one.id)).map((one) => `“${one.title}”`);
  const [some, rest] = names.length > 4 ? [names.slice(0, 3), `${names.length - 3} more`] : [names.slice(0, -1), names.at(-1)];
  const all = names.length === 1 ? `${names[0]} is` : `${some.join(", ")} and ${rest} are`;
  return `${all} in “${where}” now, and the rest is where it was. ${trouble}`;
}

const named = (ones: Listed[]) => (ones.length === 1 ? `“${ones[0]!.title}” is` : `${ones.length} designs are`);
