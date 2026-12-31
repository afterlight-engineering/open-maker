import type { PartGeometry } from "./geometry";

const following = (i: number) => i % 3 === 2 ? i - 2 : i + 1;

export interface Input {
  indices: Uint32Array;
  vertices: Float32Array;
  sides: Int32Array;
  normal: Float32Array;
  counts: number[];
}

export function prepare({ mesh, parts, sides, solid, surface }: PartGeometry): Input | null {
  if (mesh.indices.length < 300_000 || solid.across.includes(-1)) return null;
  return {
    vertices: Float32Array.from(mesh.vertices), indices: Uint32Array.from(mesh.indices), sides,
    normal: surface.getAttribute("normal").array as Float32Array,
    counts: parts.length ? parts.map((part) => part.triangles * 3) : [mesh.indices.length],
  };
}

/** Work within each part's own triangles. The ranges on the original geometry stay intact. */
export function dragCorners({ indices, vertices, sides, normal, counts }: Input) {
  const result = new Map<number, Uint32Array>();
  if (counts.reduce((n, v) => n + v, 0) !== indices.length) return result;
  const scene = counts.length > 1 ? sceneSpan(indices, vertices) : 0;
  let start = 0, line = 0;
  for (const size of counts) {
    const end = start + size;
    const from = line;
    while (line < sides.length && sides[line]! < end) line++;
    if (size >= 3_000) {
      const corners = reduce(indices.subarray(start, end), vertices, sides.subarray(from, line), normal.subarray(3 * start, 3 * end), start, scene);
      if (corners) result.set(start, corners);
    }
    start = end;
  }
  return result;
}

function sceneSpan(indices: Uint32Array, vertices: Float32Array) {
  let extent = 0;
  for (let axis = 0; axis < 3; axis++) {
    let low = Infinity, high = -Infinity;
    for (const i of indices) {
      const x = vertices[3 * i + axis]!;
      low = Math.min(low, x);
      high = Math.max(high, x);
    }
    extent = Math.max(extent, high - low);
  }
  return extent;
}

/** A draw list for the held preview only. Each entry indexes an existing
 * expanded corner, so a twist or blend can reuse it throughout the drag. */
