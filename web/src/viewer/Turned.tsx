import { useThree } from "@react-three/fiber";
import { useEffect } from "react";
import type { OrbitControls } from "three-stdlib";

/** Says when a hand has turned the design, went nearer or moved it aside. A press alone is none of that. */
export function Turned({ onTurned }: { onTurned: () => void }) {
  const { camera } = useThree();
  const controls = useThree((state) => state.controls) as unknown as OrbitControls | null;
  useEffect(() => {
    if (!controls) return;
    let from = "";
    const where = () => [...camera.position.toArray(), ...controls.target.toArray()].map((one) => one.toFixed(2)).join();
    const begin = () => void (from = where());
    const end = () => void (where() !== from && onTurned());
    controls.addEventListener("start", begin);
    controls.addEventListener("end", end);
    return () => {
      controls.removeEventListener("start", begin);
      controls.removeEventListener("end", end);
    };
  }, [camera, controls, onTurned]);
  return null;
}
