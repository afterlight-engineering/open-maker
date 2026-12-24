/** One picture as the browser's encoder gives it. Times are in millionths of a second. */
export interface Piece {
  data: Uint8Array;
  timestamp: number;
  key: boolean;
}

export interface About {
  width: number;
  height: number;
  /** Pictures in a second. */
  rate: number;
  /** How the pictures have to be read: the encoder says it with the first one (avcC). */
  reads: Uint8Array;
}

const CLOCK = 90_000; // ticks in a second, as usual for video

const bytes = (...parts: (number[] | Uint8Array | string)[]): Uint8Array => {
  const all = parts.map((part) => (typeof part === "string" ? Uint8Array.from(part, (one) => one.charCodeAt(0)) : Uint8Array.from(part)));
  const whole = new Uint8Array(all.reduce((sum, { length }) => sum + length, 0));
  let at = 0;
  for (const part of all) {
    whole.set(part, at);
    at += part.length;
  }
  return whole;
};
const two = (value: number) => [(value >> 8) & 255, value & 255];
const four = (value: number) => [(value >>> 24) & 255, (value >>> 16) & 255, (value >>> 8) & 255, value & 255];
const fours = (values: number[]) => {
  const all = new Uint8Array(values.length * 4);
  const view = new DataView(all.buffer);
  values.forEach((value, at) => view.setInt32(at * 4, value));
  return all;
};
const nothing = (many: number) => new Array<number>(many).fill(0);
const box = (name: string, ...inside: (number[] | Uint8Array | string)[]) => {
  const whole = bytes(...inside);
  return bytes(four(whole.length + 8), name, whole);
};
/** Most boxes begin with a version and three flags. */
const full = (name: string, version: number, flags: number, ...inside: (number[] | Uint8Array | string)[]) => box(name, [version], four(flags).slice(1), ...inside);
const STRAIGHT = [...four(0x10000), ...nothing(12), ...four(0x10000), ...nothing(12), ...four(0x40000000)];

/** An MP4 with one film in H.264, and nothing else. What it says about itself comes first, so that it begins to play while it loads. */
export function mp4(pieces: Piece[], { width, height, rate, reads }: About): Blob {
  const tick = Math.round(CLOCK / rate);
  const long = pieces.length * tick;
  // an encoder may give the pictures in another order than they are shown in
  const later = pieces.map(({ timestamp }, at) => Math.round((timestamp / 1e6) * CLOCK) - at * tick);
  const entry = box("avc1", nothing(6), two(1), nothing(16), two(width), two(height), four(0x480000), four(0x480000), four(0), two(1), nothing(32), two(24), [255, 255],
    box("avcC", reads), box("colr", "nclx", two(1), two(1), two(1), [0]));
  const table = (from: number) => {
    let at = from;
    const places = pieces.map(({ data }) => (at += data.length) - data.length);
    return box("stbl",
      full("stsd", 0, 0, four(1), entry),
      full("stts", 0, 0, four(1), four(pieces.length), four(tick)),
      full("stss", 0, 0, four(pieces.filter(({ key }) => key).length), fours(pieces.flatMap(({ key }, one) => (key ? [one + 1] : [])))),
      ...(later.some((one) => one !== 0) ? [full("ctts", 1, 0, four(later.length), fours(later.flatMap((one) => [1, one])))] : []),
      full("stsc", 0, 0, four(1), four(1), four(1), four(1)),
      full("stsz", 0, 0, four(0), four(pieces.length), fours(pieces.map(({ data }) => data.length))),
      full("stco", 0, 0, four(pieces.length), fours(places)));
  };
  const says = (from: number) => box("moov",
    full("mvhd", 0, 0, nothing(8), four(CLOCK), four(long), four(0x10000), two(0x100), nothing(10), STRAIGHT, nothing(24), four(2)),
    box("trak",
      full("tkhd", 0, 3, nothing(8), four(1), nothing(4), four(long), nothing(8), nothing(8), STRAIGHT, four(width * 0x10000), four(height * 0x10000)),
      box("mdia",
        full("mdhd", 0, 0, nothing(8), four(CLOCK), four(long), two(0x55c4), two(0)),
        full("hdlr", 0, 0, nothing(4), "vide", nothing(12), "Film\0"),
        box("minf", full("vmhd", 0, 1, nothing(8)), box("dinf", full("dref", 0, 0, four(1), full("url ", 0, 1))), table(from)))));
  const kind = box("ftyp", "isom", four(0x200), "isomiso2avc1mp41");
  const sum = pieces.reduce((all, { data }) => all + data.length, 0);
  const from = kind.length + says(0).length + 8; // it is as long whatever the places are
  return new Blob([kind, says(from), bytes(four(sum + 8), "mdat"), ...pieces.map(({ data }) => data)] as BlobPart[], { type: "video/mp4" });
}
