/** A value over the seconds of a scene: one for all of it, or what it is at some of them. In between it goes over smoothly, and never further than the values say. */
export type Track = number | [second: number, value: number][];

/** The value at any second. With `loops` the end goes over into the beginning without a jolt, also when a turn of the camera ends 360 degrees further on. */
export function follow(track: Track, long: number, loops = false): (second: number) => number {
  if (typeof track === "number") return () => track;
  const points = [...track].sort((a, b) => a[0] - b[0]);
  if (points[0]![0] > 0) points.unshift([0, points[0]![1]]);
  if (points.at(-1)![0] < long) points.push([long, points.at(-1)![1]]);
  const wide = points.slice(1).map((one, at) => one[0] - points[at]![0]);
  const steep = points.slice(1).map((one, at) => (wide[at]! ? (one[1] - points[at]![1]) / wide[at]! : 0));
  // where it turns back or rests it is flat, elsewhere it goes the middle way (Fritsch and Carlson)
  const between = (a: number, b: number) => (a * b <= 0 ? 0 : (2 * a * b) / (a + b));
  const ends = loops ? between(steep.at(-1)!, steep[0]!) : 0;
  const slopes = points.map((_, at) => (at === 0 || at === points.length - 1 ? ends : between(steep[at - 1]!, steep[at]!)));
  return (second) => {
    const now = Math.min(long, Math.max(0, second));
    let at = points.length - 2;
    while (at > 0 && points[at]![0] > now) at -= 1;
    const w = wide[at]!;
    if (!w) return points[at + 1]![1];
    const s = (now - points[at]![0]) / w;
    const [a, b] = [points[at]![1], points[at + 1]![1]];
    return (1 + 2 * s) * (1 - s) ** 2 * a + s * (1 - s) ** 2 * w * slopes[at]! + s * s * (3 - 2 * s) * b + s * s * (s - 1) * w * slopes[at + 1]!;
  };
}

/** How many rounds it has turned by each second, from how many it turns in one. With `loops` it is so many whole rounds in all that the last picture is the first. */
export function rounds(speed: Track, long: number, loops = false): (second: number) => number {
  const fast = follow(speed, long, loops);
  const FINE = 240;
  const many = Math.ceil(long * FINE);
  const sum = new Float64Array(many + 1);
  for (let one = 0; one < many; one += 1) sum[one + 1] = sum[one]! + fast((one + 0.5) / FINE) / FINE;
  const all = sum[many]!;
  const fits = loops && all > 0 ? Math.max(1, Math.round(all)) / all : 1;
  return (second) => {
    const at = Math.min(many, Math.max(0, second * FINE));
    const low = Math.min(many - 1, Math.floor(at));
    return (sum[low]! + (sum[low + 1]! - sum[low]!) * (at - low)) * fits;
  };
}
