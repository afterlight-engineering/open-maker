import { CanvasTexture, Group, LinearFilter, Mesh, PlaneGeometry, SRGBColorSpace, Vector3 } from "three";
import { block, dice, Solids, type Look } from "./draw";
import type { Surfaces } from "./surfaces";

/** A deep window sill, the wooden window behind it, and outside a garden that is far out of focus. The sill is at y = 0. */

/** The sun comes in from the side and a little from behind, so that the window throws its shadow on the sill. */
export const THROUGH = new Vector3(-1, 1.05, -0.5).normalize();

export function sill(make: Surfaces, night: boolean, { window, edge }: { window: number; edge: number }): Group {
  const [wide, high, thick] = [1180, 1250, 34];
  const lime: Look = { tone: "#e9dcc2", rough: 0.95, fine: "grain", strong: 0.16, wide: 210 };
  const paint: Look = { tone: "#dfe3d8", rough: 0.55, fine: "grain", strong: 0.06, wide: 160 };
  const deep = edge - window;

  const board = new Solids().add(block(wide + 90, thick, deep + 24, 3), { tone: "#ffffff", rough: 0, fine: "wood", strong: 0.2 }, [0, -thick, window + deep / 2 + 12]).done(make.wood);
  const walls = new Solids()
    .add(new PlaneGeometry(deep, high).rotateY(Math.PI / 2).translate(-wide / 2, high / 2, window + deep / 2), lime)
    .add(new PlaneGeometry(deep, high).rotateY(-Math.PI / 2).translate(wide / 2, high / 2, window + deep / 2), lime)
    .add(new PlaneGeometry(2600, high + 1200).translate(-wide / 2 - 1300, high / 2 - 200, edge), lime)
    .add(new PlaneGeometry(2600, high + 1200).translate(wide / 2 + 1300, high / 2 - 200, edge), lime)
    .add(new PlaneGeometry(wide + 20, 800).translate(0, -400 - thick, edge), lime)
    .done(make.painted);
  walls.castShadow = false;

  const frame = new Solids();
  const rail = (across: number, up: number, along: number, x: number, y: number, z = 0) => frame.add(block(across, up, along, 3), paint, [x, y, window + z]);
  for (const side of [-1, 1]) rail(46, high, 62, side * (wide / 2 - 23), 0);
  rail(wide, 40, 66, 0, 0);
  rail(wide, 46, 62, 0, high - 46);
  // two wings, which meet left of the middle, and a bar across each
  const post = -90;
  rail(54, high - 80, 54, post, 40);
  for (const [from, to] of [[-wide / 2 + 46, post - 27], [post + 27, wide / 2 - 46]] as const) {
    const [middle, across] = [(from + to) / 2, to - from];
    for (const x of [from + 17, to - 17]) rail(34, high - 90, 40, x, 42);
    rail(across, 40, 40, middle, 42);
    rail(across, 24, 32, middle, 640);
  }
  // its handle
  frame.add(block(16, 58, 12, 4), { tone: "#b98f4a", rough: 0.35, metal: 1 }, [post, 470, window + 32]).add(block(13, 96, 13, 5), { tone: "#b98f4a", rough: 0.3, metal: 1 }, [post, 412, window + 44]);

  const all = new Group().add(board, walls, frame.done(make.painted));
  const outside = new Mesh(new PlaneGeometry(7600, 4750), make.screen(garden(night), night ? 0.5 : 1.25));
  outside.position.set(0, 760, window - 3600);
  return all.add(outside);
}

/** Sky over trees, as an eye sees them that looks at something near: soft round spots, one over the other. */
function garden(night: boolean): CanvasTexture | null {
  const canvas = document.createElement("canvas");
  [canvas.width, canvas.height] = [1024, 640];
  const on = canvas.getContext("2d");
  if (!on) return null;
  const sky = on.createLinearGradient(0, 0, 0, 640);
  for (const [at, tone] of night ? ([[0, "#0c1436"], [0.55, "#24305e"], [1, "#141a34"]] as const) : ([[0, "#cfe2ee"], [0.4, "#eef1e8"], [1, "#cfd8b0"]] as const)) sky.addColorStop(at, tone);
  on.fillStyle = sky;
  on.fillRect(0, 0, 1024, 640);
  const chance = dice(77);
  const greens = night ? ["#101a2c", "#16233a", "#0d1626"] : ["#7f9a55", "#93ab63", "#6a8648", "#a9bb78", "#58743e"];
  const spot = (x: number, y: number, large: number, tone: string, strong: number) => {
    const soft = on.createRadialGradient(x, y, large * 0.45, x, y, large);
    soft.addColorStop(0, tone + Math.round(strong * 255).toString(16).padStart(2, "0"));
    soft.addColorStop(1, `${tone}00`);
    on.fillStyle = soft;
    on.fillRect(x - large, y - large, 2 * large, 2 * large);
  };
  // the crowns of the trees: higher to the right, open to the left
  for (let one = 0; one < 420; one += 1) {
    const x = chance() * 1100 - 40;
    const top = 330 - 170 * (Math.max(0, x) / 1024) ** 1.4 + 46 * Math.sin(x / 70);
    const y = top + chance() ** 0.8 * (700 - top);
    spot(x, y, 34 + chance() * 60, greens[Math.floor(chance() * greens.length)]!, 0.32 + chance() * 0.3);
  }
  // light between the leaves, or a few windows far away
  for (let one = 0; one < (night ? 9 : 60); one += 1) spot(chance() * 1024, 250 + chance() * 330, (night ? 9 : 10) + chance() * 16, night ? "#ffcf86" : "#f7f3cf", night ? 0.75 : 0.22);
  const made = new CanvasTexture(canvas);
  made.colorSpace = SRGBColorSpace;
  made.minFilter = LinearFilter;
  made.generateMipmaps = false;
  return made;
}
