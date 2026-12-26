import {
  ACESFilmicToneMapping, BufferAttribute, BufferGeometry, DirectionalLight, DoubleSide, EdgesGeometry, HemisphereLight, LineBasicMaterial, LineSegments, Mesh, MeshStandardMaterial,
  PCFShadowMap, PerspectiveCamera, PlaneGeometry, Scene, ShadowMaterial, Vector3, WebGLRenderer,
} from "three";
import { lit } from "../filaments/lit";
import { AGAIN } from "../lib/again";
import { mainOf, partsOf } from "../lib/colours";
import { below } from "../lib/below";

/** Small pictures of designs, drawn here from the design as it stands when it is opened, and with the light of the large view. */

const SIDE = 400;
const EYE = new Vector3(0.6, -1, 0.75).normalize();
const SUN = [-45, -60, 150] as const;
const FIELD = 30;
const TOO_MANY_FOR_EDGES = 40_000;

const drawn = new Map<string, string>();
const soon: (() => Promise<void>)[] = [];
const late: (() => Promise<void>)[] = [];
let draws = false;
let renderer: WebGLRenderer | null = null;

/** The picture if it was drawn before, or "". */
export const pictureNow = (design: string, number: number, colour: string) => drawn.get(`${design}/${number}${colour}`) ?? "";

/** One after the other, so that a long list of designs doesn't hold the page up. "" when there is nothing to draw. When the server can't answer it is asked again, and the others go on meanwhile. `later`: after all the others, as the tree is less to look at than the tiles beside it. */
export function pictureOf(design: string, number: number, colour: string, later = false): Promise<string> {
  const key = `${design}/${number}${colour}`;
  return new Promise((done) => {
    const ask = (time: number) => {
      (later ? late : soon).push(async () => {
        const after = (await tried()) ? undefined : AGAIN[time];
        if (after === undefined) done(pictureNow(design, number, colour));
        else window.setTimeout(() => ask(time + 1), after);
      });
      if (!draws) void drawAll();
    };
    /** Whether that settles it, with a picture or without one. */
    const tried = async (): Promise<boolean> => {
      try {
        if (!drawn.has(key)) {
          const answer = await fetch(below(`/api/designs/${design}/${number}.stands`)).catch(() => null);
          if (!answer || answer.status === 429 || answer.status >= 500) return false;
          const corners = answer.ok ? cornersOf(await answer.arrayBuffer()) : null;
          const parts = JSON.parse(decodeURIComponent(answer.headers.get("Open-Maker-Parts") ?? "null")) as [string, number][] | null;
          const picture = corners ? draw(corners, colour, parts ?? undefined) : "";
          if (picture) drawn.set(key, picture);
        }
      } catch {
        // a design without a picture is still a design
      }
      return true;
    };
    ask(0);
  });
}

async function drawAll() {
  draws = true;
  for (let next = soon.shift() ?? late.shift(); next; next = soon.shift() ?? late.shift()) await next();
  draws = false;
  rest();
}

/** The corners of a binary STL file, three numbers each. */
export function cornersOf(file: ArrayBuffer): Float32Array | null {
  if (file.byteLength < 84) return null;
  const view = new DataView(file);
  const count = view.getUint32(80, true);
  if (count === 0 || file.byteLength !== 84 + 50 * count) return null;
  const corners = new Float32Array(count * 9);
  for (let face = 0; face < count; face++) {
    for (let at = 0; at < 9; at++) corners[face * 9 + at] = view.getFloat32(84 + face * 50 + 12 + at * 4, true);
  }
  return corners;
}

