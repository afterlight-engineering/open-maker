/** Once, as soon as the hand lets go, wherever it is by then. The pointer is not captured for that: in Safari a slider would stand still. Gives back what forgets about it. */
export function onRelease(then: () => void): () => void {
  const forget = () => {
    window.removeEventListener("pointerup", done);
    window.removeEventListener("pointercancel", done);
  };
  const done = () => {
    forget();
    then();
  };
  window.addEventListener("pointerup", done);
  window.addEventListener("pointercancel", done);
  return forget;
}
