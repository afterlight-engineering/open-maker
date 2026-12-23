import { Drawn as Pen, type SignSize } from "../components/Icon";
import type { Kind } from "./api";

/** The signs of this menu and its cards, drawn with the pen of `components/Icon.tsx`. */
const PATHS = {
  files: "M18.6 11.200 12 17.800a4.100 4.100 0 0 1-5.800-5.800l7.300-7.300a2.800 2.800 0 0 1 4 4l-7.100 7.100a1.450 1.450 0 0 1-2.050-2.050l6.050-6.050",
  folder: "M4 17V7a1.500 1.500 0 0 1 1.500-1.500h3.700l2.300 2.600h7A1.500 1.500 0 0 1 20 9.600V17a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 17Z",
  design: "m12 3.800 7 3.900v8.600l-7 3.900-7-3.900V7.700ZM5.200 7.900 12 11.700l6.800-3.800M12 11.700v8.300",
  slash: "M6.500 4.500h11a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2h-11a2 2 0 0 1-2-2v-11a2 2 0 0 1 2-2ZM14 8.500l-4 7",
  plugins: "M8.500 3.800V8M15.500 3.800V8M6 8.200h12v3.300a6 6 0 0 1-12 0ZM12 17.500v3",
  more: "m10 7.500 4.500 4.500-4.500 4.500",
  text: "M7.500 4h6L18 8.500V19a1 1 0 0 1-1 1H7.500a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM13.300 4.300v4.400h4.400M9.300 12.500h5.400M9.300 15.800h3.600",
  pdf: "M7.500 4h6L18 8.500V19a1 1 0 0 1-1 1H7.500a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM13.300 4.300v4.400h4.400M9.500 12.300h5.200v4.200H9.500Z",
  other: "M7.500 4h6L18 8.500V19a1 1 0 0 1-1 1H7.500a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM13.300 4.300v4.400h4.400",
  picture: "M5.500 5h13A1.500 1.500 0 0 1 20 6.500v11a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 17.500v-11A1.500 1.500 0 0 1 5.500 5ZM4.500 17l5-5 3.500 3.500 2.500-2.500 4 4M15.800 9.200a.3.3 0 1 1-.6 0 .3.3 0 0 1 .6 0Z",
} as const;

export type Drawn = keyof typeof PATHS;
export const OF_KIND: Record<Kind, Drawn> = { picture: "picture", text: "text", pdf: "pdf", model: "design", design: "design", folder: "folder", other: "other" };

export const Drawing = ({ of, size }: { of: Drawn; size?: SignSize }) => <Pen d={PATHS[of]} size={size} />;
