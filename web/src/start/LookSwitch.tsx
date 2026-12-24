import { chooseLook, useDark } from "./look";

/** The sun goes down and is the moon: one disc, a shadow that moves over it, and rays that draw in. */
export function LookSwitch() {
  const dark = useDark();
  const says = dark ? "Light" : "Dark";
  return (
    <button type="button" className="look" aria-label={says} data-hint={says} onClick={() => chooseLook(dark ? "light" : "dark")}>
      <svg className="sun-and-moon" data-night={dark || undefined} viewBox="1.8 1.8 20.4 20.4" aria-hidden="true">
        <mask id="crescent">
          <rect width="24" height="24" fill="#fff" />
          <circle className="bite" cx="24" cy="4" r="7" fill="#000" />
        </mask>
        <circle className="disc" cx="12" cy="12" r="4.6" mask="url(#crescent)" />
        <g className="rays">
          {Array.from({ length: 8 }, (_, ray) => <path key={ray} d="M12 2.6v2.3" transform={`rotate(${ray * 45} 12 12)`} />)}
        </g>
        <g className="stars"><circle cx="18.6" cy="6.4" r="0.95" /><circle cx="20.6" cy="11" r="0.65" /></g>
      </svg>
    </button>
  );
}
