import type { Mesh, Size } from "../api/types";
import type { Drawn, Stand } from "./follow";

/** A hint for the display only. The underlying mesh always belongs to a real drawing. */
export type Axial = { kind: "twist" | "depth" | "scale"; move: (display: Float32Array) => void } | { kind: "scale" };

const RAD = Math.PI / 180;
const RAYS = 64;
const TAU = 2 * Math.PI;
const phase = (i: number) => TAU * i / RAYS;
const cosine = Array.from({ length: RAYS }, (_, i) => Math.cos(phase(i)));
const sine = Array.from({ length: RAYS }, (_, i) => Math.sin(phase(i)));
const PLANES = 16;
const MAX_FACES = 300_000;

/** Where a triangle crosses a horizontal plane, intersect its line segment with evenly spaced rays. */
function sample(v: number[], a: number, b: number, c: number, z: number, { outside, inside, hits }: Section) {
  const along = (z - v[a + 2]!) / (v[b + 2]! - v[a + 2]!);
  const across = (z - v[a + 2]!) / (v[c + 2]! - v[a + 2]!);
  const x = v[a]! + along * (v[b]! - v[a]!);
  const y = v[a + 1]! + along * (v[b + 1]! - v[a + 1]!);
  const u = v[a]! + across * (v[c]! - v[a]!);
  const w = v[a + 1]! + across * (v[c + 1]! - v[a + 1]!);
  const from = Math.atan2(y, x);
  let to = Math.atan2(w, u);
  if (to - from > Math.PI) to -= TAU;
  if (from - to > Math.PI) to += TAU;
  if (Math.abs(to - from) > 0.3) return false;
  const first = Math.ceil(Math.min(from, to) * RAYS / TAU);
  const end = Math.ceil(Math.max(from, to) * RAYS / TAU);
  for (let i = first; i < end; i++) {
    const k = (i + RAYS) % RAYS;
    const radius = (x * w - y * u) / (cosine[k]! * (w - y) - sine[k]! * (u - x));
    if (!Number.isFinite(radius) || radius <= 0 || hits[k]! >= 2) return false;
    hits[k]!++;
    outside[k] = Math.max(radius, outside[k]!);
    inside[k] = Math.min(radius, inside[k]!);
  }
  return true;
}

/** A strong, single repeating wave around the outside. Its phase tells how far the section has turned. */
function harmonic(ring: Float64Array) {
  const mean = ring.reduce((sum, r) => sum + r, 0) / RAYS;
  const energy = ring.reduce((sum, r) => sum + (r - mean) ** 2, 0);
  if (!mean || energy < RAYS * (0.005 * mean) ** 2) return;
  for (let n = 3; n <= RAYS / 4; n++) {
    let x = 0, y = 0;
    for (let i = 0; i < RAYS; i++) {
      x += (ring[i]! - mean) * cosine[(i * n) % RAYS]!;
      y += (ring[i]! - mean) * sine[(i * n) % RAYS]!;
    }
    if (2 * (x * x + y * y) >= 0.97 * RAYS * energy) return { n, mean, phase: Math.atan2(y, x), amplitude: 2 * Math.hypot(x, y) / RAYS };
  }
}

interface Section { outside: Float64Array; inside: Float64Array; hits: Uint8Array }

