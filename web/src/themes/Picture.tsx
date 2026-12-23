import { memo, useId, useMemo, type CSSProperties } from "react";
import type { Colours, Look } from "./theme";
import { workOut } from "./work-out";

/**
 * The window in small, painted in the colours of a theme: the list, the card with its large line, the box in the lamp's light, and a
 * slider. It is drawn with the same names that the page uses, so it shows what one gets.
 */
export const Picture = memo(function Picture({ colours, look, more }: { colours: Colours; look: Look; more?: Record<string, string> | undefined }) {
  const vars = useMemo(() => ({ ...workOut(colours, look).vars, ...more }) as CSSProperties, [colours, look, more]);
  const glow = useId();
  return (
    <svg className="theme-picture" style={vars} data-night={look === "dark" || undefined} viewBox="0 0 200 128" aria-hidden="true">
      <defs>
        <linearGradient id={glow} gradientUnits="userSpaceOnUse" x1="0" y1="48" x2="0" y2="86">
          <stop offset="0" stopColor="var(--lamp)" stopOpacity="0.95" />
          <stop offset="1" stopColor="var(--lamp)" stopOpacity="0.1" />
        </linearGradient>
      </defs>
      <rect width="200" height="128" fill="var(--ground)" />
      <circle cx="14" cy="13" r="5.4" fill="var(--sun-halo)" />
      <circle cx="14" cy="13" r="3.6" fill="var(--sun)" />
      <rect x="24" y="11.2" width="22" height="3.6" rx="1.8" fill="var(--soft)" />
      <rect x="14" y="30.2" width="24" height="3.6" rx="1.8" fill="var(--ink)" />
      <rect x="8" y="43" width="44" height="12" rx="4" fill="var(--on)" />
      {[29, 22, 26].map((wide, row) => <rect key={row} x="14" y={47.2 + row * 13} width={wide} height="3.6" rx="1.8" fill="var(--body)" />)}
      <rect x="58" y="8" width="134" height="112" rx="8" fill="var(--paper)" />
      <rect x="85" y="24" width="80" height="8.4" rx="4.2" fill="var(--headline)" />
      <rect x="84" y="50" width="96" height="30" rx="8" fill="var(--box-ground)" />
      <path className="glow" d="M91.5 47.5 78 85.500H124L101.5 45.500Z" fill={`url(#${glow})`} />
      <rect x="92" y="58" width="42" height="3.6" rx="1.8" fill="var(--soft)" />
      <g fill="none" stroke="var(--pen)" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
        <path d="M66 80V77.500Q66 76 67.5 76H76.500Q78 76 78 77.500V80Z" fill="var(--sketch-paper)" />
        <path d="M72 76 74 53 88 43" />
        <path d="M87 41.5 91.2 38.200Q93.5 36.8 95.6 38.800L102 45.5 91.5 48Z" fill="var(--sketch-paper)" />
      </g>
      <circle cx="171" cy="71" r="5.6" fill="var(--forest)" />
      <path d="M171 73.800V68.600M168.8 70.6 171 68.4 173.2 70.6" fill="none" stroke="var(--on-forest)" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
      <rect x="84" y="99" width="96" height="3" rx="1.5" fill="var(--groove)" />
      <rect className="so-far" x="84" y="99" width="58" height="3" rx="1.5" fill="var(--olive)" />
      <circle className="knob" cx="142" cy="100.5" r="5.2" fill="var(--olive)" />
    </svg>
  );
});
