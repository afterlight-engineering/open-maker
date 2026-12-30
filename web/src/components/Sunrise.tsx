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
      <defs>
        <linearGradient id="dusk" x2="0" y2="1">
          <stop stopColor="var(--paper)" />
          <stop offset=".21" stopColor="var(--paper)" />
          <stop offset=".54" stopColor="#f4e0ec" />
          <stop offset=".78" stopColor="#ffcea8" />
          <stop offset="1" stopColor="#ffe8ae" />
        </linearGradient>
      </defs>
      <path fill="url(#dusk)" d="M-400 0H1120V536H-400Z" />
      <g fill="#b087ac" opacity=".55">
        <path d="M159 190q0 13 12 13-12 0-12 13 0-13-12-13 12 0 12-13M505 99q0 9 9 9-9 0-9 9 0-9-9-9 9 0 9-9M627 301q0 10 10 10-10 0-10 10 0-10-10-10 10 0 10-10" />
        <circle cx="262" cy="126" r="2" />
        <circle cx="99" cy="348" r="2" />
        <circle cx="556" cy="173" r="2.6" />
        <circle cx="451" cy="221" r="2" />
      </g>
      <g stroke="#514260" opacity=".35">
        <circle cx="360" cy="364" r="172" strokeDasharray="3 6" />
        <path d="M360 112V566 M81 364H639" strokeDasharray="1 5" />
        <path d="M351 192h18m-9-9v18 M188 355v18m-9-9h18 M532 355v18m-9-9h18" />
      </g>
      <path d="M76 364a284 75 0 0 1 568 0" transform="rotate(-24 360 364)" stroke="#514260" opacity=".62" />
      <g transform="translate(360 364) scale(11)">
        <circle r="11.7" stroke="#fff1c7" />
        <circle r="8.5" stroke="#ffe9a8" strokeWidth="3" />
        <circle r="7" fill="#ffc21a" />
      </g>
      <g transform="rotate(-24 360 364)" stroke="#514260">
        <path d="M76 364a284 75 0 0 0 568 0" opacity=".62" />
        <circle cx="644" cy="364" r="7" fill="#514260" />
        <circle cx="76" cy="364" r="4" fill="#ffe0b7" />
      </g>
      <Ridge fill="#ffb682" stroke="#db785e" drift={-1} layers={32}
        curve={(i) => `M-400 510 C-55 535 20 388 212 493 S545 ${228 + i * 4} 820 520 H1120`} />
      <Ridge fill="#e68183" stroke="#b65970" drift={2} layers={34}
        curve={(i) => `M-400 580 C-190 648 -58 ${377 + i * 3} 137 498 S415 641 555 536 S740 540 1120 610`} />
      <Ridge fill="#956699" stroke="#f6a2a2" drift={-3} layers={40}
        curve={(i) => `M-400 640 C-55 460 132 738 368 654 S597 ${452 + i * 3} 783 610 S955 678 1120 685`} />
      <Ridge fill="#404478" stroke="#928bcc" drift={4} layers={48}
        curve={(i) => `M-400 792 C-160 ${470 + i * 3} 76 ${593 + i * 2} 217 690 S506 731 639 673 S860 693 1120 756`} />
    </svg>
  );
});