/** The design on nothing, in the middle of a square, with the beginning of its shadow. `parts`: their names, and how many triangles each has. */
function draw(corners: Float32Array, colour: string, parts: [string, number][] = [["", corners.length / 9]]): string {
  if (!renderer) {
    renderer = new WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setSize(SIDE, SIDE, false);
    renderer.toneMapping = ACESFilmicToneMapping; // as the large view has it
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = PCFShadowMap;
  }
  const surface = new BufferGeometry();
  surface.setAttribute("position", new BufferAttribute(corners, 3));
  surface.computeVertexNormals();
  surface.computeBoundingBox();
  const { min, max } = surface.boundingBox!;
  const middle = min.clone().add(max).multiplyScalar(0.5);
  const reach = min.distanceTo(max) / 2;

  const scene = new Scene();
  const own = partsOf(colour);
  const materials = parts.map(([name]) => new MeshStandardMaterial({ color: lit(own.get(name) ?? mainOf(colour)), roughness: 0.7, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));
  parts.reduce((from, [, triangles], at) => (surface.addGroup(from, triangles * 3, at), from + triangles * 3), 0);
  const shape = new Mesh(surface, materials);
  shape.castShadow = true;
  scene.add(shape);
  const edges = corners.length / 9 <= TOO_MANY_FOR_EDGES ? new EdgesGeometry(surface, 28) : null;
  const pen = new LineBasicMaterial({ color: "#232321", transparent: true, opacity: 0.28 });
  if (edges) scene.add(new LineSegments(edges, pen));
  const floor = new PlaneGeometry(reach * 8, reach * 8);
  const shade = new ShadowMaterial({ color: "#4a4530", opacity: 0.22 });
  const ground = new Mesh(floor, shade);
  ground.position.set(middle.x, middle.y, min.z);
  ground.receiveShadow = true;
  scene.add(ground);

  // The lamps of the large view. There Y points up, here it is Z, as in the design.
  const sky = new HemisphereLight("#ffffff", "#b9b09a", 1.5);
  sky.position.set(0, 0, 1);
  scene.add(sky);
  for (const [x, y, z, bright] of [[...SUN, 1.7], [90, -40, 50, 0.5], [-20, -40, -120, 0.5]] as const) {
    const lamp = new DirectionalLight("#ffffff", bright);
    lamp.position.set(x, y, z).normalize().multiplyScalar(reach * 4).add(middle);
    lamp.target.position.copy(middle);
    scene.add(lamp, lamp.target);
    if (bright < 1) continue;
    lamp.castShadow = true;
    lamp.shadow.mapSize.set(1024, 1024);
    lamp.shadow.radius = 6;
    Object.assign(lamp.shadow.camera, { left: -reach * 1.6, right: reach * 1.6, top: reach * 1.6, bottom: -reach * 1.6, near: reach, far: reach * 8 });
  }

  const away = reach / Math.sin((FIELD * Math.PI) / 360);
  const camera = new PerspectiveCamera(FIELD, 1, away / 50, away * 6);
  camera.up.set(0, 0, 1);
  camera.position.copy(middle).addScaledVector(EYE, away);
  camera.lookAt(middle);
  camera.updateMatrixWorld();
  // The design itself stands in the middle and fills the picture. Its shadow doesn't count, and may run out of it.
  const [low, high] = [new Vector3(1, 1, 0), new Vector3(-1, -1, 0)];
  const corner = new Vector3();
  for (let at = 0; at < corners.length; at += 3) {
    corner.set(corners[at]!, corners[at + 1]!, corners[at + 2]!).project(camera);
    low.min(corner);
    high.max(corner);
  }
  const side = (Math.max(high.x - low.x, high.y - low.y) / 2) * 1.2;
  camera.setViewOffset(1, 1, ((low.x + high.x) / 2 + 1) / 2 - side / 2, (1 - (low.y + high.y) / 2) / 2 - side / 2, side, side);
  renderer.render(scene, camera);
  const picture = renderer.domElement.toDataURL("image/webp", 0.9);
  [surface, edges, ...materials, pen, floor, shade].forEach((one) => one?.dispose());
  return picture;
}

/** The browser allows only a few of these at a time, and the large view needs one. */
function rest() {
  renderer?.dispose();
  renderer?.forceContextLoss();
  renderer = null;
}