/** Only a single, centred body with a dense enough mesh and a regular profile at each section midpoint. */
function measure({ vertices: v, indices: index, parts }: Mesh) {
  if (parts?.length || index.length < 300 || index.length > MAX_FACES * 3 || v.length % 3 || index.length % 3) return;
  const count = v.length / 3;
  if (count !== index.length / 6 + 2 && count !== index.length / 6) return; // closed body, with at most one through hole
  let x0 = Infinity, y0 = Infinity, z0 = Infinity, x1 = -Infinity, y1 = -Infinity, h = -Infinity;
  for (let i = 0; i < v.length; i += 3) {
    x0 = Math.min(x0, v[i]!); x1 = Math.max(x1, v[i]!);
    y0 = Math.min(y0, v[i + 1]!); y1 = Math.max(y1, v[i + 1]!);
    z0 = Math.min(z0, v[i + 2]!); h = Math.max(h, v[i + 2]!);
  }
  const diameter = Math.max(x1 - x0, y1 - y0);
  if (!Number.isFinite(diameter + h + z0) || h <= 0 || Math.abs(z0) > 0.001 || Math.max(Math.abs(x0 + x1), Math.abs(y0 + y1)) > diameter * 0.005) return;
  const rings = Array.from({ length: PLANES }, () => ({
    outside: new Float64Array(RAYS), inside: new Float64Array(RAYS).fill(Infinity), hits: new Uint8Array(RAYS),
  }));
  const parent = new Int32Array(count).fill(-1);
  function root(i: number) {
    while (parent[i]! >= 0) i = parent[i]!;
    return i;
  }
  function join(a: number, b: number) {
    if (a === b) return;
    if (parent[a]! > parent[b]!) [a, b] = [b, a];
    parent[a]! += parent[b]!;
    parent[b] = a;
  }
  for (let i = 0; i < index.length; i += 3) {
    const ia = index[i]!, ib = index[i + 1]!, ic = index[i + 2]!;
    if (Math.max(ia, ib, ic) >= count || Math.min(ia, ib, ic) < 0 || !Number.isInteger(ia) || !Number.isInteger(ib) || !Number.isInteger(ic)) return;
    join(root(ia), root(ib));
    join(root(ia), root(ic));
    const a = 3 * ia, b = 3 * ib, c = 3 * ic;
    const za = v[a + 2]!, zb = v[b + 2]!, zc = v[c + 2]!;
    const low = Math.min(za, zb, zc), high = Math.max(za, zb, zc);
    if (high - low > h * 0.12) return;
    for (let j = Math.max(0, Math.floor(low * PLANES / h + 0.5)); j < PLANES; j++) {
      const z = h * (j + 0.5) / PLANES;
      if (z > high) break;
      const ok = (za < z) === (zb < z) ? sample(v, c, a, b, z, rings[j]!)
        : (za < z) === (zc < z) ? sample(v, b, a, c, z, rings[j]!) : sample(v, a, b, c, z, rings[j]!);
      if (!ok) return;
    }
  }
  const hits = rings[0]!.hits[0];
  if (parent[root(0)] !== -count || !hits || rings.some((ring) => ring.hits.some((n) => n !== hits))) return;
  const waves = rings.map(({ outside }) => harmonic(outside));
  const first = waves[0];
  if (!first || waves.some((wave) => wave?.n !== first.n)) return;
  const matched = hits === 2 && rings.every(({ inside }, i) => {
    const inner = harmonic(inside), outer = waves[i]!;
    return inner && inner.n === outer.n && Math.min(...inside) > 0.6 * outer.mean
      && Math.cos(inner.phase - outer.phase) > 0.995 && Math.abs(inner.amplitude / outer.amplitude - 1) < 0.1;
  });
  return {
    h, diameter, n: first.n, start: first.phase, phases: waves.map((wave) => wave!.phase - first.phase),
    means: waves.map((wave) => wave!.mean),
    amplitudes: matched ? waves.map((wave) => wave!.amplitude) : null,
    smallest: Math.min(...rings.map(({ inside }) => Math.min(...inside))),
  };
}

function turn(v: number[] | Float32Array, radiansPerMm: number, out: Float32Array) {
  for (let i = 0; i < v.length; i += 3) {
    const x = v[i]!, y = v[i + 1]!, z = v[i + 2]!;
    const c = Math.cos(z * radiansPerMm), s = Math.sin(z * radiansPerMm);
    out[i] = x * c - y * s;
    out[i + 1] = x * s + y * c;
    out[i + 2] = z;
  }
}

type Profile = NonNullable<ReturnType<typeof measure>>;
// One multiplier per vertex for the active display buffer. Changing the source or the control replaces it.
const weights = new WeakMap<Float32Array, { profile: Profile; depth: boolean; rate: number; by: Float32Array }>();

/** At each height, shift the inner and outer walls together. Width preserves the ribs. When the
 * ribs deepen, reduce the mean radius in proportion to the measured profile to keep the widest crests. */
function radialWeights(v: number[], profile: Profile, rate: number, depth: boolean) {
  const amplitudes = profile.amplitudes!;
  const ratio = Math.max(...amplitudes) / Math.max(...profile.means);
  const by = new Float32Array(v.length / 3);
  for (let i = 0; i < v.length; i += 3) {
    const x = v[i]!, y = v[i + 1]!, z = v[i + 2]!;
    const at = z * PLANES / profile.h - 0.5;
    // Continue the end slopes for the half step from the first and last sections to the caps.
    const lo = Math.max(0, Math.min(Math.floor(at), PLANES - 2));
    const mean = profile.means[lo]! + (profile.means[lo + 1]! - profile.means[lo]!) * (at - lo);
    let shift = mean;
    if (depth) {
      const amplitude = amplitudes[lo]! + (amplitudes[lo + 1]! - amplitudes[lo]!) * (at - lo);
      const wave = Math.cos(profile.n * Math.atan2(y, x) - (profile.start + rate * at));
      shift = amplitude * wave - ratio * mean;
    }
    // Interior points of a cap can lie on the axis itself.
    by[i / 3] = shift / Math.max(Math.sqrt(x * x + y * y), mean * 0.6);
  }
  return by;
}

