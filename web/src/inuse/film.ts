import { mp4, type Piece } from "./mp4";
import { Theatre, type Played, type Scenario } from "./theatre";

export const SHAPES = {
  "4:5": { says: "For a post", width: 1080, height: 1350 },
  "9:16": { says: "Upright", width: 1080, height: 1920 },
  "16:9": { says: "Wide", width: 1920, height: 1080 },
} as const;
export type Shape = keyof typeof SHAPES;

const RATE = 30;
/** So many pictures are put together for each one of the film: then shadows and edges are soft. */
const MANY = 12;
/** From the best that a browser may have to what nearly all have. */
const CODECS = ["avc1.640028", "avc1.4d0028", "avc1.42e028"];

export const canFilm = () => typeof VideoEncoder === "function" && typeof VideoFrame === "function";

/** Saves the whole scene as an MP4, picture by picture and not while it plays: so it is as smooth on a slow computer. `far` hears from 0 to 1 how far it is. */
export async function film(played: Played, says: Scenario, shape: Shape, far: (share: number) => void, stop: AbortSignal): Promise<Blob> {
  const { width, height } = SHAPES[shape];
  const setting = { width, height, framerate: RATE, bitrate: 18_000_000, avc: { format: "avc" as const } };
  let codec = "";
  for (const one of CODECS) if (!codec && (await VideoEncoder.isConfigSupported({ ...setting, codec: one }).catch(() => null))?.supported) codec = one;
  if (!codec) throw new Error("This browser can’t save a film. Chrome, Edge and Safari can.");

  const canvas = document.createElement("canvas");
  const theatre = new Theatre(canvas, played, says);
  const pieces: Piece[] = [];
  let reads: Uint8Array | null = null;
  let trouble: Error | null = null;
  const encoder = new VideoEncoder({
    output: (chunk, more) => {
      const its = more?.decoderConfig?.description;
      if (its) reads = new Uint8Array(ArrayBuffer.isView(its) ? its.buffer.slice(its.byteOffset, its.byteOffset + its.byteLength) : (its as ArrayBuffer).slice(0));
      const data = new Uint8Array(chunk.byteLength);
      chunk.copyTo(data);
      pieces.push({ data, timestamp: chunk.timestamp, key: chunk.type === "key" });
    },
    error: (error) => { trouble = error; },
  });
  try {
    theatre.size(width, height);
    encoder.configure({ ...setting, codec });
    const many = Math.round(says.long * RATE);
    for (let one = 0; one < many; one += 1) {
      stop.throwIfAborted();
      if (trouble) throw trouble as Error;
      theatre.draw(one / RATE, MANY);
      const picture = new VideoFrame(canvas, { timestamp: Math.round((one * 1e6) / RATE), duration: Math.round(1e6 / RATE) });
      encoder.encode(picture, { keyFrame: one % (2 * RATE) === 0 });
      picture.close();
      far((one + 1) / many);
      // the page stays awake, and the encoder comes along
      do await new Promise((go) => setTimeout(go, 0)); while (encoder.encodeQueueSize > 6);
    }
    await encoder.flush();
    if (!reads) throw new Error("The film came out without a beginning.");
    return mp4(pieces, { width, height, rate: RATE, reads });
  } finally {
    if (encoder.state !== "closed") encoder.close();
    theatre.dispose();
  }
}
