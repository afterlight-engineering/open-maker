import type { Mesh } from "./types";

export const meshType = "application/vnd.open-maker.mesh-v1";

/** The counts are little-endian. Check the entire layout before allocating either list.
 * Keep the usual mutable number arrays that the viewer and editing tools share. */
export function readMesh(buffer: ArrayBuffer) {
  const header = new DataView(buffer);
  const bytes = header.getUint32(0, true);
  const nv = header.getUint32(4, true);
  const ni = header.getUint32(8, true);
  const width = header.getUint32(12, true);
  const start = 16 + Math.ceil(bytes / 8) * 8;
  const offset = start + nv * width;
  if ((width !== 4 && width !== 8) || !nv || !ni || nv % 3 || ni % 3 || buffer.byteLength !== offset + ni * 4) return null;
  const text = new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(buffer, 16, bytes));
  const reply = JSON.parse(text) as { ok: boolean; data: { mesh: Mesh; size_mm: number[] } };
  if (!reply.ok || !reply.data?.mesh || !Array.isArray(reply.data.size_mm) || reply.data.size_mm.length !== 3 || !reply.data.size_mm.every(Number.isFinite)) return null;
  const mesh = reply.data.mesh;
  if (!Array.isArray(mesh.parts)) return null;
  let total = 0;
  for (const part of mesh.parts) {
    if (!Number.isSafeInteger(part.triangles) || part.triangles <= 0) return null;
    total += part.triangles;
  }
  if (mesh.parts.length && total * 3 !== ni) return null;
  const points = width === 4 ? new Float32Array(buffer, start, nv) : new Float64Array(buffer, start, nv);
  const corners = new Uint32Array(buffer, offset, ni);
  const vertices = new Array<number>(nv);
  const indices = new Array<number>(ni);
  for (let i = 0; i < nv; i++) {
    if (!Number.isFinite(points[i])) return null;
    vertices[i] = points[i]!;
  }
  for (let i = 0; i < ni; i++) {
    if (corners[i]! >= nv / 3) return null;
    indices[i] = corners[i]!;
  }
  mesh.vertices = vertices;
  mesh.indices = indices;
  return reply;
}