function radial(v: number[], profile: Profile, rate: number, depth: boolean, change: number, out: Float32Array) {
  let basis = weights.get(out);
  if (!basis || basis.profile !== profile || basis.depth !== depth || basis.rate !== rate) {
    basis = { profile, depth, rate, by: radialWeights(v, profile, rate, depth) };
    weights.set(out, basis);
  }
  for (let i = 0; i < v.length; i += 3) {
    const scale = 1 + change * basis.by[i / 3]!;
    out[i] = v[i]! * scale;
    out[i + 1] = v[i + 1]! * scale;
    out[i + 2] = v[i + 2]!;
  }
}

// Retain only the small measurement, including negative results. Never store a deformed mesh.
const measured = new WeakMap<Mesh, ReturnType<typeof measure>>();
const words = (name: string, size: Size) => `${name} / ${size.label}`.replace(/[_-]+/g, " ");

export function axialEstimate(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>): Stand | null {
  return single(drawn, schema, wanted) ?? combined(drawn, schema, wanted);
}

function single(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>, probe?: string): Stand | null {
  const names = Object.keys(schema);
  const twist = names.filter((key) => /\btwist\b/i.test(words(key, schema[key]!)));
  const height = names.find((key) => /\bheight\b/i.test(words(key, schema[key]!)));
  const angle = twist[0];
  if (!height || !angle || twist.length !== 1 || (schema[angle]!.kind ?? "angle") !== "angle" || (schema[height]!.kind ?? "length") !== "length") return null;
  for (const { mesh, sizes, size_mm, percent = 100 } of drawn) {
    const [key, second] = probe ? [probe] : names.filter((k) => sizes[k] !== wanted[k]);
    if (!key || second) continue;
    const spec = schema[key]!;
    const length = (spec.kind ?? "length") === "length";
    const scale = length && /\bbody scale\b/i.test(words(key, spec));
    const depth = length && /\b(rib|flute) depth\b/i.test(words(key, spec));
    if (key !== angle && !scale && !depth) continue;
    if (!(wanted[key]! >= spec.min && wanted[key]! <= spec.max)) continue;
    if (!measured.has(mesh)) measured.set(mesh, measure(mesh));
    const profile = measured.get(mesh);
    if (!profile || !(Math.abs(profile.h - sizes[height]! * percent / 100) <= 0.05)) continue;
    const rate = profile.n * sizes[angle]! * RAD / PLANES;
    if (!(Math.abs(rate) * PLANES >= 2 && Math.abs(rate) < Math.PI * 0.95)) continue;
    if (profile.phases.some((phase, i) => Math.cos(phase - i * rate) < 0.99)) continue;
    if (scale) {
      const by = wanted[key]! / sizes[key]!;
      const width = sizes[key]! * percent / 100;
      const fit = profile.diameter / width;
      if (!(fit > 0.85 && fit < 1.15 && by > 0.65 && by < 1.5)) continue;
      const sides = size_mm.map((side, axis) => axis === 2 ? side : side * by);
      if (profile.amplitudes) {
        // Two opposite crests add one peak-to-valley depth to the diameter.
        const core = width - 2 * Math.max(...profile.amplitudes);
        if (core >= 0.8 * width) {
          const change = (by - 1) * width / core;
          return { mesh, axial: { kind: "scale", move: (out) => radial(mesh.vertices, profile, rate, false, change, out) }, stretch: [1, 1, 1], percent, size_mm: sides };
        }
      }
      return { mesh, axial: { kind: "scale" }, stretch: [by, by, 1], percent, size_mm: sides };
    }
    const sameSize = { mesh, stretch: [1, 1, 1] as const, percent, size_mm: [...size_mm] };
    if (depth) {
      if (!profile.amplitudes) continue;
      const by = wanted[key]! / sizes[key]!;
      const full = 2 * Math.max(...profile.amplitudes);
      const fit = full / (sizes[key]! * percent / 100);
      if (!(fit > 0.85 && fit < 1.15 && by >= 0.35 && by <= 2.5 && full * Math.abs(by - 1) < profile.smallest * 0.2)) continue;
      return { ...sameSize, axial: { kind: "depth", move: (out) => radial(mesh.vertices, profile, rate, true, by - 1, out) } };
    }
    const change = (wanted[key]! - sizes[key]!) * RAD;
    if (Math.abs(change) <= Math.PI / 2) return { ...sameSize, axial: { kind: "twist", move: (out) => turn(mesh.vertices, change / profile.h, out) } };
  }
  return null;
}

