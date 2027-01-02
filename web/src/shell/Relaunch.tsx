import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Health } from "../api/types";
import { keepTyped } from "../lib/typed";
import { said } from "../state";
import { NEWEST } from "./places";
import { Sign } from "./signs";

/** Longer than a start takes. Then something went wrong, and the next start brings the version before back. */
const LONG = 40_000;

export interface NewVersion {
  version: string;
  what: string[];
}

export interface Relaunches {
  /** A new version that has been tried, and that the next start takes. */
  ready: NewVersion | null;
  /** A new version that this app can't take, on Windows: it needs a new app, which one gets by hand. */
  needsApp: NewVersion | null;
  /** Somebody asked for it, and what it does since then. */
  says: string | null;
  go: () => void;
}

/**
 * A new version comes from two sides. Open Maker puts its own in place, and starts again by itself. The app brings Open Maker
 * along, so it tells the page with the event `open-maker-update` when a new app is ready, and hears `open-maker:relaunch`.
 */
export function useRelaunch(health: Health | null, ai: boolean, onChanged: () => void, slicing = false): Relaunches {
  const busy = ai || slicing;
  const [app, setApp] = useState<NewVersion | null>(null);
  const [asked, setAsked] = useState(false);
  const [wrong, setWrong] = useState<string | null>(null);
  const [late, setLate] = useState(false);
  const update = health?.update;
  const newer = update?.version ? { version: update.version, what: update.what } : null;
  const going = asked || update?.state === "relaunching";
  useEffect(() => {
    const told = (event: Event) => setApp((event as CustomEvent<NewVersion | null>).detail);
    window.addEventListener("open-maker-update", told);
    return () => window.removeEventListener("open-maker-update", told);
  }, []);
  useEffect(() => {
    if (!app || !asked || busy) return; // an app would end what it is at, so the page waits
    keepTyped();
    window.open("open-maker:relaunch");
  }, [app, asked, busy]);
  useEffect(() => {
    if (!going || busy) return;
    const timer = window.setTimeout(() => setLate(true), LONG);
    return () => window.clearTimeout(timer);
  }, [going, busy]);
  const go = () => {
    setAsked(true);
    setWrong(null);
    if (!app) api.relaunch().then(onChanged, (error: unknown) => { setAsked(false); setWrong(said(error)); });
  };
  return {
    ready: app ?? (update?.state === "ready" || update?.state === "relaunching" ? newer : null),
    needsApp: update?.state === "new-app" ? newer : null,
    says: wrong ?? (!going ? null : ai ? "As soon as your AI is done" : slicing ? "As soon as the slice is done" : late ? "Please start Open Maker once more" : "Starting again"),
    go,
  };
}

/** The quiet card at the end of the list. */
export function Relaunch({ of: { ready, needsApp, says, go } }: { of: Relaunches }) {
  if (!ready) return needsApp ? (
    <a className="relaunch" href={NEWEST} target="_blank" rel="noopener noreferrer" data-hint={needsApp.what.join("\n") || undefined}>
      <span><b>Get the new app</b><small>Version {needsApp.version} needs it once</small></span>
      <Sign name="out" />
    </a>
  ) : null;
  return (
    <button type="button" className="relaunch" data-hint={ready.what.join("\n") || undefined} disabled={says === "Starting again" || says?.startsWith("As soon as")} onClick={go}>
      <span><b>Relaunch to update</b><small role="status">{says ?? `Version ${ready.version} is ready`}</small></span>
      <Sign name="go" />
    </button>
  );
}
