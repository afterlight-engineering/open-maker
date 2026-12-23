import { Box3, DoubleSide, Group, Matrix4, Mesh, MeshBasicMaterial, PerspectiveCamera, Vector3 } from "three";
import plate from "../test/plate.json";
import { along, deepOf, frameOf, movedTo, planeOf, type CutThrough } from "./cutting";
import { partGeometry } from "./geometry";
import { pressedAt } from "./pick";

const box = new Box3(new Vector3(-20, -10, -5), new Vector3(20, 10, 5));
const part = { box, offset: new Vector3(0, 0, 5) };

describe("a cut", () => {
  it("says how deep it is, and stays inside the design when it is pulled too far", () => {
    const cut: CutThrough = { axis: "x", at: 0.5 };
    expect(deepOf(cut, box)).toBe(20);
    expect(deepOf(movedTo(cut, box, -6), box)).toBeCloseTo(14);
    expect(movedTo(cut, box, 900).at).toBe(0.98);
    expect(movedTo({ ...cut, turned: true }, box, 0)).toMatchObject({ axis: "x", turned: true });
  });

  it("keeps the left, the back and the lower half, and turned round the other one", () => {
    const stays = (cut: CutThrough, point: [number, number, number]) => {
      const [x, y, z] = point;
      return planeOf(cut, part).distanceToPoint(new Vector3(x, z + 5, -y)) > 0; // as the design lies in the picture
    };
    expect([stays({ axis: "x", at: 0.5 }, [-9, 0, 0]), stays({ axis: "x", at: 0.5 }, [9, 0, 0])]).toEqual([true, false]);
    expect([stays({ axis: "y", at: 0.5 }, [0, 9, 0]), stays({ axis: "y", at: 0.5 }, [0, -9, 0])]).toEqual([true, false]);
    expect([stays({ axis: "z", at: 0.5 }, [0, 0, -4]), stays({ axis: "z", at: 0.5 }, [0, 0, 4])]).toEqual([true, false]);
    expect(stays({ axis: "x", at: 0.5, turned: true }, [9, 0, 0])).toBe(true);
  });

  it("follows the hand along its arrow, and up and down when one looks along the arrow", () => {
    expect(along([30, 0], [3, 0], 3)).toBe(10);
    expect(along([30, 40], [3, 0], 3)).toBe(10); // what goes across doesn't count
    expect(along([500, -30], [0.1, 0], 3)).toBe(10);
  });

  it("has its handle on the frame, outside of the design", () => {
    for (const axis of ["x", "y", "z"] as const) {
      const { handle, corners } = frameOf({ axis, at: 0.25 }, box);
      expect(box.containsPoint(handle)).toBe(false);
      expect(new Set(corners.map((one) => one[axis])).size).toBe(1);
    }
  });
});

it("goes where the design is pressed, also on the shadow of what was taken away, but not on the cut face", () => {
  const camera = new PerspectiveCamera(30, 1, 1, 1000);
  camera.position.set(0, 0, 200);
  camera.updateMatrixWorld();
  const material = new MeshBasicMaterial({ side: DoubleSide });
  const shown = new Mesh(partGeometry(plate).surface, material);
  new Group().add(new Group().add(shown));
  const pressed = (x: number, y: number) => {
    const spot = new Vector3(x, y, 5).project(camera);
    return pressedAt(camera, shown, ((spot.x + 1) / 2) * 400, ((1 - spot.y) / 2) * 400, 400, 400);
  };
  material.clippingPlanes = [planeOf({ axis: "x", at: 0.5 }, { box, offset: new Vector3() })];
  expect(pressed(-12, 5)!.x).toBeCloseTo(-12, 0);
  expect(pressed(17, 7)!.x).toBeCloseTo(17, 0); // there only the shadow is left
  material.clippingPlanes = [planeOf({ axis: "z", at: 0.5 }, { box, offset: new Vector3() }).applyMatrix4(new Matrix4().makeRotationX(Math.PI / 2))];
  expect(pressed(-12, 5)).toBeNull(); // one looks at the cut face
});
