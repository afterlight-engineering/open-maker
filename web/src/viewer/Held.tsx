import { useLayoutEffect, useRef, type ReactNode } from "react";

/**
 * The picture's own place. While somebody draws a border, the picture is frozen: it keeps its size and only stays in the
 * middle, so that nothing in 3D is drawn anew. Once the border is let go, it takes its new size, one time.
 */
export function Held({ children }: { children: ReactNode }) {
  const around = useRef<HTMLDivElement>(null);
  const held = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const [place, picture] = [around.current, held.current];
    if (!place || !picture) return;
    const fit = () => {
      const { clientWidth: width, clientHeight: height } = place;
      if (document.querySelector('[data-separator="active"]')) {
        picture.style.left = `${Math.round((width - picture.offsetWidth) / 2)}px`;
        return;
      }
      Object.assign(picture.style, { left: "0px", width: `${width}px`, height: `${height}px` });
    };
    fit();
    const sizes = new ResizeObserver(fit);
    sizes.observe(place);
    // The package says on the border itself when it is caught and let go, whether by mouse, by touch or because the window lost it.
    const borders = new MutationObserver(fit);
    borders.observe(document.body, { subtree: true, attributes: true, attributeFilter: ["data-separator"] });
    return () => {
      sizes.disconnect();
      borders.disconnect();
    };
  }, []);
  return (
    <div className="held" ref={around}>
      <div ref={held}>{children}</div>
    </div>
  );
}
