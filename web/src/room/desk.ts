import { BoxGeometry, DoubleSide, Group, Mesh, PlaneGeometry, ShaderMaterial, type Object3D } from "three";
import { block, placed, Solids, type Look } from "./draw";
import { reveal, type Surfaces } from "./surfaces";

/** A desk by the window, against a wall with lime wash. */

export interface DeskSizes {
  /** How thick its top is: what clips on to it says so. */
  thick: number;
  /** How far its front edge is from the design. */
  edge: number;
  /** Where the wall is. */
  wall: number;
}
export const DESK: DeskSizes = { thick: 24, edge: 215, wall: -300 };

const TONES = { lime: "#e9dcc2", oxide: "#7b3527" };

export function desk(make: Surfaces, { thick, edge, wall }: DeskSizes): Group {
  const [wide, high] = [1500, 736];
  const deep = edge - wall - 8;
  const middle = 80;
  const wood = (more: Partial<Look> = {}): Look => ({ tone: "#ffffff", rough: 0, fine: "wood", strong: 0.2, ...more });
  const top = new Solids().add(block(wide, thick, deep, Math.min(2.6, thick / 4)), wood(), placed([middle, -thick, edge - deep / 2])).done(make.wood);
  const under = new Solids().add(block(wide - 60, 92, 18, 1.5), wood({ tone: "#d9c4ad" }), placed([middle, -thick - 92, edge - 34]));
  for (const side of [-1, 1]) under.add(new BoxGeometry(46, high - thick, 46).translate(0, (high - thick) / 2, 0), wood({ tone: "#d9c4ad" }), placed([middle + side * (wide / 2 - 60), -high, edge - 50]));
  const lime: Look = { tone: TONES.lime, rough: 0.95, fine: "grain", strong: 0.16, wide: 210 };
  const walls = new Solids()
    .add(new PlaneGeometry(6400, 3040).translate(0, 784, wall), lime)
    .add(new PlaneGeometry(4800, 3040).rotateY(Math.PI / 2).translate(-3200, 784, wall + 2400), lime)
    .add(new PlaneGeometry(4800, 3040).rotateY(-Math.PI / 2).translate(3200, 784, wall + 2400), lime)
    .done(make.painted);
  const floor = new Solids().add(new PlaneGeometry(7000, 3600).rotateX(-Math.PI / 2).translate(0, -high, 1500), { tone: TONES.oxide, rough: 0.45, fine: "mottled", strong: 0.3, wide: 420 }).done(make.painted);
  const all = [top, under.done(make.wood), walls, floor];
  for (const each of all) each.castShadow = false;
  return new Group().add(...all, inShade(wall, edge));
}

/** The corner between wall and desk, and the floor under it, where little light comes. */
function inShade(wall: number, edge: number): Object3D {
  const soft = (wide: number, high: number, dark: number, formula: string) => {
    const material = new ShaderMaterial({
      transparent: true, depthWrite: false, side: DoubleSide, uniforms: { uFar: reveal.far, uMiddle: reveal.middle }, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
      vertexShader: "varying vec2 vUv; varying vec3 vAt; void main() { vUv = uv; vAt = (modelMatrix * vec4(position, 1.)).xyz; gl_Position = projectionMatrix * viewMatrix * vec4(vAt, 1.); }",
      fragmentShader: `varying vec2 vUv; varying vec3 vAt; uniform float uFar; uniform vec3 uMiddle; void main() { if (distance(vAt, uMiddle) > uFar) discard; gl_FragColor = vec4(.10, .05, .03, ${dark.toFixed(2)} * (${formula})); }`,
    });
    return new Mesh(new PlaneGeometry(wide, high), material);
  };
  const onWall = soft(6400, 190, 0.34, "pow(clamp(1. - vUv.y, 0., 1.), 2.6)");
  onWall.position.set(0, 95, wall + 0.4);
  const onDesk = soft(1500, 150, 0.36, "pow(clamp(vUv.y, 0., 1.), 2.6)");
  onDesk.rotation.x = -Math.PI / 2;
  onDesk.position.set(80, 0.15, wall + 83);
  const below = soft(7000, 1500, 0.72, "1.");
  below.rotation.x = -Math.PI / 2;
  below.position.set(0, -735, edge - 700);
  return new Group().add(onWall, onDesk, below);
}
