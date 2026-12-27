import { useEffect, useRef, useState } from "react";
import type { Listed } from "./useShell";

const WANTED = "open-maker.notices";
const can = () => typeof Notification !== "undefined";

function wanted(): boolean {
  try {
    return can() && Notification.permission === "granted" && window.localStorage.getItem(WANTED) === "yes";
  } catch {
    return false;
  }
}

/** Says through the system that an AI is done with a design, when the window isn't in front and one asked for it. */
export function useNotices(designs: Listed[] | null, onOpen: (design: string) => void) {
  const before = useRef(new Map<string, number>()); // those that were worked on, and how many versions each had
  useEffect(() => {
    if (!designs) return;
    for (const { id, title, busy, versions } of designs) {
      const had = before.current.get(id);
      if (had === undefined || busy || document.hasFocus() || !wanted()) continue;
      const notice = new Notification(title, { body: versions > had ? `Version ${versions} is ready.` : "Your AI is done, without a new version.", tag: id });
      notice.onclick = () => {
        window.focus();
        onOpen(id);
      };
    }
    const now = designs.filter((one) => one.busy).map((one) => [one.id, before.current.get(one.id) ?? one.versions] as const);
    before.current = new Map(now);
  }, [designs, onOpen]);
}

/** The switch for it, in the settings. */
export function Notices() {
  const [on, setOn] = useState(wanted);
  const [refused, setRefused] = useState(false);
  if (!can()) return <p>This browser can’t show notifications.</p>;
  const change = async (yes: boolean) => {
    const may = !yes || (await Notification.requestPermission()) === "granted";
    setRefused(!may);
    try {
      window.localStorage.setItem(WANTED, yes && may ? "yes" : "no");
    } catch {
      // Then it is off again next time.
    }
    setOn(yes && may);
  };
  return (
    <label className="switch">
      <input type="checkbox" checked={on} onChange={(event) => void change(event.target.checked)} />
      <span>
        Tell me when a design is ready
        <span className="hint">{refused ? "Notifications from Open Maker are not allowed on this computer. Allow them in its settings, and try again." : "With a notification of your computer, only while this window isn’t in front. It goes on drawing in any case."}</span>
      </span>
    </label>
  );
}
