import { act, render } from "@testing-library/react";
import { BoxGeometry, Group, Mesh, MeshBasicMaterial } from "three";
import { partGeometry } from "../viewer/geometry";
import { Quiet } from "./Quiet";

const invalidate = vi.fn();
let frame: (state: { invalidate: typeof invalidate }, delta: number) => void;
vi.mock("@react-three/fiber", () => ({
  useFrame: (go: typeof frame) => { frame = go; },
  useThree: () => ({ invalidate }),
}));
vi.mock("./doing", () => ({ useDoing: () => ({ doing: "nothing" }), works: () => false }));
vi.mock("../viewer/motion", () => ({ useReducedMotion: () => false }));

it("finishes the entrance as soon as an edit starts, then leaves the live scale alone", () => {
  const box = new BoxGeometry(10, 10, 10);
  const geometry = partGeometry({ vertices: Array.from(box.getAttribute("position").array), indices: Array.from(box.getIndex()!.array) });
  const surface = { current: new Mesh(box, new MeshBasicMaterial()) };
  const scale = new Group();
  const rise = new Group();
  scale.add(rise);
  rise.add(surface.current);
  const show = (ready: boolean, adjusting: boolean) => (
    <Quiet geometry={ready ? geometry : null} surface={surface} colour="#333333" dark={false} onLeft={vi.fn()} adjusting={adjusting} />
  );
  const { rerender } = render(show(false, false));
  rerender(show(true, false));
  const tick = () => act(() => frame({ invalidate }, 0.05));
  tick();
  tick();
  expect(rise.scale.z).toBeLessThan(1);
  scale.scale.z = 1.2;
  rerender(show(true, true));
  tick();
  expect(surface.current.material.opacity).toBe(1);
  expect(rise.scale.z).toBe(1);
  expect(scale.scale.z).toBe(1.2);
  rerender(show(true, false));
  tick();
  expect(surface.current.material.opacity).toBe(1);
});
