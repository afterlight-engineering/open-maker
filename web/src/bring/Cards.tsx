import { useState } from "react";
import { Icon } from "../components/Icon";
import { WholePicture } from "../components/WholePicture";
import { pictureOf, type Card } from "./api";
import { useAround } from "./context";
import { Drawing, OF_KIND } from "./signs";

/** What goes along with the next message, and the folders that are lent. Each with a cross that takes it away. */
export function Cards() {
  const { waiting, lent, note, remove } = useAround().brought;
  if (!waiting.length && !lent.length && !note) return null;
  return (
    <div className="brought" role="group" aria-label="What goes along">
      {lent.map((card) => <One key={card.id} card={card} onRemove={() => remove(card.id)} />)}
      {waiting.map((card) => <One key={card.key} card={card} reading={card.reading ?? false} onRemove={() => remove(card.key)} />)}
      {note ? <p role="alert">{note}</p> : null}
    </div>
  );
}

/** The same for a message that still waits, or that was sent. */
export function Along({ files, design = null }: { files: Card[]; design?: string | null }) {
  return files.length ? <span className="brought">{files.map((card) => <One key={card.id || card.name} card={card} design={design} />)}</span> : null;
}

function One({ card, design = null, reading = false, onRemove }: { card: Card; design?: string | null; reading?: boolean; onRemove?: () => void }) {
  const picture = pictureOf(card, design);
  const [gone, setGone] = useState<string | null>(null);
  return (
    <span className="bring-card" data-kind={card.kind} data-trouble={card.trouble ? "" : undefined} data-hint={card.name}>
      {/* The first of the four sides that a design or a 3D file is pictured from fills the tile. */}
      <i className="tile" data-reading={reading || undefined}>{picture && picture !== gone ? <WholePicture src={picture} onGone={() => setGone(picture)} /> : <Drawing of={OF_KIND[card.kind]} />}</i>
      <span><b>{card.name}</b><small>{card.trouble || card.says}</small></span>
      {onRemove ? <button type="button" aria-label={`Take away ${card.name}`} data-hint="Take it away" onClick={onRemove}><Icon name="close" size="small" /></button> : null}
    </span>
  );
}
