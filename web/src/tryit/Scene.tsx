import { Html } from "@react-three/drei";
import { useFrame, useStore, useThree, type ThreeEvent } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Matrix4, Raycaster, Vector2, Vector3, type Group, type Ray } from "three";
import type { OrbitControls } from "three-stdlib";
import { easeInOut, useReducedMotion } from "../viewer/motion";
import { formOf } from "./forms";
import type { Standing } from "./skin";
import type { Hand, Table } from "./table";
import type { Placed } from "./things";
import type { Body, Flat, Thing } from "./tip";
import { roughly } from "./weight";

/** Where it is once nobody holds it: as it stood, pushed away or turned, or no longer on its foot. */
export type Lies = "home" | "moved" | "fallen";

/** What the rest of the window asks of the picture. */
export interface Does {
  take: (event: ThreeEvent<PointerEvent>) => void;
  standUp: () => void;
}

export interface SceneProps {
  /** The group with which the 3D view sets the design upright. It is moved here. */
  pieceRef: RefObject<Group | null>;
  /** How it is drawn in there, and on which side it stands. */
  drawn: Matrix4;
  pose: Standing;
  body: Body;
  table: Table;
  things: readonly Thing[];
  doesRef: RefObject<Does | null>;
  /** Somebody has pushed: how high, in shares of its height, and which way, as the design stood. */
  onPushed: (share: number, towards: number) => void;
  onLies: (lies: Lies) => void;
}

/** The sums have z up, the picture has y up. */
const UPRIGHT = new Matrix4().makeRotationX(-Math.PI / 2);
const BACK = UPRIGHT.clone().invert();
/** Slower than in life, where a fall takes a third of a second and nobody sees how. */
const PACE = 0.6;
const RISE_SECONDS = 0.7;
const WAYS: Record<string, Flat> = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
/** These keep the arrow keys for themselves. */
const WRITES = "input, textarea, select, [contenteditable], [role=separator], .pop";

