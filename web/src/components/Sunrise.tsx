import { memo } from "react";

/** Each ridge starts as one curve. Its successive layers spread out towards the viewer. */
function Ridge({ curve, fill, stroke, layers, drift }: { curve: (n: number) => string; fill: string; stroke: string; layers: number; drift: number }) {
  return (
    <g>
      <path d={curve(0) + " V1000 H-400 Z"} fill={fill} />
      <g fill="none" stroke={stroke} strokeWidth="1.3">
        {Array.from({ length: layers }, (_, i) => <path key={i} d={curve(i)} transform={`translate(${i * drift} ${i * (5 + i * 0.13)})`} />)}
      </g>
    </g>
  );
}

/** The sun of Afterlight Engineering, rising over a landscape of print layers. */
export const Sunrise = memo(function Sunrise() {
  return (
    <svg viewBox="0 0 720 900" preserveAspectRatio="xMidYMid slice" fill="none" aria-hidden="true">
      <title>Afterlight Engineering</title>
      <g stroke="var(--forest)" opacity=".35">
        <circle cx="360" cy="364" r="172" strokeDasharray="3 6" />
        <path d="M360 112V566 M81 364H639" strokeDasharray="1 5" />
        <path d="M351 192h18m-9-9v18 M188 355v18m-9-9h18 M532 355v18m-9-9h18" />
      </g>
      <path d="M76 364a284 75 0 0 1 568 0" transform="rotate(-24 360 364)" stroke="var(--forest)" opacity=".62" />
      <g transform="translate(360 364) scale(11)">
        <circle r="11.7" stroke="#fff1c7" />
        <circle r="8.5" stroke="#ffe9a8" strokeWidth="3" />
        <circle r="7" fill="#ffc21a" />
      </g>
      <g transform="rotate(-24 360 364)" stroke="var(--forest)">
        <path d="M76 364a284 75 0 0 0 568 0" opacity=".62" />
        <circle cx="644" cy="364" r="7" fill="var(--forest)" />
        <circle cx="76" cy="364" r="4" fill="var(--ground)" />
      </g>
      <Ridge fill="#d2e6d6" stroke="#8eb8a5" drift={-1} layers={32}
        curve={(i) => `M-400 510 C-55 535 20 388 212 493 S545 ${228 + i * 4} 820 520 H1120`} />
      <Ridge fill="#97cdb6" stroke="#549e85" drift={2} layers={34}
        curve={(i) => `M-400 580 C-190 648 -58 ${377 + i * 3} 137 498 S415 641 555 536 S740 540 1120 610`} />
      <Ridge fill="#388b72" stroke="#92cdb2" drift={-3} layers={40}
        curve={(i) => `M-400 640 C-55 460 132 738 368 654 S597 ${452 + i * 3} 783 610 S955 678 1120 685`} />
      <Ridge fill="#123f32" stroke="#45846c" drift={4} layers={48}
        curve={(i) => `M-400 792 C-160 ${470 + i * 3} 76 ${593 + i * 2} 217 690 S506 731 639 673 S860 693 1120 756`} />
    </svg>
  );
});
