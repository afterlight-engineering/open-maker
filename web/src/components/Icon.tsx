/** One pen with round ends, on a square of 24. The signs of the list stand in shell/signs.tsx, and are drawn with it too. */
const PATHS = {
  plus: "M12 5.5v13M5.5 12h13",
  undo: "M8.5 5 4.5 9l4 4M5 9h8.5a5.5 5.5 0 0 1 0 11H10",
  redo: "m15.5 5 4 4-4 4M19 9h-8.5a5.5 5.5 0 0 0 0 11H14",
  down: "m7 9.5 5 5 5-5",
  up: "m7 14.5 5-5 5 5",
  fold: "m9.5 7 5 5-5 5",
  unfold: "m14.5 7-5 5 5 5",
  adjust: "M4 8h7M17 8h3M4 16h3M13 16h7M16.6 8a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0ZM12.6 16a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0Z",
  view: "M2.8 12c2.3-4.3 5.4-6.4 9.2-6.4s6.9 2.1 9.2 6.4c-2.3 4.3-5.4 6.4-9.2 6.4S5.1 16.3 2.8 12ZM14.6 12a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0Z",
  hidden: "M2.8 10.5c2.3 3.7 5.4 5.5 9.2 5.5s6.9-1.8 9.2-5.5M12 16v3M6.3 14.5l-1.7 2.5M17.7 14.5l1.7 2.5",
  parts: "M5 13v5.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V13M4 9.5h16M5.5 9.5v-3A1.5 1.5 0 0 1 7 5h10a1.5 1.5 0 0 1 1.5 1.5v3",
  measure: "M4 7v10M20 7v10M7.5 12h9M10.2 9.2 7.4 12l2.8 2.8M13.8 9.2l2.8 2.8-2.8 2.8",
  cut: "M12 3.5v17M12 6H6.5A1.5 1.5 0 0 0 5 7.5v9A1.5 1.5 0 0 0 6.5 18H12M15.2 6h2.3A1.5 1.5 0 0 1 19 7.5v.8M19 11.2v1.6M19 15.7v.8a1.5 1.5 0 0 1-1.5 1.5h-2.3",
  push: "M4 19.500h16M12.700 19.300 9.300 8.700l7-2.200 3.400 10.600ZM2.800 8.200h3.700M4.300 5.900l2.300 2.300-2.300 2.300",
  use: "M3.500 15.500h17M6 15.500v4.500M18 15.500v4.500M12 15.500V11M8.300 11h7.400l-1.900-6.500h-3.600Z",
  spot: "M4.5 8.5v-3a1 1 0 0 1 1-1h3M15.5 4.5h3a1 1 0 0 1 1 1v3M19.5 15.5v3a1 1 0 0 1-1 1h-3M8.5 19.5h-3a1 1 0 0 1-1-1v-3M12 9.5v5M9.5 12h5",
  send: "M12 18.5v-13M6.5 11 12 5.5l5.5 5.5",
  talk: "M5 6.5A1.5 1.5 0 0 1 6.5 5h11A1.5 1.5 0 0 1 19 6.5v8a1.5 1.5 0 0 1-1.5 1.5H11l-4 3.5V16h-.5A1.5 1.5 0 0 1 5 14.5Z",
  close: "m7 7 10 10M17 7 7 17",
  save: "M12 4.5v10M7.5 10.5 12 15l4.5-4.5M5 19.5h14",
  picture: "M5.5 5h13A1.5 1.5 0 0 1 20 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5v-11A1.5 1.5 0 0 1 5.5 5ZM4.5 17l5-5 3.5 3.5 2.5-2.5 4 4M15.8 9.2a.3.3 0 1 1-.6 0 .3.3 0 0 1 .6 0Z",
  good: "m5.5 12.5 4.3 4.3L18.5 8",
  code: "m8.5 8-4 4 4 4M15.5 8l4 4-4 4M13.3 6l-2.6 12",
  play: "M8.5 5.5v13l10-6.500Z",
  pause: "M9 6v12M15 6v12",
  sun: "M12 8.200a3.800 3.800 0 1 0 0 7.600 3.800 3.800 0 0 0 0-7.600ZM12 3.500v1.600M12 18.900v1.600M3.500 12h1.600M18.900 12h1.600M6 6l1.100 1.100M16.900 16.900 18 18M18 6l-1.100 1.100M7.100 16.900 6 18",
  moon: "M19 14.200A7.600 7.600 0 0 1 9.800 5a7.600 7.600 0 1 0 9.200 9.200Z",
  look: "M12 5 4.5 18.5h15ZM12 10.5v3.5M12 16.3v.1",
  prompt: "m5 7.5 4.5 4.5L5 16.500M12.500 16.500H19",
  cart: "M3.5 5h2l2.200 9.500h9.800L19.500 8H7M10 19a1 1 0 1 1-2 0 1 1 0 0 1 2 0ZM17 19a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z",
  folder: "M4 8V6.5A1.5 1.5 0 0 1 5.5 5h4l2 2.5h7A1.5 1.5 0 0 1 20 9v8.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5Z",
  piece: "M12 3.8 19.2 7.9v8.2L12 20.2l-7.2-4.1V7.9ZM5 8l7 4 7-4M12 12v8",
  bulb: "M9.500 17.500h5M10.300 20.500h3.400M12 3.500a5.500 5.500 0 0 0-3.300 9.900c.8.600 1.300 1.500 1.300 2.500v.200h4v-.200c0-1 .5-1.900 1.300-2.500A5.500 5.500 0 0 0 12 3.500Z",
  lock: "M8 11V8.500a4 4 0 0 1 8 0V11M6.500 11h11a1.500 1.500 0 0 1 1.500 1.500v6a1.500 1.500 0 0 1-1.500 1.500h-11A1.500 1.500 0 0 1 5 18.500v-6A1.500 1.500 0 0 1 6.500 11Z",
  key: "M12.300 8.700a3.700 3.700 0 1 1-7.400 0 3.700 3.700 0 0 1 7.400 0ZM11.300 11.300l7.700 7.700M15.200 15.200l-2.200 2.200M18.300 18.300l-1.800 1.800",
  pen: "M15.5 5.5 18.5 8.5 9 18H6v-3ZM13.5 7.5l3 3",
  trash: "M5 7h14M9.5 7V5.5h5V7M7 7l.8 11.5a1.5 1.5 0 0 0 1.5 1.5h5.4a1.5 1.5 0 0 0 1.5-1.5L17 7M10.5 10.5v6M13.5 10.5v6",
} as const;

