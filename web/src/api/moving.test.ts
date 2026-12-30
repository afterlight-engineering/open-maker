import { api, Trouble } from "./client";

const kind = "application/vnd.open-maker.mesh-v1";
const sizes = { height: 120 };
const signal = new AbortController().signal;
const ask = () => api.moving("vase", 3, sizes, true, signal);
const parts = [{ name: "Base", triangles: 1 }, { name: "Tête 角", triangles: 1, on: "Base", bends: { from: -25, to: 45 } }];
const size_mm = [3, 1, 6];
const indices = [1, 0, 2, 3, 4, 5];

function pack(width: 4 | 8, point: number, listed = parts) {
  const vertices = [-0, point, -3.125, 5, 1, 6, 0, 1, 0, -0, point, -3.125, 5, 1, 6, 0, 1, 0];
  const metadata = new TextEncoder().encode(JSON.stringify({ ok: true, data: { mesh: { parts: listed }, size_mm }, error: null }));
  const start = 16 + Math.ceil(metadata.length / 8) * 8;
  const offset = start + vertices.length * width;
  const bytes = new ArrayBuffer(offset + indices.length * 4);
  new Uint32Array(bytes, 0, 4).set([metadata.length, vertices.length, indices.length, width]);
  new Uint8Array(bytes, 16, metadata.length).set(metadata);
  if (width === 8) new Float64Array(bytes, start, vertices.length).set(vertices);
  else new Float32Array(bytes, start, vertices.length).set(vertices);
  new Uint32Array(bytes, offset).set(indices);
  return { bytes, vertices };
}

function reply(bytes: ArrayBuffer) {
  const fetch = vi.fn(async () => new Response(bytes, { headers: { "Content-Type": kind } }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => { vi.unstubAllGlobals(); });

it.each([4, 8] as const)("gets the same drawing and part metadata with %i-byte coordinates", async (width) => {
  const { bytes, vertices } = pack(width, width === 4 ? 0.125 : 0.1);
  const fetch = reply(bytes);
  await expect(ask()).resolves.toEqual({ mesh: { parts, indices, vertices }, size_mm });
  expect(fetch).toHaveBeenCalledWith("/api/moving", expect.objectContaining({ signal, headers: expect.objectContaining({ Accept: kind }) }));
});

it("accepts legacy JSON and handles superseded jobs, lost connections and ordinary errors", async () => {
  const old = { mesh: { vertices: [0, 0, 0, 1, 0, 0, 0, 1, 0], indices: [1, 2, 0], parts: [] }, size_mm: [1, 1, 0] };
  const fetch = vi.fn().mockResolvedValueOnce(Response.json({ ok: true, data: old }))
    .mockResolvedValueOnce(Response.json({ ok: true, data: { mesh: null } }))
    .mockResolvedValueOnce(Response.json({ ok: false, error: { message: "Too narrow", code: "bad_sizes" } }, { status: 422 }))
    .mockRejectedValueOnce(new DOMException("Stopped", "AbortError"));
  vi.stubGlobal("fetch", fetch);
  await expect(ask()).resolves.toEqual(old);
  await expect(ask()).resolves.toEqual({ mesh: null });
  await expect(ask()).rejects.toMatchObject({ message: "Too narrow", code: "bad_sizes" });
  await expect(ask()).rejects.toMatchObject({ silent: true });
  expect(fetch).toHaveBeenCalledTimes(4);
});

it("refuses invalid frames without retrying the drawing", async () => {
  const { bytes } = pack(4, 0.125);
  const badIndex = bytes.slice(0);
  new Uint32Array(badIndex, badIndex.byteLength - 4)[0] = 6;
  const badCount = bytes.slice(0);
  new Uint32Array(badCount, 0, 4)[1] = 0xffffffff;
  const badWidth = bytes.slice(0);
  new Uint32Array(badWidth, 0, 4)[3] = 12;
  const badParts = pack(4, 0.125, [{ name: "Base", triangles: 1 }]).bytes;
  for (const data of [badIndex, badCount, badWidth, badParts, bytes.slice(0, -1), bytes.slice(0, 4), pack(8, NaN).bytes]) {
    const fetch = reply(data);
    await expect(ask()).rejects.toBeInstanceOf(Trouble);
    expect(fetch).toHaveBeenCalledTimes(1);
  }
});