/** The hand and the table. It lives inside the 3D view, and draws only while something moves. */
export function Scene({ pieceRef, drawn, pose, body, table, things, doesRef, onPushed, onLies }: SceneProps) {
  const { camera, gl, invalidate } = useThree();
  const store = useStore();
  const still = useReducedMotion();
  const along = useRef<Group>(null);
  const mark = useRef<Group>(null);
  const scale = useRef<HTMLSpanElement>(null);
  const [holding, setHolding] = useState(false);
  const now = useRef({
    hand: null as Hand | null,
    keys: new Set<string>(),
    /** Where the hand took it, and how far it had turned on the spot by then. Null when it lay there. */
    took: null as { at: Flat; turned: number } | null,
    rise: null as { from: ReturnType<Table["here"]>; t: number } | null,
    grams: 0,
    lies: null as Lies | null,
  });
  const reach = useMemo(() => Math.max(...body.corners.map((corner) => Math.hypot(...corner))), [body]);

  const place = () => {
    const moved = UPRIGHT.clone().multiply(table.pose());
    for (const [group, matrix] of [[pieceRef.current, moved.clone().multiply(pose).multiply(drawn.clone().invert())], [along.current, moved]] as const) {
      if (!group) continue;
      group.matrix.copy(matrix);
      group.matrixWorldNeedsUpdate = true;
    }
    const { hand } = now.current;
    if (hand) mark.current?.position.copy(hand.on).applyMatrix4(moved);
  };
  const tell = () => {
    const { leans, turned, way } = table.moved;
    const lies = leans > 0.15 ? "fallen" : Math.hypot(...way) > 1.5 || Math.abs(turned) > 0.05 ? "moved" : "home";
    if (lies !== now.current.lies) onLies((now.current.lies = lies));
  };

  const hold = (on: Vector3) => {
    const spot = on.clone().applyMatrix4(table.pose());
    const { leans, turned } = table.moved;
    Object.assign(now.current, { hand: { on, to: [spot.x, spot.y] }, took: leans < 0.1 ? { at: [spot.x, spot.y], turned } : null, rise: null, grams: 0 });
    setHolding(true);
    invalidate();
    return spot;
  };
  /** The table has an end: whoever pulls further keeps it there. */
  const aim = (x: number, y: number) => {
    const { hand } = now.current;
    if (hand) hand.to = new Vector2(x, y).clampLength(0, 1.6 * reach).toArray();
    invalidate();
  };
  const letGo = () => {
    const { hand, took } = now.current;
    setHolding(false);
    if (!hand) return;
    now.current.hand = null;
    // Which way somebody meant is where the hand went. The pull itself also has in it what the ground holds.
    const [x, y] = took ? [hand.to[0] - took.at[0], hand.to[1] - took.at[1]] : [0, 0];
    if (took && Math.hypot(x, y) > 0.02 * reach) onPushed(hand.on.z / body.top, Math.atan2(y, x) - took.turned);
    if (still) for (let steps = 0; steps < 500 && !table.rests; steps++) table.go(0.02, null);
    place();
    invalidate();
  };
  /** What a hand does that began before something else came to stand on it. */
  const run = useRef<{ letGo: () => void; holdAt: (share: number) => void }>({ letGo, holdAt: () => undefined });

  const take = (event: ThreeEvent<PointerEvent>) => {
    const { pointerId, button } = event.nativeEvent;
    if (button !== 0 || now.current.hand) return;
    event.stopPropagation();
    const orbit = store.getState().controls as unknown as OrbitControls | null;
    if (orbit) orbit.enabled = false;
    const canvas = gl.domElement;
    canvas.setPointerCapture(pointerId);
    const spot = hold(event.point.clone().applyMatrix4(BACK).applyMatrix4(table.pose().invert()));
    const ray = new Raycaster();
    const go = (moved: PointerEvent) => {
      if (moved.pointerId !== pointerId) return;
      const { left, top, width, height } = canvas.getBoundingClientRect();
      ray.setFromCamera(new Vector2(((moved.clientX - left) / width) * 2 - 1, 1 - ((moved.clientY - top) / height) * 2), camera);
      const { x, y } = pointed(ray.ray, spot);
      aim(x, y);
    };
    const end = (ended: PointerEvent) => {
      if (ended.pointerId !== pointerId) return;
      canvas.removeEventListener("pointermove", go);
      canvas.removeEventListener("pointerup", end);
      canvas.removeEventListener("pointercancel", end);
      if (orbit) orbit.enabled = true;
      run.current.letGo();
    };
    canvas.addEventListener("pointermove", go);
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
  };
  const standUp = () => {
    now.current.rise = { from: table.here(), t: 0 };
    invalidate();
  };
  /** For the arrow keys: at the top of it, or low down. */
  const holdAt = (share: number) => hold(new Vector3(body.centre[0], body.centre[1], body.top * share));
  useLayoutEffect(() => {
    run.current = { holdAt, letGo };
    doesRef.current = { take, standUp };
  });

  // An arrow key pushes at the top, or low down with Shift, and harder the longer one holds it.
  useEffect(() => {
    const { keys } = now.current;
    const press = (event: KeyboardEvent) => {
      if (!WAYS[event.key] || event.metaKey || event.ctrlKey || event.altKey || (event.target as Element).closest?.(WRITES) || gl.domElement.closest("[inert]")) return;
      event.preventDefault();
      if (!now.current.hand) run.current.holdAt(event.shiftKey ? 0.15 : 1);
      keys.add(event.key);
    };
    const lift = ({ key }: KeyboardEvent) => void (keys.delete(key) && !keys.size && run.current.letGo());
    const leave = () => {
      if (keys.size) run.current.letGo();
      keys.clear();
    };
    window.addEventListener("keydown", press);
    window.addEventListener("keyup", lift);
    window.addEventListener("blur", leave);
    return () => {
      window.removeEventListener("keydown", press);
      window.removeEventListener("keyup", lift);
      window.removeEventListener("blur", leave);
    };
  }, [gl]);

  // The group belongs to this one as long as it is here. Then the 3D view has it again, as it was.
  useLayoutEffect(() => {
    const group = pieceRef.current;
    if (!group) return;
    group.matrixAutoUpdate = false;
    return () => {
      group.matrixAutoUpdate = true;
      group.updateMatrix();
      group.matrixWorldNeedsUpdate = true;
      invalidate();
    };
  }, [pieceRef, invalidate]);
  useLayoutEffect(() => {
    now.current.rise = null;
    place();
    tell();
    invalidate();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- another table: something else stands on it, as it stood at first. A hand that holds it goes on holding it
  }, [table, pose, drawn]);

  useFrame((_, delta) => {
    const is = now.current;
    const seconds = Math.min(delta, 0.05);
    if (is.rise) {
      is.rise.t = still ? 1 : Math.min(1, is.rise.t + seconds / RISE_SECONDS);
      table.back(easeInOut(is.rise.t), is.rise.from);
      if (is.rise.t === 1) is.rise = null;
    } else if (is.hand || !table.rests) {
      if (is.hand && is.keys.size) {
        const [right, away] = [...is.keys].reduce(([x, y], key) => [x + WAYS[key]![0], y + WAYS[key]![1]], [0, 0]);
        const { x, y } = new Vector3(1, 0, 0).transformDirection(camera.matrixWorld).applyMatrix4(BACK).setZ(0).normalize();
        const far = 0.5 * reach * seconds;
        aim(is.hand.to[0] + (x * right! - y * away!) * far, is.hand.to[1] + (y * right! + x * away!) * far);
      }
      table.go(seconds * PACE, is.hand);
    } else return;
    place();
    if (is.hand) {
      is.grams += (Math.hypot(...table.pull) * body.grams - is.grams) * (1 - Math.exp(-12 * seconds));
      if (scale.current) scale.current.textContent = `${roughly(is.grams)} g`;
    } else tell();
    invalidate();
  });

  return (
    <>
      <group ref={along} matrixAutoUpdate={false} onPointerDown={take}>
        {things.map((one) => ("look" in one ? <Drawn key={one.id} thing={one as Placed} /> : null))}
      </group>
      <group ref={mark}>
        {holding ? <Html center zIndexRange={[3, 0]} className="size-mark push-mark"><span ref={scale} /></Html> : null}
      </group>
    </>
  );
}

/** Where a ray of the picture meets the height at which one took it, for one pushes level. Seen from the side there is no such spot: then it goes along with the pointer. */
function pointed({ origin, direction }: Ray, spot: Vector3): Vector3 {
  const [from, way] = [origin.clone().applyMatrix4(BACK), direction.clone().transformDirection(BACK)];
  const facing = Math.abs(way.z) > 0.2 ? new Vector3(0, 0, 1) : new Vector3(way.x, way.y, 0).normalize();
  return from.addScaledVector(way, spot.clone().sub(from).dot(facing) / way.dot(facing));
}

function Drawn({ thing: { look } }: { thing: Placed }) {
  const form = useMemo(() => formOf(look), [look]);
  useEffect(() => () => form.dispose(), [form]);
  return (
    <mesh geometry={form}>
      <meshStandardMaterial vertexColors roughness={0.75} metalness={0} />
    </mesh>
  );
}
