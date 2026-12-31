import { dragCorners, type Input } from "./drag";

self.onmessage = ({ data }: MessageEvent<Input>) => {
  const ranges = dragCorners(data);
  self.postMessage(ranges, { transfer: [...ranges.values()].map((a) => a.buffer) });
};
