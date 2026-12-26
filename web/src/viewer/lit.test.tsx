import { act } from "@testing-library/react";
import { createRoot, extend } from "@react-three/fiber";
import { createRef } from "react";
import * as THREE from "three";
import { MeshStandardMaterial, ShaderMaterial, type Mesh as Drawn } from "three";
import type { Mesh } from "../api/types";
import type { Relief } from "../parts/pose";
import plate from "../test/plate.json";
import { partGeometry } from "./geometry";
import { Shape } from "./View";

const RELIEF: Relief = { style: "flat", width: 40, height: 20 };
const COLOUR = { hexes: ["#f4f1ec"], name: "Pure White", material: "PLA+" } as never;
/** Three's renderer wants a graphics card. One that draws nothing is enough to see which mesh and material are there. */
const NOTHING = {
  render: () => undefined,
  setSize: () => undefined,
  setPixelRatio: () => undefined,
  getPixelRatio: () => 1,
  dispose: () => undefined,
  domElement: document.createElement("canvas"),
  xr: { enabled: false, addEventListener: () => undefined, removeEventListener: () => undefined, setAnimationLoop: () => undefined },
  shadowMap: {},
} as never;

describe("a lithophane lit and then not", () => {
  it("is drawn in its plastic again when the light goes off, not in the plain white of a new mesh", async () => {
    extend(THREE as never); // what <Canvas> does
    const root = createRoot(document.createElement("canvas"));
    await act(async () => void (await root.configure({ frameloop: "never", gl: NOTHING, size: { width: 100, height: 100, top: 0, left: 0 } })));
    const geometry = partGeometry(plate as Mesh);
    const surface = createRef<Drawn>();
    const draw = (glow: Relief | null) => <Shape geometry={geometry} surface={surface} colour={COLOUR} cut={null} dimmed={false} dark={false} glow={glow} />;
    await act(async () => void root.render(draw(null)));
    expect(surface.current!.material).toBeInstanceOf(MeshStandardMaterial);
    await act(async () => void root.render(draw(RELIEF)));
    expect(surface.current!.material).toBeInstanceOf(ShaderMaterial);
    await act(async () => void root.render(draw(null))); // the light off: the white plastic, shaded, as it is printed
    expect(surface.current!.material).toBeInstanceOf(MeshStandardMaterial);
    act(() => root.unmount());
  });
});
