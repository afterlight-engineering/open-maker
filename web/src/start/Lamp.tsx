import { useEffect, useRef } from "react";

/**
 * The desk lamp beside the box, a robot arm, as on our website. It is decoration, hidden from screen readers, and stands still
 * for whoever asked their computer for less motion. The other one who lives here is the print head: Shelf.tsx.
 */

const SUN = "var(--lamp, #f4c64e)";
const BRASS = "var(--brass, #ddb05a)";
const SKY = "#afc6dc";
const PAPER = "var(--sketch-paper)";
/** How long the lamp stays with one thing before it turns to the next, in milliseconds. */
const STAY = [2600, 6400] as const;

export const lively = () => typeof window.matchMedia !== "function" || !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * It lights the box. When somebody writes, it leans in, its light grows, and it nods. Left alone, it looks up at the line above now and then, or along the box.
 */
export function Lamp() {
  const lamp = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const it = lamp.current;
    const box = it?.parentElement;
    if (!it || !box || !lively()) return;
    let typed = 0;
    // The box is ready to write in from the start, so what counts is whether somebody writes.
    const nod = () => {
      typed = performance.now();
      delete it.dataset.looks;
      it.setAttribute("data-typing", "");
      it.setAttribute("data-nod", "");
    };
    const done = () => it.removeAttribute("data-nod");
    let timer = 0;
    const next = () => {
      const busy = performance.now() - typed < 5000;
      if (!busy) it.removeAttribute("data-typing");
      if (busy || it.dataset.looks) delete it.dataset.looks;
      else it.dataset.looks = Math.random() < 0.6 ? "up" : "along";
      timer = window.setTimeout(next, STAY[0] + Math.random() * (STAY[1] - STAY[0]));
    };
    timer = window.setTimeout(next, STAY[0]);
    box.addEventListener("input", nod);
    it.addEventListener("animationend", done);
    return () => {
      window.clearTimeout(timer);
      box.removeEventListener("input", nod);
      it.removeEventListener("animationend", done);
    };
  }, []);
  const base = "M4 110V104Q4 100 8 100H44Q48 100 48 104V110Z";
  const shade = "M-6 5H6L14 24H-14Z";
  const bulb = "M-7 24A7 7 0 0 0 7 24Z";
  return (
    <svg className="lamp" ref={lamp} viewBox="0 0 120 112" overflow="visible" aria-hidden="true">
      <defs>
        <linearGradient id="lamp-light" gradientUnits="userSpaceOnUse" x1="0" y1="24" x2="0" y2="140">
          <stop offset="0" stopColor={SUN} stopOpacity="0.8" />
          <stop offset="0.5" stopColor={SUN} stopOpacity="0.32" />
          <stop offset="1" stopColor={SUN} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={base} fill={PAPER} />
      <path d="M14 100V95H38V100Z" fill={BRASS} opacity="0.45" />
      <path d="M10 105.4H42" stroke={SKY} strokeWidth={3} />
      <g className="pen">
        <path d={base} />
        <path d="M14 100V95H38V100" />
      </g>
      <g transform="translate(26 88)">
        <g className="shoulder">
          <g className="breath">
            <Rod to={[9, -69]} width={9} />
            <g transform="translate(9 -69)">
              <g className="elbow">
                <Rod to={[52, -26]} width={7.6} />
                <g transform="translate(52 -26)">
                  <g className="head">
                    <g transform="rotate(-34)">
                      <path className="light" d="M-13 24L-56 140H56L13 24Z" fill="url(#lamp-light)" />
                      <path d={shade} fill={PAPER} />
                      <path d={bulb} fill={SUN} />
                      <g className="pen">
                        <path d="M0 0V5" />
                        <path d={shade} />
                        <path d="M-6.9 11H6.9M-9.4 17H9.4" opacity="0.5" />
                        <path d={bulb} />
                      </g>
                    </g>
                  </g>
                  <Joint r={4} />
                </g>
                <Joint r={5.2} />
              </g>
            </g>
          </g>
        </g>
        <Joint r={6.2} />
      </g>
    </svg>
  );
}

function Rod({ to, width }: { to: [number, number]; width: number }) {
  const d = `M0 0L${to[0]} ${to[1]}`;
  return (
    <>
      <path d={d} stroke="currentColor" strokeWidth={width} strokeLinecap="round" />
      <path d={d} stroke={PAPER} strokeWidth={width - 2.8} strokeLinecap="round" />
    </>
  );
}

function Joint({ r }: { r: number }) {
  return (
    <g fill={PAPER} stroke="currentColor">
      <circle r={r} strokeWidth={1.4} />
      <circle r={r * 0.38} strokeWidth={1} />
    </g>
  );
}
