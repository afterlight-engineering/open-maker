import { Sphere, Vector3, type Mesh } from "three";

/** Where the eye goes next, asked from outside the camera: a point to turn around, or something to fill the view. */
export interface Aims {
  /** From now on the design turns around this point, in the room's own coordinates. */
  at: (point: Vector3) => void;
  /** This part fills the view, or with `null` the whole design. */
  fill: (part: Mesh | null) => void;
}

/** How far one stands from a ball of this radius so that it fills the free share of the picture's height. `field` is the camera's, in degrees. */
export function awayFor(radius: number, field: number, free: number, phone = false): number {
  return (radius * (phone ? 1 : 1.12)) / (Math.tan((field * Math.PI) / 360) * free);
}

/** Target and eye after turning around `point`: both move by the same, so it is seen the same way and from as far. */
export function centredOn(target: Vector3, eye: Vector3, point: Vector3): [Vector3, Vector3] {
  return [point.clone(), eye.clone().add(point).sub(target)];
}

/** Target and eye with the ball filling the view, seen from the same side as now. */
export function filling(ball: Sphere, target: Vector3, eye: Vector3, field: number, free: number): [Vector3, Vector3] {
  const side = eye.clone().sub(target).normalize();
  return [ball.center.clone(), ball.center.clone().addScaledVector(side, awayFor(Math.max(ball.radius, 1), field, free))];
}

/** The ball around a part, where it stands in the room now. A ball, because a box around a part that is turned would be too large. */
export function ballOf(part: Mesh): Sphere {
  if (!part.geometry.boundingSphere) part.geometry.computeBoundingSphere();
  return part.geometry.boundingSphere!.clone().applyMatrix4(part.matrixWorld);
}
