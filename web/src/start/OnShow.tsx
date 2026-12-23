import type { OurDesign } from "../api/types";
import { useDark } from "./look";

/** One of our designs as it stands in the light of the day or of the night, with its shadow on whatever it stands on. */
export function OnShow({ pictures }: { pictures: OurDesign["pictures"] }) {
  const dark = useDark();
  return (
    <span className="stands">
      <img className="shade" src={pictures.shade} alt="" draggable={false} />
      <img src={dark ? pictures.night : pictures.day} alt="" draggable={false} />
    </span>
  );
}
