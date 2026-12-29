import { useId, useState } from "react";
import { below } from "../lib/below";
import type { PrintDevice } from "./devices";

const ink = "#202834";
const steel = "#bbc6cf";
const floor = "matrix(1 0 .46 -.47 0 0)";
const side = "matrix(.46 -.47 0 1 0 0)";
const at = (x: number, z: number, y: number) => `translate(${x + .46 * z} ${-.47 * z - y})`;

/** Front, lit top and shaded right side, all measured from the front left corner. */
function block(x: number, z: number, top: number, width: number, depth: number, height: number, fill: string) {
  const dx = .46 * depth, dy = -.47 * depth;
  return <g transform={at(x, z, top)}>
    <path d={`M0 0l${dx} ${dy}h${width}v${height}l${-dx} ${-dy}H0Z`} fill={fill} />
    <rect transform={floor} width={width} height={depth} fill="white" opacity=".32" />
    <rect transform={`translate(${width}) ${side}`} width={depth} height={height} fill="#101b2d" opacity=".44" />
  </g>;
}

export function PrinterPicture({ device }: { device: PrintDevice }) {
  const [failed, setFailed] = useState<string>();
  const { model, cover, slicer } = device;
  if (model && cover) {
    const source = slicer ? `&slicer=${encodeURIComponent(slicer)}` : "";
    const url = below(`/api/printers/cover?model=${encodeURIComponent(model)}${source}`);
    if (failed !== url) return <img alt="" loading="lazy" src={url} onError={() => setFailed(url)} />;
  }
  return <Drawing device={device} />;
}

