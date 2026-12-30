import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Health } from "../api/types";
import type { Folders } from "../explorer/useFolders";
import { useEscape } from "../lib/keyboard";
import { canSignIn, opensSignIn } from "../lib/signIn";
import { useMe, useWaitsForMe } from "../lib/me";
import { LookSwitch } from "../start/LookSwitch";
import { CreditActions } from "../components/Credits";
import { inCredits } from "../components/PickIncluded";
import { allLeft } from "../lib/credits";
import { AccountRow } from "./Account";
import { DesignMenu, Rename } from "./DesignMenu";
import { byRightButton } from "./More";
import { onWebsite, PRICING, SHOP, type Place, type Section } from "./places";
import { Relaunch, type Relaunches } from "./Relaunch";
import { Sign, Soon, type SignName } from "./signs";
import { Thumb } from "./Thumb";
import type { Actions } from "./useActions";
import { shownOf, type Listed, type Shell } from "./useShell";

const LAST = 7;

interface SidebarProps {
  shell: Shell;
  place: Place;
  health: Health | null;
  designs: Listed[] | null;
  folders: Folders;
  /** The design that is on the screen. */
  open: string | null;
  does: Actions;
  onNew: () => void;
  onOpen: (design: string) => void;
  onGo: (place: Place) => void;
  onSettings: (section?: Section) => void;
  /** In the app: out of Open Maker. */
  onSignedOut?: () => void;
  /** A new version that waits for a new start. */
  relaunches?: Relaunches;
}

/** The list at the left: everything one can go to. All of it opens in this window, only the shop is our website. */
export function Sidebar({ shell: { folded, over, onFold }, place, health, designs, folders, open, does, onNew, onOpen, onGo, onSettings, onSignedOut, relaunches }: SidebarProps) {
  const list = useRef<HTMLElement>(null);
  const me = useMe();
  const balance = allLeft(health?.left, me);
  const known = [me !== null, useWaitsForMe()].some(Boolean);
  const [renaming, setRenaming] = useState<string | null>(null);
  const recent = designs?.filter((one) => !one.archived).slice(0, LAST) ?? [];
  const called = over && !folded;
  useEscape(onFold, called);
  useEffect(() => {
    if (!called) return;
    list.current?.focus();
    const press = (event: PointerEvent) => {
      if (!list.current?.contains(event.target as Node)) onFold();
    };
    document.addEventListener("pointerdown", press);
    return () => document.removeEventListener("pointerdown", press);
  }, [called, onFold]);
  if (folded) return null;

  const then = (go: () => void) => () => {
    go();
    if (over) onFold();
  };
  const row = (name: SignName, says: string, here: boolean, go: () => void, more?: ReactNode) => (
    <button type="button" aria-current={here ? "page" : undefined} onClick={then(go)}><Sign name={name} /> <span>{says}</span> {more}</button>
  );
  return (
    <nav className="list" data-over={over || undefined} aria-label="Open Maker" tabIndex={-1} ref={list}>
      <div className="places">
        {row("new", "New design", place === "make" && !open, onNew)}
        {row("designs", "My projects", place === "designs", () => onGo("designs"))}
        {health && !health.hosted ? row("print", "Print", place === "print", () => onGo("print")) : null}
        {row("plugins", "Plugins", place === "plugins", () => onGo("plugins"), health?.plugins_busy ? <i className="fetches" role="status" aria-label="Fetching" data-hint="A plugin is being fetched" /> : undefined)}
        {row("community", "Community", place === "community", () => onGo("community"), <Soon />)}
        <a href={SHOP} target="_blank" rel="noopener noreferrer" data-hint="Our website, in your browser"><Sign name="shop" /> <span>Shop</span> <Sign name="out" size="small" /></a>
      </div>
      {recent.length ? (
        <>
          <h2 className="list-head" id="recent">Recent</h2>
          <ul className="last" aria-labelledby="recent">
            {recent.map((one) => (
              <li key={one.id} onContextMenu={byRightButton}>
                {renaming === one.id ? <Rename name={one.title} onName={(name) => does.rename(one, name)} onDone={() => setRenaming(null)} /> : <button type="button" aria-current={place === "make" && one.id === open ? "page" : undefined} data-hint={one.title} onClick={then(() => onOpen(one.id))}>
                  <Thumb design={one.id} number={shownOf(one)} /> <span>{one.title}</span> <State of={one} />
                </button>}
                <DesignMenu one={one} folders={folders} does={does} here={place === "make" && one.id === open} onRename={() => setRenaming(one.id)} />
              </li>
            ))}
          </ul>
        </>
      ) : null}
      <div className="end">
        {relaunches ? <Relaunch of={relaunches} /> : null}
        {health?.account && me?.sells ? (
          <div className="sidebar-credits">
            {balance === undefined ? null : <span className="credit-balance">{inCredits(balance)} left</span>}
            <CreditActions href={onWebsite(health.account, PRICING)} />
          </div>
        ) : null}
        {health?.account && known ? <AccountRow onSignedOut={onSignedOut} health={health} onSettings={onSettings} onGone={() => over && onFold()} /> : (
          <>
            <div className="last-row">
              {row("settings", "Settings", false, () => onSettings())}
              <LookSwitch />
            </div>
            {canSignIn(health) ? (
              <button type="button" className="sign-in-button" onClick={then(opensSignIn)}><Sign name="account" /> Sign in for credits</button>
            ) : null}
            {health?.account ? <a href={health.account.out}><Sign name="account" /> <span>Account</span></a> : null}
          </>
        )}
      </div>
    </nav>
  );
}

/** What goes on with a design while one is elsewhere, in a word. */
export function State({ of: one }: { of: Listed }) {
  if (one.busy) return <em className="state">Drawing</em>;
  return one.news ? <em className="state" data-new>New</em> : null;
}
