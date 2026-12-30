import { useEffect, useRef, useState } from "react";
import { AGAIN } from "../lib/again";

/** So far below the window a picture is asked for already. A browser's own `loading="lazy"` asks for four times as many, which was all of them. */
const NEAR = "300px";
/** Those that were seen before. They are there at once when somebody comes back to a page. */
const known = new Set<string>();

interface WholePictureProps {
  src: string;
  alt?: string;
  className?: string;
  /** What it belongs to isn't there yet, so it isn't seen either: a shadow without its design. */
  waits?: boolean;
  /** Its sides are known, a moment before it is seen. */
  onSides?: ((picture: HTMLImageElement) => void) | undefined;
  onWhole?: (() => void) | undefined;
  /** It never came. Something else has to stand in its place. */
  onGone?: (() => void) | undefined;
}

/**
 * A picture that is only seen when all of it is there, and then comes softly. Until then, and when it fails, nothing is drawn: not half a picture,
 * and not the square that a browser draws for one that is missing. One that fails is asked for again by itself, and one far below the window only
 * when it comes near. With another `src` the one before stays until the new one is whole.
 */
export function WholePicture({ src, alt = "", className, waits = false, onSides, onWhole, onGone }: WholePictureProps) {
  const [now, setNow] = useState({ src, time: 0 });
  if (now.src !== src) setNow({ src, time: 0 });
  const key = `${now.time} ${now.src}`;
  const [seen, setSeen] = useState<{ src: string; key: string; how: "yes" | "at-once" } | null>(null);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), [src]);
  const place = useRef<HTMLImageElement>(null);
  const [near, setNear] = useState(() => typeof IntersectionObserver === "undefined" || src.startsWith("data:") || known.has(src));
  useEffect(() => {
    if (near) return;
    const eye = new IntersectionObserver((those) => those.some((one) => one.isIntersecting) && setNear(true), { rootMargin: NEAR, scrollMargin: NEAR });
    eye.observe(place.current!);
    return () => eye.disconnect();
  }, [near, key]);
  const came = async (picture: HTMLImageElement) => {
    onSides?.(picture);
    await picture.decode?.().catch(() => undefined); // so that it is drawn in one go
    if (!picture.isConnected) return; // another one is wanted by now
    setSeen((before) => ({ src, key, how: before || known.has(src) ? "at-once" : "yes" }));
    known.add(src);
    onWhole?.();
  };
  const failed = () => {
    const after = AGAIN[now.time];
    if (after === undefined) return onGone?.();
    timer.current = window.setTimeout(() => setNow({ src, time: now.time + 1 }), after);
  };
  return (
    <>
      {seen && seen.key !== key ? <img key={seen.key} className={className} data-whole={waits ? "no" : seen.how} src={seen.src} alt="" draggable={false} /> : null}
      <img key={key} className={className} ref={place} data-whole={seen?.key === key && !waits ? seen.how : "no"} src={near ? src : undefined} alt={alt} draggable={false} onLoad={(event) => void came(event.currentTarget)} onError={failed} />
    </>
  );
}
