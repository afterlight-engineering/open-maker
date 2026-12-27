import { useEffect, useState } from "react";
import { useDoing, works } from "./doing";
import { inWords, useWaiting } from "../lib/awake";
import { isHosted } from "../lib/hosted";

const LATER = 20;
const PATIENCE = 8;
const long = (seconds: number) => (seconds < 90 ? `${seconds} seconds` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`);

/** Under it, in small words: what the AI is really doing, and after a while for how long already. */
export function Words({ style }: { style: React.CSSProperties }) {
  const { doing, says, since, first } = useDoing();
  const busy = works(doing);
  const waits = inWords(useWaiting().waits);
  if (!first || !says) return null;
  return (
    <p className="at-work" style={style} role="status">
      {waits ?? says}
      {busy ? <For since={since} /> : null}
      {doing === "drawing" ? <Slow /> : null}
    </p>
  );
}

function For({ since }: { since: number }) {
  const [begun] = useState(() => Date.now() - since * 1000);
  const [seconds, setSeconds] = useState(since);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds(Math.round((Date.now() - begun) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [begun]);
  return seconds >= LATER ? <small aria-hidden="true">{long(seconds)}</small> : null;
}

/** Right after an install the drawing library is slow once, and one should know why. */
export function Slow() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), PATIENCE * 1000);
    return () => window.clearTimeout(timer);
  }, []);
  return slow && !isHosted() ? <small>The first drawing after an install can take a minute: your computer looks through the new drawing library once.</small> : null;
}
