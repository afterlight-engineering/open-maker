import { mp4, type Piece } from "./mp4";

const about = { width: 1080, height: 1350, rate: 30, reads: new Uint8Array([1, 100, 0, 40]) };
const piece = (one: number, long: number, shown = one): Piece => ({ data: new Uint8Array(long).fill(one + 1), timestamp: Math.round((shown * 1e6) / 30), key: one % 3 === 0 });
const read = (blob: Blob) => new Promise<Uint8Array>((got) => {
  const reader = new FileReader();
  reader.onload = () => got(new Uint8Array(reader.result as ArrayBuffer));
  reader.readAsArrayBuffer(blob);
});

/** Every box with where its inside begins, also those in others. */
function boxes(all: Uint8Array, from = 0, to = all.length, found: Record<string, [number, number]> = {}): Record<string, [number, number]> {
  const view = new DataView(all.buffer);
  for (let at = from; at < to; ) {
    const long = view.getUint32(at);
    const name = String.fromCharCode(...all.slice(at + 4, at + 8));
    expect(long).toBeGreaterThanOrEqual(8);
    expect(at + long).toBeLessThanOrEqual(to);
    found[name] = [at + 8, at + long];
    if (["moov", "trak", "mdia", "minf", "stbl", "dinf"].includes(name)) boxes(all, at + 8, at + long, found);
    at += long;
  }
  return found;
}

it("puts every picture where the table says it is", async () => {
  const pieces = [piece(0, 50), piece(1, 7), piece(2, 9), piece(3, 31)];
  const all = await read(mp4(pieces, about));
  const found = boxes(all);
  const view = new DataView(all.buffer);
  expect(Object.keys(found).slice(0, 2)).toEqual(["ftyp", "moov"]); // so that it plays while it loads
  const [places, sizes, keys] = [found.stco![0] + 8, found.stsz![0] + 12, found.stss![0] + 8];
  pieces.forEach(({ data }, one) => {
    const at = view.getUint32(places + one * 4);
    expect(view.getUint32(sizes + one * 4)).toBe(data.length);
    expect(all.slice(at, at + data.length)).toEqual(data);
  });
  expect([view.getUint32(keys), view.getUint32(keys + 4)]).toEqual([1, 4]);
  expect(found.ctts).toBeUndefined();
  expect(view.getUint32(found.mvhd![0] + 16) / view.getUint32(found.mvhd![0] + 12)).toBeCloseTo(4 / 30, 6);
});

it("says so when pictures are shown in another order than they are kept in", async () => {
  const all = await read(mp4([piece(0, 5, 0), piece(1, 5, 2), piece(2, 5, 1)], about));
  const at = boxes(all).ctts![0] + 8;
  const view = new DataView(all.buffer);
  expect([0, 1, 2].map((one) => view.getInt32(at + one * 8 + 4))).toEqual([0, 3000, -3000]);
});
