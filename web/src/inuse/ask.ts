import { useEffect, useState } from "react";
import { Matrix4 } from "three";
import { ask } from "../api/client";
import type { Mesh, Version } from "../api/types";
import { posesOf } from "../parts/pose";
import type { Asked } from "./scenario";
import type { Solid } from "./theatre";
import type { Ways } from "./ways";

/** What the server says about how a design moves. `open_maker/scene/plays.py` is the other side of it. */
export interface Moving {
  /** The sizes that it can be moved by, the likeliest first. */
  by: string[];
  size: string | null;
  done: number;
  of: number;
  over: boolean;
  trouble: string;
  ways: Ways | null;
}

const AGAIN = 600;

/** How the design moves. It is asked again and again while it is being found out: the first ways come after half of the drawings. */
export function useMoving(version: Version, size: string | null, second: string | null, asks: boolean): Moving | null {
  const [said, setSaid] = useState<{ of: string; moving: Moving } | null>(null);
  const { design, number, ours } = version;
  const key = `${design}/${number}/${size ?? ""}/${second ?? ""}`;
  useEffect(() => {
    if (!ours || !asks) return; // a program from elsewhere is not run, so nobody knows how it moves
    const stop = new AbortController();
    let timer = 0;
    const look = async () => {
      if (document.hidden) { // one design at a time is found out, and the one that somebody looks at comes first
        timer = window.setTimeout(() => void look(), AGAIN);
        return;
      }
      try {
        const moving = await ask<Moving>("/api/in-use", { design, number, ...(size ? { size } : {}), ...(second ? { second } : {}) }, stop.signal);
        setSaid((is) => {
          const before = is?.of === key ? is.moving.ways : null;
          const same = before?.steps === moving.ways?.steps && before?.second === moving.ways?.second;
          // it begins to move with the first ways. What comes in while somebody is watching waits until all of it is there
          return { of: key, moving: before && (same || !moving.over) ? { ...moving, ways: before } : moving };
        });
        if (moving.size && !moving.over && !moving.trouble) timer = window.setTimeout(() => void look(), AGAIN);
      } catch (error) {
        if (!stop.signal.aborted) setSaid({ of: key, moving: { by: [], size: null, done: 0, of: 0, over: true, trouble: error instanceof Error ? error.message : "", ways: null } });
      }
    };
    void look();
    return () => {
      stop.abort();
      window.clearTimeout(timer);
    };
  }, [design, number, ours, size, second, asks, key]);
  return said?.of === key ? said.moving : null;
}

/** The scene that somebody asked for in the chat, or none. `scenes` goes up with each new one. */
export function useAsked(design: string, scenes: number): Asked | null | undefined {
  const [said, setSaid] = useState<{ of: string; scene: Asked | null } | null>(null);
  const key = `${design}/${scenes}`;
  useEffect(() => {
    let here = true;
    const got = (scene: Asked | null) => here && setSaid({ of: key, scene });
    void ask<{ scene: Asked | null }>("/api/in-use/scene", { design }).then(({ scene }) => got(scene), () => got(null));
    return () => { here = false; };
  }, [design, key]);
  return said?.of === key ? said.scene : undefined;
}

const NOT_BENT = new Matrix4();

/** Where the joints take each part, by its name: as far as somebody has bent them in the window, or as they stand at first. Only what isn't as it is drawn. */
export function standing({ parts = [] }: Mesh, bent: Record<string, number> = {}): Map<string, Matrix4> {
  if (!parts?.some(({ bends }) => bends)) return new Map();
  const poses = posesOf(parts, undefined, 0, [], parts.map(({ name, bends }) => (bends ? Math.min(bends.to, Math.max(bends.from, bent[name] ?? bends.at)) : 0)));
  return new Map(parts.flatMap(({ name }, at) => (poses[at]!.equals(NOT_BENT) ? [] : [[name, poses[at]!]])));
}

const kept = new WeakMap<Mesh, Map<string, Float32Array>>(); // the same solids again and again, so that nothing is made twice of them

/** The triangles of the version, solid by solid as the server found them, or part by part while nobody knows better. */
export function solidsOf(mesh: Mesh, ways: Ways | null, stands: Map<string, Matrix4> = new Map()): Solid[] {
  const all = mesh.indices.length / 3;
  let at = 0;
  const still = (mesh.parts?.length ? mesh.parts : [{ name: "", triangles: all }]).map(({ name, triangles }) => {
    const first = at;
    at += triangles;
    return { part: name, k: 0, first, triangles, middle: [0, 0, 0], changes: false, way: null };
  });
  return (ways?.solids ?? still).map((one) => {
    const [all, name] = [kept.get(mesh) ?? new Map<string, Float32Array>(), `${one.first}+${one.triangles}`];
    const corners = all.get(name) ?? new Float32Array(one.triangles * 9);
    for (let corner = 0; !all.has(name) && corner < one.triangles * 3; corner += 1) {
      const from = mesh.indices[one.first * 3 + corner]! * 3;
      corners[corner * 3] = mesh.vertices[from]!;
      corners[corner * 3 + 1] = mesh.vertices[from + 1]!;
      corners[corner * 3 + 2] = mesh.vertices[from + 2]!;
    }
    kept.set(mesh, all.set(name, corners));
    const bent = stands.get(one.part);
    const relief = mesh.parts?.find(({ name }) => name === one.part)?.relief;
    return { ...one, corners, ...(bent ? { bent } : {}), ...(relief ? { relief } : {}) };
  });
}