function reduce(source: Uint32Array, vertices: Float32Array, sides: Int32Array, normal: Float32Array, start: number, scene: number) {
  let begin = Infinity, end = -1;
  for (const a of source) {
    begin = Math.min(begin, a);
    end = Math.max(end, a);
  }
  if (end >= vertices.length / 3 || end - begin > source.length) return null;
  const v = vertices.subarray(3 * begin, 3 * (end + 1));
  const index = source.map((a) => a - begin);
  const count = v.length / 3;
  const first = new Int32Array(count).fill(-1), next = new Int32Array(index.length);
  const fixed = new Uint8Array(count);
  const shared = new Int32Array(count).fill(-1);
  for (let i = 0; i < index.length; i++) {
    const a = index[i]!;
    next[i] = first[a]!;
    first[a] = i;
  }
  for (const side of sides) {
    const i = side - start;
    fixed[index[i]!] = fixed[index[following(i)]!] = 1;
  }
  let span = 0;
  for (let axis = 0; axis < 3; axis++) {
    let low = 0, high = 0;
    for (let a = 1; a < count; a++) {
      // With shared or sparse indices, unrelated IDs between this
      // part's first and last vertex must not affect its bounds or error limit.
      if (first[a] === -1) continue;
      if (v[3 * a + axis]! < v[3 * low + axis]!) low = a;
      if (v[3 * a + axis]! > v[3 * high + axis]!) high = a;
    }
    fixed[low] = fixed[high] = 1;
    span = Math.max(span, v[3 * high + axis]! - v[3 * low + axis]!);
  }

  // A small piece fills less of the view in an assembly. Cap the allowance
  // even if the other pieces are very far away or the user zooms in.
  const limit = (Math.min((scene || span) / 40, span / 14)) ** 2;
  // Allow half a pixel of normal displacement at 600 pixels across the
  // assembly, capped at the same allowance for a piece spanning 60 pixels.
  const deviation = Math.min((scene || span) / 1200, span / 120);

  // Only contract a short edge with exactly two common neighbours. Never
  // move its destination within a pass, bridge two sheets, or turn over a surviving face.
  const ring = new Int32Array(32);
  function squared(a: number, b: number) {
    const x = v[3 * a]!, y = v[3 * a + 1]!, z = v[3 * a + 2]!;
    return (v[3 * b]! - x) ** 2 + (v[3 * b + 1]! - y) ** 2 + (v[3 * b + 2]! - z) ** 2;
  }
  function collapse(a: number) {
    let n = 0, target = -1, cost = limit;
    for (let i = first[a]!; i >= 0; i = next[i]!) {
      const j = following(i), b = index[j]!, c = index[following(j)]!;
      if (a === b || a === c || b === c) continue;
      if (n === ring.length || shared[b] === a) return;
      ring[n++] = i;
      shared[b] = a;
      const distance = squared(a, b);
      if (distance < cost) { target = b; cost = distance; }
    }
    if (n < 4 || target < 0) return;
    // On a curved wall the nearest corner may turn a face over. Try the
    // other short edges with the same link, deviation and orientation tests.
    if (contract(a, target, n)) return;
    for (let k = 0; k < n; k++) {
      const b = index[following(ring[k]!)]!;
      if (b === target) continue;
      if (squared(a, b) < limit && contract(a, b, n)) return;
    }
  }
  function contract(a: number, target: number, n: number) {
    let common = 0, degree = 0;
    for (let i = first[target]!; i >= 0; i = next[i]!) {
      if (++degree > 48) return false;
      const j = following(i), b = index[j]!, c = index[following(j)]!;
      if (target !== b && target !== c && b !== c && shared[b] === a) common++;
    }
    if (common !== 2) return false;
    const x = v[3 * a]!, y = v[3 * a + 1]!, z = v[3 * a + 2]!;
    const tx = v[3 * target]!, ty = v[3 * target + 1]!, tz = v[3 * target + 2]!;
    for (let k = 0; k < n; k++) {
      const i = ring[k]!, j = following(i);
      const b = index[j]!, c = index[following(j)]!;
      const nx = normal[3 * i]!, ny = normal[3 * i + 1]!, nz = normal[3 * i + 2]!;
      if (Math.abs((tx - x) * nx + (ty - y) * ny + (tz - z) * nz) > deviation) return false;
      if (b === target || c === target) continue;
      const ux = v[3 * b]! - tx, uy = v[3 * b + 1]! - ty, uz = v[3 * b + 2]! - tz;
      const vx = v[3 * c]! - tx, vy = v[3 * c + 1]! - ty, vz = v[3 * c + 2]! - tz;
      const dx = uy * vz - uz * vy, dy = uz * vx - ux * vz, dz = ux * vy - uy * vx;
      if (dx * nx + dy * ny + dz * nz <= 0.85 * Math.sqrt(dx * dx + dy * dy + dz * dz)) return false;
    }
    first[a] = -1;
    fixed[target] = 1;
    for (let k = 0; k < n; k++) {
      const i = ring[k]!;
      index[i] = target;
      next[i] = first[target]!;
      first[target] = i;
    }
    return true;
  }
  const protectedVertices = fixed.slice();
  for (let pass = 0; pass < 3; pass++) {
    if (pass) {
      shared.fill(-1);
      fixed.set(protectedVertices);
    }
    for (let a = 0; a < count; a++) if (!fixed[a] && first[a]! >= 0) collapse(a);
  }
  // Address the original buffer by the first occurrence of each retained vertex.
  for (let i = 0; i < index.length; i++) first[source[i]! - begin] = start + i;
  let used = 0;
  for (let i = 0; i < index.length; i += 3) {
    const a = index[i]!, b = index[i + 1]!, c = index[i + 2]!;
    if (a === b || a === c || b === c) continue;
    index[used++] = first[a]!;
    index[used++] = first[b]!;
    index[used++] = first[c]!;
  }
  return used && used < index.length * 0.8 ? index.slice(0, used) : null;
}