// Successive edits can outrun the first final. Compose only the measured,
// independently recognised controls of a fluted profile, from its original
// vertices each time. Never rotate a previous estimate.
const bases = new WeakMap<Mesh, { width: Float32Array; ribs: Float32Array; rate: number }>();

function combined(drawn: readonly Drawn[], schema: Record<string, Size>, wanted: Record<string, number>): Stand | null {
  const names = Object.keys(schema);
  const find = (pattern: RegExp) => names.find((k) => pattern.test(words(k, schema[k]!)));
  const h = find(/\bheight\b/i), w = find(/\bbody scale\b/i);
  const d = find(/\b(rib|flute) depth\b/i), t = find(/\btwist\b/i);
  if (!h || !w || !d || !t || new Set([h, w, d, t]).size !== 4) return null;
  // After Undo a more recent drawing may have different ribs or winding.
  // A matching profile needs just a Z stretch, even when it is older.
  const target = wanted[h]!;
  if (drawn.length > 1 && (schema[h]!.kind ?? "length") === "length" && target >= schema[h]!.min && target <= schema[h]!.max) {
    const nearest = drawn.filter(({ mesh, sizes, size_mm }) =>
      !mesh.parts?.length && sizes[h]! > 0 && Math.abs(size_mm[2]! - sizes[h]!) <= 0.05 &&
      names.every((k) => k === h || sizes[k] === wanted[k]))
      .sort((a, b) => Math.abs(a.sizes[h]! - target) - Math.abs(b.sizes[h]! - target))[0];
    if (nearest) {
      const by = target / nearest.sizes[h]!;
      if (by > 0.5 && by < 2) return { mesh: nearest.mesh, percent: nearest.percent ?? 100, stretch: [1, 1, by],
        size_mm: [nearest.size_mm[0]!, nearest.size_mm[1]!, target] };
    }
  }
  for (const one of drawn) {
    const { sizes, mesh, percent = 100 } = one;
    const changed = names.filter((k) => sizes[k] !== wanted[k]);
    if (changed.length < 2 || changed.some((k) => ![h, w, d, t].includes(k))) continue;
    const by = wanted[h]! / sizes[h]!;
    if (!(wanted[h]! >= schema[h]!.min && wanted[h]! <= schema[h]!.max && by > 0.5 && by < 2)) continue;
    // Validate even controls that are still at their starting value.
    const check = (key: string) => single([one], schema, wanted, key)?.axial;
    if (check(d)?.kind !== "depth" || check(t)?.kind !== "twist") continue;
    const width = check(w);
    if (!width || width.kind !== "scale" || !("move" in width)) continue;
    const profile = measured.get(mesh)!;
    const rate = profile.n * sizes[t]! * RAD / PLANES;
    const core = sizes[w]! - 2 * Math.max(...profile.amplitudes!) * 100 / percent;
    const widen = (wanted[w]! - sizes[w]!) / core;
    const deepen = wanted[d]! / sizes[d]! - 1;
    const twist = (wanted[t]! - sizes[t]!) * RAD / profile.h;
    const move = (out: Float32Array) => {
      const v = mesh.vertices;
      let basis = bases.get(mesh);
      if (!basis || basis.rate !== rate) {
        basis = { width: radialWeights(v, profile, rate, false), ribs: radialWeights(v, profile, rate, true), rate };
        bases.set(mesh, basis);
      }
      for (let i = 0; i < v.length; i += 3) {
        const factor = 1 + widen * basis.width[i / 3]! + deepen * basis.ribs[i / 3]!;
        out[i] = v[i]! * factor;
        out[i + 1] = v[i + 1]! * factor;
        out[i + 2] = v[i + 2]!;
      }
      if (twist) turn(out, twist, out);
    };
    return { mesh, percent, stretch: [1, 1, by], axial: { kind: "twist", move },
      size_mm: one.size_mm.map((side, axis) => axis === 2 ? wanted[h]! : side * wanted[w]! / sizes[w]!) };
  }
  return null;
}
