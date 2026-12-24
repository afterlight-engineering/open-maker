import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { AllDesigns, Version } from "../api/types";
import { IconButton } from "../components/Icon";
import { saveFile, saveStep } from "../components/SaveStep";
import { said } from "../state";
import type { Listed } from "./useShell";

/** So long one can take it back with one press. After that it still lies under Deleted. */
const UNDO_SECONDS = 10;

export type FileKind = "3mf" | "stl" | "step";

/** What one can do with designs, from the list, from My designs and from the bar over an open one. */
export interface Actions {
  open: (one: Listed) => void;
  rename: (one: Listed, title: string) => Promise<void>;
  duplicate: (one: Listed) => void;
  put: (ones: Listed[], group: string | null) => void;
  /** Into a folder that is made for them. `false`: that could not be done, and it says why. */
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
    if (!told || told.bad) return;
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
    put: (ones, group) => void attempt(() => each(ones.filter((one) => one.group !== group), (one) => api.put(one.id, group))),
    putNew: (ones, name) => attempt(async () => {
      const all = await api.newGroup(name);
      return (await each(ones, (one) => api.put(one.id, all.group))) ?? all;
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
    archive: (ones, archived) => void attempt(async () => {
      const ids = ones.map((one) => one.id);
      const all = await api.archive(ids, archived);
      if (archived) setTold({ says: `${named(ones)} archived.`, undo: () => api.archive(ids, false) });
      return all;
    }),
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

/** One after the other, and what the server said last. */
async function each(ones: Listed[], work: (one: Listed) => Promise<AllDesigns>) {
  let all: AllDesigns | undefined;
  for (const one of ones) all = await work(one);
  return all;
}