function Drawing({ device }: { device: PrintDevice }) {
  const id = useId();
  const { appearance, size = [] } = device.preview ?? {};
  const resin = device.kind === "resin";
  const enclosed = device.preview?.enclosed || appearance?.frame === "enclosed";
  const covered = resin || enclosed;
  const single = !enclosed && appearance?.frame === "cantilever";
  const accent = appearance?.accent ?? (resin ? "#ed883e" : "#14b9b3");
  const body = appearance?.body ?? (covered ? "#516173" : "#e1e7ec");
  const shell = `url(#${id}-shell)`;
  // Leave space for the fittings, even for the tallest and shallowest machines.
  const w = 70 + Math.min(size[0] ?? 256, 600) / 6;
  const d = 44 + Math.min(size[1] ?? 256, 600) / 5;
  const h = 48 + Math.min(size[2] ?? 256, 600) / 6;
  const base = resin ? 24 : 16;
  const rail = h * .62;
  const post = d * (enclosed ? .29 : .66);
  const head = w * .57;
  const bedDepth = enclosed ? Math.min(d - 9, h * .61) : d - 9;
  const pane = <rect x="6" y={9 - h} width={w - 12} height={h - 13} rx="2" />;

  return <svg aria-hidden="true" viewBox={`-8 ${-h - .39 * d - 10} ${w + .46 * d + 16} ${h + .39 * d + .18 * w + base + 35}`}>
    <defs>
      <linearGradient id={`${id}-shell`} x2="1" y2=".5">
        <stop stopColor={body} />
        <stop offset=".38" stopColor={body} />
        <stop offset="1" stopColor={covered ? "#2b3643" : "#94a5b6"} />
      </linearGradient>
      {covered && <clipPath id={`${id}-window`}>{pane}</clipPath>}
      {covered && <linearGradient id={`${id}-glass`} x2=".8" y2="1">
        <stop stopColor="#edfbff" stopOpacity=".52" />
        <stop offset=".44" stopColor="#8ec0d7" stopOpacity=".19" />
        <stop offset=".45" stopColor="#071827" stopOpacity=".42" />
        <stop offset="1" stopColor="#05172a" stopOpacity=".78" />
      </linearGradient>}
      <radialGradient id={`${id}-shadow`}>
        <stop stopColor="#122031" stopOpacity=".42" />
        <stop offset="1" stopColor="#122031" stopOpacity="0" />
      </radialGradient>
    </defs>
    <g transform="matrix(1 .18 0 1 0 0)">
      <g transform={at(0, 0, -base - 6)}>
        <ellipse transform={floor} cx={w / 2} cy={d / 2} rx={w * .72} ry={d * .71} fill={`url(#${id}-shadow)`} />
      </g>
      {[5, w - 19].map(x => <rect key={x} x={x} y={base - 2} width="14" height="6" rx="2" fill={ink} />)}
      {block(0, 0, 0, w, d, base, shell)}
      <path d={`M0 0h${w}`} stroke="white" opacity=".6" />
      <path transform={`translate(${w}) ${side}`} d={`M${d - 38} 6h26m-26 4h26`} stroke={ink} strokeWidth="2" />
      <g transform={`translate(0 ${base / 2})`}>
        <path d="M8 0h14" stroke={accent} strokeWidth="3" strokeLinecap="round" />
        <rect x={w - 33} y="-6" width="26" height="12" rx="2" fill={ink} />
        <path d={`M${w - 29} -2h10m-10 4h6`} stroke="#cdf7ff" strokeWidth="1.5" />
        <circle cx={w - 13} r="2.5" fill={accent} />
      </g>
      {covered ? <>
        {block(0, 0, h, w, d, h, resin ? accent : shell)}
        <g fill={resin ? "#824124" : ink}>{pane}</g>
        <g transform={`${at(0, 0, h)} ${floor}`}>
          <rect x="7" y="7" width={w - 14} height={d - 14} rx="3" fill={resin ? accent : ink} opacity=".64" />
          <path d={`M10 10h${w - 20}`} stroke="white" opacity=".42" strokeWidth="2" />
        </g>
        <g transform={`translate(${w}) ${side}`}>
          <rect x="5" y={8 - h} width={d - 12} height={h - 14} rx="2" fill={ink} opacity=".42" />
          <path d={`M8 ${12 - h}h${d - 18}`} stroke="white" opacity=".35" />
          {!resin && <path d={`M${d - 32} -24h17m-17 5h17m-17 5h17`} stroke="#0c121b" strokeWidth="2" />}
        </g>
      </> : null}
      <g clipPath={covered ? `url(#${id}-window)` : undefined}>
        {resin ? <>
          <rect x={w / 2 - 7} y={9 - h} width="14" height={h - 14} fill={ink} />
          <path d={`M${w / 2} ${9 - h}V-6`} stroke={steel} strokeWidth="4" />
          {block(w / 2 - 10, 0, rail + 11, 20, 10, 13, ink)}
          {block(w * .2, 0, rail, w * .6, 12, 5, steel)}
          {block(10, 0, 13, w - 20, 12, 9, ink)}
        </> : <>
          {(single ? [0] : [0, w - 10]).map(x => <g key={x} transform={at(x, post, 0)}>
            {block(0, 0, h, 10, 12, h, shell)}
            <rect x="3" y={4 - h} width="4" height={h - 4} fill="#495465" />
            <path d={`M4 ${5 - h}V-1`} stroke={steel} />
          </g>)}
          {!single && !enclosed ? block(0, post, h, w, 12, 10, shell) : null}
          {block(18, 9, 6, w - 36, bedDepth - 9, 6, ink)}
          {block(10, 3, 10, w - 20, bedDepth, 4, "#3d4755")}
          <g transform={`${at(10, 3, 10)} ${floor}`}>
            <rect width={w - 20} height={bedDepth} fill="#49596b" stroke="#dda959" strokeWidth="2" />
            {[.25, .5, .75].map(t => <path key={t} d={`M${(w - 20) * t} 0v${bedDepth}M0 ${bedDepth * t}h${w - 20}`} stroke="white" opacity=".3" />)}
          </g>
          <g transform={at(0, post - 10, rail)}>
            {!enclosed && <path d={`M5 0C-3 ${-h * .53} ${head} ${-h * .67} ${head} -9`} fill="none" stroke={ink} strokeWidth="3.5" />}
            {block(0, 0, 7, w, 10, 10, ink)}
            <path d={`M3 -4h${w - 6}`} stroke={steel} strokeWidth="3" />
            <path d={`M4 0h${w - 8}`} stroke="#84939d" strokeDasharray="2 3" />
            <g transform={at(head - 13, -10, 0)}>
              <path d="M8 11h10l-5 10z" fill="#cc8233" />
              {block(0, 0, 14, 26, 10, 27, shell)}
              <rect width="26" y="-14" height="5" fill={accent} />
              <circle cx="13" cy="2" r="8" fill={ink} />
              <path d="M8 -1h10M7 2h12M8 5h10" stroke="#8192a3" strokeWidth="1.5" />
            </g>
          </g>
        </>}
      </g>
      {covered ? <>
        <g fill={`url(#${id}-glass)`}>{pane}</g>
        <path d={`M9 ${12 - h}h${w - 18}`} stroke="white" opacity=".35" strokeWidth="1.5" />
        {resin ? <rect y={-h} width={w} height={h} fill={accent} opacity=".42" />
          : <rect x={w - 11} y={-h * .55} width="5" height="21" rx="2" fill={steel} />}
      </> : null}
    </g>
  </svg>;
}
