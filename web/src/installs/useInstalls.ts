import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Program } from "../api/types";
import { said } from "../state";

export const atWork = ({ job }: Program) => job !== null && job.state !== "failed";

/** What Open Maker can install here, as the server has it. Whoever comes back sees how far it is. While something goes on the page asks twice a second. */
export function useInstalls(onDone?: () => void) {
  const [programs, setPrograms] = useState<Program[] | null>(null);
  const [wrong, setWrong] = useState("");
  const busy = programs?.some(atWork) ?? false;
  const done = useRef(onDone);
  const before = useRef(busy);
  useEffect(() => {
    done.current = onDone;
  }, [onDone]);

  const put = useCallback(({ installs }: { installs: Program[] }) => {
    setWrong("");
    setPrograms(installs);
  }, []);
  useEffect(() => {
    const read = () => void api.installs().then(put, () => setPrograms((before) => before ?? [])); // then the links to the makers' pages are there
    read();
    const timer = busy ? window.setInterval(read, 500) : undefined;
    window.addEventListener("focus", read);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", read);
    };
  }, [busy, put]);
  useEffect(() => {
    if (before.current && !busy) done.current?.();
    before.current = busy;
  }, [busy]);

  const ask = (what: "start" | "stop" | "remove" | "sign-in") => (id: string) => void api.installing(what, id).then(put, (error: unknown) => setWrong(said(error)));
  return { programs: programs ?? [], read: programs !== null, wrong, start: ask("start"), stop: ask("stop"), remove: ask("remove"), signIn: ask("sign-in") };
}

export type Installs = ReturnType<typeof useInstalls>;
