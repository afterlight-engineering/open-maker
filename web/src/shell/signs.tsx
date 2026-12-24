import { Drawn, type SignSize } from "../components/Icon";

/** The signs of the list, drawn with the pen of `components/Icon.tsx`. */
const PATHS = {
  new: "M12 5.5v13M5.5 12h13",
  list: "M5.5 5h13A1.5 1.5 0 0 1 20 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5v-11A1.5 1.5 0 0 1 5.5 5ZM9.5 5v14",
  designs: "M12 3.8 19.2 7.9v8.2L12 20.2l-7.2-4.1V7.9ZM5 8l7 4 7-4M12 12v8",
  plugins: "M8.5 3.8V8M15.5 3.8V8M6 8.2h12v3.3a6 6 0 0 1-12 0ZM12 17.5v3",
  community: "M9 11.2a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM3.5 19c.4-3.2 2.3-4.9 5.5-4.9s5.1 1.7 5.5 4.9M15.5 5.6a2.8 2.8 0 0 1 0 5.2M16.7 14.3c2.2.5 3.5 2.1 3.8 4.7",
  shop: "M6 8.5h12l.9 10.3a1.2 1.2 0 0 1-1.2 1.2H6.3a1.2 1.2 0 0 1-1.2-1.2ZM8.8 11.2V7.3a3.2 3.2 0 0 1 6.4 0v3.9",
  open: "M4.5 12h14M12.5 6.5l6 5.5-6 5.5",
  rename: "M5 19h3.5L18.600 8.900a1.900 1.900 0 0 0-2.700-2.700L5.800 16.300ZM14.200 7.900l2.700 2.700",
  twice: "M9 9h9.500v10.500H9ZM6 15H5V4.500h9.500V6",
  archive: "M4.500 5h15v4h-15ZM6 9v9.500h12V9M10 12.500h4",
  delete: "M5 7h14M10 7V4.500h4V7M7 7l.8 12.500h8.400L17 7M10.500 10.500V16M13.500 10.500V16",
  save: "M12 4.500v10M7.500 10.500 12 15l4.500-4.500M5 19.500h14",
  into: "m9 6 6 6-6 6",
  back: "m15 6-6 6 6 6",
  away: "m7 7 10 10M17 7 7 17",
  tick: "m5.500 12.500 4.300 4.300L18.500 8",
  more: "M6 12h.01M12 12h.01M18 12h.01",
  folder: "M4 8V6.5A1.5 1.5 0 0 1 5.5 5h4l2 2.5h7A1.5 1.5 0 0 1 20 9v8.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5Z",
  out: "M7 17 17 7M8.5 7H17v8.5",
  go: "M5.500 12h13M13 6.500l5.500 5.500-5.500 5.500",
  settings: "M10.6 9.7 15.5 4.8a2.6 2.6 0 0 1 3.7 3.7L14.3 13.4ZM12.4 11.6 5 19M3.8 17.8 6.2 20.2",
  search: "M17 10.8a6.2 6.2 0 1 1-12.4 0 6.2 6.2 0 0 1 12.4 0ZM15.4 15.4l4.1 4.1",
  sort: "M8 5v14M4.500 15.500 8 19l3.500-3.500M16 19V5M12.500 8.500 16 5l3.500 3.500",
  cards: "M5 5h5.5v5.5H5ZM13.500 5H19v5.500h-5.500ZM5 13.500h5.500V19H5ZM13.500 13.500H19V19h-5.500Z",
  rows: "M4.500 6.500h15M4.500 12h15M4.500 17.500h15",
  // of the plugins: each of our list has its own
  hinge: "M10 6H4.500v12H10M14 6h5.500v12H14M10 4.500h4v15h-4ZM10 12h4M7.200 12v.1M16.800 12v.1",
  metal: "M3.500 9 8 5h12.500L16 9ZM16 9v9.500l4.500-4V5",
  overhang: "M4.500 19.500v-15h15v5H14c-2.500 0-4.500 2-4.500 4.500v5.500ZM15.800 7v.1",
  case: "M4.500 13h15v5a1.500 1.500 0 0 1-1.500 1.500H6A1.500 1.500 0 0 1 4.500 18ZM4.500 9.500V7A1.500 1.500 0 0 1 6 5.500h12A1.500 1.500 0 0 1 19.500 7v2.500Z",
  weight: "M7.500 9.500h9l2.500 10H5ZM14.500 7a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0Z",
  bin: "M3.500 9 12 4.500 20.500 9 12 13.500ZM3.500 9v5.500L12 19l8.500-4.500V9M12 13.500V19M7.750 6.750l8.500 4.500M16.250 6.750l-8.500 4.500",
  look: "M16.500 10.500a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM15 15l4.500 4.500M10.500 7.500v3.500M10.500 13.300v.1",
  boards: "M4.500 4.500h4v15h-4ZM8.500 15.500h11v4h-11ZM8.500 10l5.500 5.500",
  table: "M3.500 7.500h17M6 7.500v12M18 7.500v12M6 14.500h12",
  electronics: "M8.500 7.500h7a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1ZM10 4.500v3M14 4.500v3M10 16.500v3M14 16.500v3M4.500 10h3M4.500 14h3M16.500 10h3M16.500 14h3",
  screw: "M7 4h10l-1.500 3.500h-7ZM10 7.500v10l2 3 2-3v-10M10 11.500l4-1.500M10 15l4-1.500",
  beam: "M3.500 11c5.500 2.500 11.500 2.500 17 0M6 13.500l-2.500 5h5ZM18 13.500l-2.500 5h5ZM12 3.500v5.500M9.800 7 12 9.200 14.200 7",
  drop: "M12 4c3.700 4.200 5.700 7.200 5.700 9.800a5.700 5.700 0 0 1-11.400 0C6.300 11.200 8.300 8.200 12 4Z",
} as const;

export type SignName = keyof typeof PATHS;

export const PLUGIN_SIGNS = ["hinge", "metal", "overhang", "case", "weight", "bin", "look", "boards", "table", "electronics", "screw", "beam", "drop", "plugins"] as const satisfies readonly SignName[];
export type PluginSign = (typeof PLUGIN_SIGNS)[number];

export const Sign = ({ name, size }: { name: SignName; size?: SignSize }) => <Drawn d={PATHS[name]} size={size} dots={name === "more"} />;

/** Open Maker is one, on the Mac and on Windows. */
export const Beta = () => <span className="soon">Beta</span>;

/** One sign for everything that isn't there yet. */
export const Soon = () => <span className="soon">Soon</span>;
