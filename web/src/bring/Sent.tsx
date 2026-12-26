import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { IconButton } from "../components/Icon";
import { WholePicture } from "../components/WholePicture";
import { useEscape } from "../lib/keyboard";
import { pictureOf, type Card } from "./api";
import { Along } from "./Cards";

/** Until an older one has come, whose sides nobody has written down. */
const USUAL: [number, number] = [4, 3];

/** Above a message that was sent: a picture as the picture itself, and everything else on its card. */
export function Sent({ files: given, design }: { files: Card[] | undefined; design: string | null }) {
  const [large, setLarge] = useState<number | null>(null);
  const files = Array.isArray(given) ? given : []; // the talk lies in the design's folder, and that may come from somebody else
  const isPicture = ({ kind, picture }: Card) => kind === "picture" && picture;
  const pictures = files.filter(isPicture);
  return (
    <>
      {pictures.length ? (
        <span className="photos" data-many={pictures.length > 1 || undefined}>
          {pictures.map((card, at) => <Photo key={pictureOf(card, design)} card={card} address={pictureOf(card, design)!} onOpen={() => setLarge(at)} />)}
        </span>
      ) : null}
      <Along files={files.filter((card) => !isPicture(card))} design={design} />
      {large !== null && pictures[large] ? createPortal(<Large pictures={pictures.map((card) => ({ name: card.name, address: pictureOf(card, design)! }))} at={large} onAt={setLarge} />, document.body) : null}
    </>
  );
}

/** Its place is kept free before it is there, so that the talk doesn't jump. */
function Photo({ card, address, onOpen }: { card: Card; address: string; onOpen: () => void }) {
  const [gone, setGone] = useState(false);
  if (gone) return <small>The picture {card.name} isn’t there any more.</small>;
  const sides = Array.isArray(card.sides) && card.sides.every((one) => one > 0) && card.sides.length === 2 ? card.sides : null;
  const [wide, high] = sides ?? USUAL;
  return (
    <button type="button" className="photo" data-hint="See it large" style={{ "--ratio": wide / high, ...(sides ? { "--wide": `${wide}px` } : {}) } as CSSProperties} onClick={onOpen}>
      <WholePicture src={address} alt={card.name} onGone={() => setGone(true)} onSides={shape} />
    </button>
  );
}

/** What nobody has written down is known once it is there. At once and not with the next drawing of the page: right after that the talk goes to its end. */
function shape({ naturalWidth, naturalHeight, parentElement }: HTMLImageElement) {
  if (!naturalWidth || !naturalHeight) return;
  parentElement?.style.setProperty("--ratio", String(naturalWidth / naturalHeight));
  parentElement?.style.setProperty("--wide", `${naturalWidth}px`);
}

/** One picture over the whole window, as large as fits and never larger than it is. */
function Large({ pictures, at, onAt }: { pictures: { name: string; address: string }[]; at: number; onAt: (at: number | null) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const close = () => onAt(null);
  useEscape(close);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    box.current?.focus();
    return () => before?.focus?.();
  }, []);
  const { name, address } = pictures[at]!;
  const [gone, setGone] = useState<string | null>(null);
  const several = pictures.length > 1;
  const go = (by: number) => onAt((at + by + pictures.length) % pictures.length);
  const press = (event: KeyboardEvent) => {
    if (event.key === "Tab") { // it stays in here: what lies behind can't be seen
      const all = [...box.current!.querySelectorAll("button")];
      const [first, last] = [all[0]!, all.at(-1)!];
      if (event.shiftKey ? ![first, box.current].includes(document.activeElement as HTMLButtonElement) : document.activeElement !== last) return;
      event.preventDefault();
      return (event.shiftKey ? last : first).focus();
    }
    const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!by) return;
    event.stopPropagation(); // the design behind it has arrow keys, too
    if (several) go(by);
  };
  return (
    <div className="behind large" role="dialog" aria-modal="true" aria-label={name} tabIndex={-1} ref={box} onKeyDown={press} onClick={(event) => { if (event.target === event.currentTarget) close(); }}>
      {gone === address ? <p className="card">The picture {name} isn’t there any more.</p> : <WholePicture src={address} alt={name} onGone={() => setGone(address)} />}
      <div className="card bar">
        {several ? <><IconButton icon="unfold" label="The one before" onClick={() => go(-1)} /><span>{at + 1} of {pictures.length}</span><IconButton icon="fold" label="The next one" onClick={() => go(1)} /></> : null}
        <IconButton icon="close" label="Close" onClick={close} />
      </div>
    </div>
  );
}
