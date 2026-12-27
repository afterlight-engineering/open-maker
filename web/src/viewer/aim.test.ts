import { BoxGeometry, Mesh, Sphere, Vector3 } from "three";
import { awayFor, ballOf, centredOn, filling } from "./aim";

describe("where the eye goes", () => {
  it("turns around a pressed point, seen the same way and from as far", () => {
    const [target, eye] = [new Vector3(0, 10, 0), new Vector3(30, 40, 50)];
    const [next, seen] = centredOn(target, eye, new Vector3(5, 2, -3));
    expect(next.toArray()).toEqual([5, 2, -3]);
    expect(seen.clone().sub(next).toArray()).toEqual(eye.clone().sub(target).toArray());
    expect(target.toArray()).toEqual([0, 10, 0]); // what it was given stays
  });

  it("fills the view with a ball from the side one looks from, nearer for a small one", () => {
    const [target, eye] = [new Vector3(), new Vector3(0, 0, 200)];
    const [middle, there] = filling(new Sphere(new Vector3(45, 5, 5), 8), target, eye, 30, 1);
    expect(middle.toArray()).toEqual([45, 5, 5]);
    expect(there.clone().sub(middle).normalize().toArray()).toEqual([0, 0, 1]);
    expect(there.distanceTo(middle)).toBeCloseTo(awayFor(8, 30, 1));
    const [, far] = filling(new Sphere(new Vector3(), 80), target, eye, 30, 1);
    expect(far.length()).toBeCloseTo(there.distanceTo(middle) * 10);
  });

  it("knows the ball around a part where it stands, as large however it is turned", () => {
    const part = new Mesh(new BoxGeometry(10, 20, 30));
    part.position.set(100, 0, 0);
    part.updateMatrixWorld();
    const straight = ballOf(part);
    part.rotation.set(0.7, 0.4, 1.1);
    part.updateMatrixWorld();
    const turned = ballOf(part);
    expect(straight.center.toArray()).toEqual([100, 0, 0]);
    expect(turned.radius).toBeCloseTo(straight.radius);
    expect(straight.radius).toBeCloseTo(Math.hypot(10, 20, 30) / 2);
  });

  it("stands further back when less of the picture is free", () => {
    expect(awayFor(10, 30, 0.5)).toBeCloseTo(awayFor(10, 30, 1) * 2);
  });
});
