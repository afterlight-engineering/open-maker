import { BoxGeometry, BufferAttribute, type BufferGeometry, Color, ConeGeometry, CylinderGeometry, ExtrudeGeometry, Matrix4, Quaternion, Shape, ShapeGeometry, SphereGeometry, Vector3 } from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Point } from "./mass";
import { PEN, PHONE, type Look } from "./things";

/** Simple forms made in code, each thing as one piece with its colours in it, so that the graphics card is asked once for each. */
function joinedForm(parts: [BufferGeometry, string, Matrix4?][]): BufferGeometry {
  const plain = parts.map(([form, colour, at]) => {
    const one = form.index ? form.toNonIndexed() : form;
    one.deleteAttribute("uv");
    if (at) one.applyMatrix4(at);
    const { r, g, b } = new Color(colour);
    one.setAttribute("color", new BufferAttribute(new Float32Array(one.getAttribute("position").count * 3).map((_, slot) => [r, g, b][slot % 3]!), 3));
    if (one !== form) form.dispose();
    return one;
  });
  const whole = mergeGeometries(plain);
  plain.forEach((one) => one.dispose());
  return whole;
}

const UP = new Vector3(0, 1, 0);
/** Everything here is round about the y axis when it is made. This lays it from one point towards another. */
const along = (from: Point, to: Point, far = 0): Matrix4 => {
  const [a, b] = [new Vector3(...from), new Vector3(...to)];
  const way = b.clone().sub(a).normalize();
  return new Matrix4().compose(a.addScaledVector(way, far), new Quaternion().setFromUnitVectors(UP, way), new Vector3(1, 1, 1));
};
const moved = (x: number, y: number, z: number) => new Matrix4().makeTranslation(x, y, z);

function rounded(wide: number, high: number, r: number): Shape {
  const [x, y] = [wide / 2, high / 2];
  const shape = new Shape().moveTo(-x + r, -y).lineTo(x - r, -y);
  shape.absarc(x - r, -y + r, r, -Math.PI / 2, 0, false).lineTo(x, y - r);
  shape.absarc(x - r, y - r, r, 0, Math.PI / 2, false).lineTo(-x + r, y);
  shape.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI, false).lineTo(-x, -y + r);
  shape.absarc(-x + r, -y + r, r, Math.PI, 1.5 * Math.PI, false);
  return shape;
}

const PENS = ["#2e54ff", "#c0392b", "#153a29"];
const LEAVES = ["#6f8a4a", "#84a05a", "#5c7640"];

/** z is up, as in the sums. */
export function formOf(look: Look): BufferGeometry {
  if (look.kind === "phone") {
    const edge = 1;
    const body = new ExtrudeGeometry(rounded(PHONE.wide - 2 * edge, PHONE.high - 2 * edge, 10), { depth: PHONE.thick - 2 * edge, bevelSize: edge, bevelThickness: edge, bevelSegments: 2, curveSegments: 8 });
    const glass = new ShapeGeometry(rounded(PHONE.wide - 5, PHONE.high - 5, 8), 8);
    const upright = new Matrix4().makeRotationX(Math.PI / 2); // its glass looks at us
    return joinedForm([
      [body, "#5d6675", new Matrix4().multiplyMatrices(look.pose, upright).multiply(moved(0, 0, -PHONE.thick / 2 + edge))],
      [glass, "#1b2338", new Matrix4().multiplyMatrices(look.pose, upright).multiply(moved(0, 0, PHONE.thick / 2 + 0.1))],
    ]);
  }
  if (look.kind === "pens") {
    const r = PEN.thick / 2;
    return joinedForm(
      look.pens.flatMap(({ foot, top }, at): [BufferGeometry, string, Matrix4][] => {
        const colour = PENS[at % PENS.length]!;
        return [
          [new ConeGeometry(r * 0.9, 12, 16).rotateX(Math.PI), "#dedacd", along(foot, top, 6)],
          [new CylinderGeometry(r, r * 0.9, PEN.long - 58, 16), "#f3f1ea", along(foot, top, 12 + (PEN.long - 58) / 2)],
          [new CylinderGeometry(r * 1.02, r * 1.02, 34, 16), colour, along(foot, top, PEN.long - 29)],
          [new CylinderGeometry(r * 0.55, r * 0.7, 12, 16), colour, along(foot, top, PEN.long - 6)],
        ];
      }),
    );
  }
  const { level, spot, rows, middle, wide, tall } = look;
  const soil = rows.map(([from, to, y]): [BufferGeometry, string, Matrix4] => [new BoxGeometry(to - from, spot * 1.02, 0.6), "#5f4a39", moved((from + to) / 2, y, level - 0.3)]);
  const leaves = Array.from({ length: 15 }, (_, at): [BufferGeometry, string, Matrix4] => {
    // Three rings of leaves, the inner ones steeper: so many small pots have one.
    const ring = at < 7 ? 0 : at < 12 ? 1 : 2;
    const [first, many, lean, long] = [[0, 7, 1.05, 0.55], [7, 5, 0.62, 0.62], [12, 3, 0.24, 0.7]][ring] as [number, number, number, number];
    const way = ((at - first + ring * 0.5) / many) * 2 * Math.PI;
    const reach = Math.min(tall, wide * 0.9) * long;
    const to: Point = [middle[0] + Math.cos(way) * Math.sin(lean), middle[1] + Math.sin(way) * Math.sin(lean), level + Math.cos(lean)];
    const leaf = new SphereGeometry(1, 12, 10).scale(reach * 0.17, reach * 0.52, reach * 0.17);
    return [leaf, LEAVES[(at + ring) % 3]!, along([middle[0], middle[1], level], to, reach * 0.48)];
  });
  return joinedForm([...soil, ...leaves]);
}
