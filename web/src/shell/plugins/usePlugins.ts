import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client";
import type { Plugin } from "../../api/types";
import { said } from "../../state";

export type Wanted = { name: string } | { repo: string };

export const goesOn = (plugin: Plugin) => plugin.job !== null && plugin.job.state !== "failed";

/**
 * The plugins as the server has them. What goes on with one belongs to the server as well, so whoever leaves the page and comes back,
 * loads it again or opens a second window sees the same. While something is fetched the page asks again twice a second, and `calm` asks only then.
 */
export function usePlugins(onChanged: () => void, calm = false) {
  const [plugins, setPlugins] = useState<Plugin[] | null>(null);
  const [wrong, setWrong] = useState("");
  /** What ended while one was looking, so that its card can say so. */
  const [ended, setEnded] = useState<ReadonlySet<string>>(new Set());
  const busy = plugins?.some(goesOn) ?? false;

  const put = useCallback((now: Plugin[]) => {
    setWrong("");
    setPlugins((before) => {
      const over = now.filter((one) => one.installed && !one.job && before?.some((was) => was.name === one.name && goesOn(was)));
      if (over.length) setEnded((all) => new Set([...all, ...over.map((one) => one.name)]));
      return now;
    });
  }, []);
  const read = useCallback(() => api.plugins().then((answer) => put(answer.plugins), (error: unknown) => setWrong(said(error))), [put]);

  useEffect(() => {
    void read();
    const timer = busy || !calm ? window.setInterval(() => void read(), busy ? 500 : 4000) : undefined;
    window.addEventListener("focus", read);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", read);
    };
  }, [read, busy, calm]);
  useEffect(onChanged, [busy]); // eslint-disable-line react-hooks/exhaustive-deps -- the list at the left hears when it begins and when it ends

  const work = async (does: () => Promise<{ plugins: Plugin[] }>) => {
    try {
      put((await does()).plugins);
      return "";
    } catch (error) {
      setWrong(said(error));
      return said(error);
    }
  };
  return {
    plugins,
    wrong,
    ended,
    read,
    install: (what: Wanted) => work(() => api.install(what)),
    stop: (name: string) => work(() => api.stopPlugin(name)),
    remove: (name: string) => work(() => api.remove(name)),
    turn: (name: string, on: boolean) => work(() => api.switchPlugin(name, on)),
    allow: (plugin: Plugin, yes: boolean) => work(() => api.allow(plugin.name, yes, plugin.programs.map((one) => one.starts))),
  };
}

export type Does = Omit<ReturnType<typeof usePlugins>, "plugins" | "wrong" | "read">;
