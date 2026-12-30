import { DoubleSide, Mesh, MeshBasicMaterial, Raycaster, Vector3 } from "three";
import { paintPlate, springSheet } from "./plate";

it("measures rectangular beds independently, centres the grid and marks four corners", () => {
  const context = {
    fillRect: vi.fn(), strokeRect: vi.fn(), fillText: vi.fn(), beginPath: vi.fn(),
    stroke: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(),
  };
  paintPlate(context as unknown as CanvasRenderingContext2D, 300, 210);
  expect(context.fillText).toHaveBeenCalledWith("300 × 210 mm", expect.any(Number), expect.any(Number));
  expect(context.moveTo).toHaveBeenCalledWith(150, 6);
  expect(context.moveTo).toHaveBeenCalledWith(6, 105);
  expect(context.lineTo).toHaveBeenCalledWith(160, 204);
  expect(context.lineTo).toHaveBeenCalledWith(294, 115);
  for (const x of [6, 294]) for (const y of [6, 204]) expect(context.lineTo).toHaveBeenCalledWith(x, y);
});

it("paints the grid directly on the spring sheet, with one top face at zero height", () => {
  const sheet = springSheet(300, 4, 210);
  const materials = [new MeshBasicMaterial({ side: DoubleSide }), new MeshBasicMaterial({ side: DoubleSide })];
  const ray = new Raycaster(new Vector3(30, 10, 21), new Vector3(0, -1, 0));
  const hits = ray.intersectObject(new Mesh(sheet, materials));
  expect(hits).toHaveLength(2);
  expect(hits[0]!.point.y).toBeCloseTo(0, 6);
  expect(hits[0]!.face!.materialIndex).toBe(1);
  expect(hits[0]!.uv!.x).toBeCloseTo(0.6, 3);
  expect(hits[0]!.uv!.y).toBeCloseTo(0.4, 3);
  expect(hits[1]!.point.y).toBeCloseTo(-0.8, 6);
  expect(hits[1]!.face!.materialIndex).toBe(0);
});
