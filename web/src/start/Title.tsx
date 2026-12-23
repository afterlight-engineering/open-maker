import { useCallback, useEffect, useRef } from "react";
import { lively } from "./Lamp";

const PRINT = 1500;
const LAYERS = 28;
/** Printed once, when Open Maker opens. Whoever comes back to this page finds it standing there. */
let printed = false;

/**
 * The one line of the start page, and the print head that prints it, as on our website: its rail rises a layer at a time while
 * the head shuttles along; then the rail draws back under it, and it rests at the line's end and blinks. Pressed, it prints the
 * line again. For screen readers there is only the line.
 */
export function Title({ children }: { children: string }) {
  const words = useRef<HTMLSpanElement>(null);
  const gantry = useRef<HTMLSpanElement>(null);
  const running = useRef<Animation[]>([]);

  const print = useCallback(() => {
    const [line, all] = [words.current, gantry.current];
    const [rail, head] = [all?.querySelector<HTMLElement>(".rail"), all?.querySelector<HTMLElement>(".print-head")];
    if (!line || !all || !rail || !head || typeof line.animate !== "function" || !lively()) return;
    running.current.forEach((one) => one.cancel());
    const steps = `steps(${LAYERS})`;
    const wide = all.offsetWidth;
    const travel = -(wide - head.offsetWidth - 2 * (wide - head.offsetLeft - head.offsetWidth));
    const rest = rail.offsetWidth;
    all.setAttribute("data-printing", "");
    const layers = line.animate([{ clipPath: "inset(100% -4% -10% -4%)" }, { clipPath: "inset(0% -4% -10% -4%)" }], { duration: PRINT, easing: steps });
    running.current = [
      layers,
      all.animate([{ transform: `translateY(${line.offsetHeight}px)` }, { transform: "none" }], { duration: PRINT, easing: steps }),
      head.animate([0.5, 1, 0, 1, 0, 1, 0].map((at) => ({ transform: `translateX(${travel * at}px)`, easing: "cubic-bezier(0.37, 0, 0.63, 1)" })), { duration: PRINT }),
      rail.animate([{ width: `${wide}px` }, { width: `${wide}px`, offset: PRINT / (PRINT + 420), easing: "cubic-bezier(0.45, 0, 0.2, 1)" }, { width: `${rest}px` }], { duration: PRINT + 420 }),
      head.animate([{ transform: "none" }, { transform: "translateY(-7px)", easing: "ease-in" }, { transform: "none" }], { delay: PRINT + 120, duration: 320, easing: "ease-out" }),
    ];
    const done = () => all.removeAttribute("data-printing");
    layers.finished.then(done, () => undefined);
  }, []);

  useEffect(() => {
    if (printed) return;
    printed = true;
    // With the letters' own type, or the rail would be made for another width.
    void Promise.resolve(document.fonts?.ready).then(print);
    return () => running.current.forEach((one) => one.cancel());
  }, [print]);

  return (
    <h1>
      <span className="line-printed">
        <span className="gantry" ref={gantry} aria-hidden="true">
          <i className="rail" />
          <span className="print-head" onClick={print}><Head /></span>
        </span>
        <span className="words" ref={words}>{children}</span>
      </span>
    </h1>
  );
}

const SUN = "var(--lamp, #f4c64e)";
const BRASS = "var(--brass, #ddb05a)";
const PAPER = "var(--sketch-paper)";
const GLOW = "var(--eyes, #ffd866)";

/** The print head with eyes, as on our website. */
function Head() {
  const body = "M15 10.6H50Q53 10.6 53 13.6V40Q53 43 50 43H15Q12 43 12 40V13.6Q12 10.6 15 10.6Z";
  const visor = "M18 19.6H46Q48.4 19.6 48.4 22V30Q48.4 32.4 46 32.4H18Q15.6 32.4 15.6 30V22Q15.6 19.6 18 19.6Z";
  const nozzle = "M26.6 43H37.4L35.6 47.6H28.4Z";
  return (
    <svg viewBox="0 0 64 56" overflow="visible">
      <circle className="tip-glow" cx="32" cy="52.6" r="7" fill={SUN} />
      <path d="M19 1.6H45V10.6H19Z" fill={PAPER} />
      <path d={body} fill={PAPER} />
      <path d={visor} fill="#3a322a" />
      <path d={nozzle} fill={BRASS} opacity="0.75" />
      <g className="pen">
        <path d="M19 10.6V1.6H45V10.6" />
        <path d={body} />
        <path d={visor} />
        <path d={nozzle} />
        <path d="M30.2 47.6H33.8L32 51.2Z" />
      </g>
      <g className="eyes">
        <circle cx="25.4" cy="26" r="4.7" fill={GLOW} opacity="0.26" />
        <circle cx="38.6" cy="26" r="4.7" fill={GLOW} opacity="0.26" />
        <circle cx="25.4" cy="26" r="3" fill={GLOW} />
        <circle cx="38.6" cy="26" r="3" fill={GLOW} />
      </g>
      <circle className="tip" cx="32" cy="52.6" r="2" fill="var(--drop, #ffb21a)" />
    </svg>
  );
}
