import { useEffect, useRef, useState } from "react";
import { WholePicture } from "../components/WholePicture";
import { useColour } from "../lib/colours";
import { pictureNow, pictureOf } from "./picture";
import { Sign } from "./signs";

/** A small picture of one version of a design. It is drawn once it can be seen. Until then nothing stands there, and our sign when there is
 * nothing to draw. The title stands beside it, so it needs no words of its own. */
export function Thumb({ design, number, large = false, later = false }: { design: string; number: number; large?: boolean; later?: boolean }) {
  const colour = useColour(design);
  const [picture, setPicture] = useState<string | null>(() => pictureNow(design, number, colour) || null); // "" when there is none
  const frame = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (number < 1) return;
    let here = true;
    const draw = () => void pictureOf(design, number, colour, later).then((one) => here && setPicture(one));
    if (typeof IntersectionObserver === "undefined") {
      draw();
      return () => void (here = false);
    }
    const eye = new IntersectionObserver(([seen]) => {
      if (!seen?.isIntersecting) return;
      eye.disconnect();
      draw();
    });
    eye.observe(frame.current!);
    return () => {
      here = false;
      eye.disconnect();
    };
  }, [design, number, colour, later]);
  return (
    <span className={`thumb${large ? " large" : ""}`} ref={frame}>
      {picture ? <WholePicture src={picture} /> : picture === "" || number < 1 ? <Sign name="designs" size={large ? "large" : undefined} /> : null}
    </span>
  );
}
