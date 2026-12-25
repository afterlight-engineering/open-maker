import type { Mesh } from "../api/types";

/** Reads what `packed` in `tools/try_out.py` wrote. How it lies in there is said there. */
export async function readShape(packed: ArrayBuffer): Promise<Mesh> {
  const all = await new Response(new Response(packed).body!.pipeThrough(new DecompressionStream("deflate"))).arrayBuffer();
  const [x, y, z, grid] = new Float32Array(all, 0, 4);
  const low = [x!, y!, z!];
  const [corners, triangles] = new Uint32Array(all, 16, 2) as unknown as [number, number];
  const halves = new Uint8Array(all, 24);
  const many = halves.length / 2;
  const number = (at: number) => halves[at]! + halves[many + at]! * 256;

  const vertices = new Array<number>(corners * 3);
  low.forEach((from, side) => {
    let on = 0;
    for (let at = 0; at < corners; at++) {
      const step = number(side * corners + at);
      on = (on + (step % 2 ? -(step + 1) / 2 : step / 2)) & 0xffff;
      vertices[at * 3 + side] = from + on * grid!;
    }
  });
  let newest = 0;
  const indices = Array.from({ length: triangles * 3 }, (_, at) => {
    const ago = number(corners * 3 + at);
    return ago ? newest - ago : newest++;
  });
  return { vertices, indices };
}

/** The file for a slicer, in millimetres and with Z up, like the ones of the app. */
export function stl({ vertices, indices }: Mesh): ArrayBuffer {
  const file = new DataView<ArrayBuffer>(new ArrayBuffer(84 + (indices.length / 3) * 50));
  file.setUint32(80, indices.length / 3, true);
  indices.forEach((corner, at) => {
    const place = 84 + Math.floor(at / 3) * 50 + 12 + (at % 3) * 12;
    for (const side of [0, 1, 2]) file.setFloat32(place + side * 4, vertices[corner * 3 + side]!, true);
  });
  return file.buffer;
}
