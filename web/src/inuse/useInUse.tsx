import { lazy, Suspense, useState, type ReactNode } from "react";
import type { Version } from "../api/types";
import type { Room } from "../viewer/View";
import type { SceneProps } from "./Scene";
import type { Painted } from "./scenario";

/** Open Maker was updated while this page was open, so what the page wants to load isn't there any more. */
const Older = ({ room }: SceneProps) => (
  <div className="told" role="alert" style={{ left: room.left }}>
    <p className="card news">Open Maker was updated while this page was open. <button type="button" className="link" onClick={() => window.location.reload()}>Load the page again</button></p>
  </div>
);

/** It has a room and effects of its own, so it comes when somebody wants to see it. */
const Scene = lazy(() => import("./Scene").catch(() => ({ default: Older })));

interface Used {
  /** For the bar under the design. */
  button: ReactNode;
  /** Over the 3D view, while it plays. */
  scene: ReactNode;
}

/** "In use": the design moves by itself, in a scene. `ready` saves first what isn't saved yet, as the scene shows a version. */
export function useInUse(title: string, version: Version | null, colour: Painted, room: Room, ready: () => Promise<unknown>, scenes = 0): Used {
  const [on, setOn] = useState<string | null>(null); // the design it was opened for
  const [seen, setSeen] = useState(scenes);
  if (scenes !== seen) { // the AI has made one: there it is
    setSeen(scenes);
    setOn(version?.design ?? null);
  }
  const shows = version !== null && on === version.design;
  const press = async () => {
    if (await ready()) setOn(version?.design ?? null);
  };
  return {
    button: version ? <button type="button" className="text-button" data-more="See it at work: it moves by itself, on a desk, a window sill or the floor" onClick={() => void press()}>In use</button> : null,
    scene: shows ? <Suspense fallback={null}><Scene title={title} version={version} colour={colour} room={room} scenes={scenes} onClose={() => setOn(null)} /></Suspense> : null,
  };
}