export type IconName = keyof typeof PATHS;

/** Usually none: a sign has one size in lists, menus and buttons. `small` only adds to a word, `large` stands where a picture is missing. */
export type SignSize = "small" | "large" | undefined;

/** How large that is, and how strong the pen, stands in sizes.css. The pen is the same for every size. */
export function Drawn({ d, size, dots = false }: { d: string; size?: SignSize; dots?: boolean }) {
  return (
    <svg className="icon" data-size={size} data-dots={dots || undefined} viewBox="0 0 24 24" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

export const Icon = ({ name, size }: { name: IconName; size?: SignSize }) => <Drawn d={PATHS[name]} size={size} />;

/** Open Maker itself: our sun while it is being printed. Around it is the same air as around a sign, so it stands in line with them. The same drawing is in index.html, and in docs/brand for larger sizes. */
export const OpenMaker = () => (
  <svg className="icon sun" viewBox="-1 -1 18 18" aria-hidden="true">
    <circle cx="8" cy="9" r="7" fill="#ffe9a8" />
    <path d="M1.07 8H10V11H14.71A7 7 0 0 1 1.07 8Z" fill="#ffc21a" />
    <path className="nozzle" d="M7 0H13V4L11 6H9L7 4Z" />
  </svg>
);

/** The sun of Afterlight Engineering, for what comes from us and not from this program. */
export const Sun = () => (
  <svg className="icon sun" viewBox="-1.5 -1.5 27 27" aria-hidden="true">
    <circle cx="12" cy="12" r="12" fill="var(--sun-halo, #ffe9a8)" />
    <circle cx="12" cy="12" r="8" fill="var(--sun, #ffc21a)" />
  </svg>
);

export function IconButton({ icon, label, ...rest }: { icon: IconName; label: string } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" className="icon-button" aria-label={label} data-hint={label} {...rest}>
      <Icon name={icon} />
    </button>
  );
}
