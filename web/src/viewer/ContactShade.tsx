import { ContactShadows, type ContactShadowsProps } from "@react-three/drei";
import { SHADE } from "../atwork/arrival";

type Props = Pick<ContactShadowsProps, "color" | "opacity" | "position" | "scale" | "far" | "blur"> & {
  held: boolean;
  slow?: boolean;
  frames: number;
};

/** Changing drei's resolution recreates both render targets on every press
 * and release. Keep both targets. On slow clients skip drawing the entire
 * model a second time for its shadow until the slider is released. */
export function ContactShade({ held, slow, frames, ...props }: Props) {
  const moving = held && !slow;
  return <>
    <ContactShadows {...props} name={held ? "" : SHADE} visible={!held} frames={held ? 0 : frames} resolution={512} />
    <ContactShadows {...props} name={moving ? SHADE : ""} visible={moving} frames={moving ? frames : 0} resolution={160} smooth={false} />
  </>;
}
