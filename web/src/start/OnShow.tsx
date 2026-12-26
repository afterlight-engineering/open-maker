import { useState } from "react";
import type { OurDesign } from "../api/types";
import { WholePicture } from "../components/WholePicture";
import { Sign } from "../shell/signs";
import { useDark } from "./look";

/** One of our designs as it stands in the light of the day or of the night, with its shadow on whatever it stands on. The shadow is never there alone. */
export function OnShow({ pictures }: { pictures: OurDesign["pictures"] }) {
  const design = useDark() ? pictures.night : pictures.day;
  const [seen, setSeen] = useState(false);
  const [gone, setGone] = useState<string | null>(null);
  const never = () => {
    setGone(design);
    setSeen(false);
  };
  return (
    <span className="stands">
      {gone === design ? <Sign name="designs" size="large" /> : (
        <>
          <WholePicture className="shade" src={pictures.shade} waits={!seen} />
          <WholePicture src={design} onWhole={() => setSeen(true)} onGone={never} />
        </>
      )}
    </span>
  );
}
