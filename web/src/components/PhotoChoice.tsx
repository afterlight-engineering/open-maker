import { useEffect, useId, useRef, useState, type DragEvent } from "react";
import { bring, type Takes } from "../bring/api";
import { kindOf, megabytes } from "../bring/useBrought";
import { litPicture, lithophanes, type Lithophane, type Whose } from "../lithophanes/api";
import { said } from "../state";
import { LithophaneEditor } from "./LithophaneEditor";

interface PhotoChoiceProps {
  label: string;
  /** The number of the one chosen, or "" for none. */
  value: string;
  whose: Whose;
  /** What the server takes. A photo is brought the way any picture is, with the same limits. */
  takes: Takes | undefined;
  disabled?: boolean;
  onChoose: (id: string) => void;
}

/** A photo for a lithophane: one of My lithophanes, each as it looks lit, or a new one, which is framed first. What is chosen
 * is drawn at once. */
export function PhotoChoice({ label, value, whose, takes, disabled = false, onChoose }: PhotoChoiceProps) {
  const named = useId();
  const input = useRef<HTMLInputElement>(null);
  const [all, setAll] = useState<Lithophane[] | null>(null);
  const [note, setNote] = useState("");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<{ one: Lithophane; fresh: boolean } | null>(null);
  const { design, number, photo } = whose;
  useEffect(() => {
    let here = true;
    lithophanes.of({ design, number, photo }).then(
      (found) => here && setAll(found.lithophanes),
      (error: unknown) => here && setNote(said(error)),
    );
    return () => void (here = false);
  }, [design, number, photo]);

  const add = async (file: File | undefined) => {
    if (!file || !takes) return;
    const most = takes.bytes.picture ?? 0;
    if (kindOf(file, takes) !== "picture") return setNote("Add a photo: a JPEG, PNG, HEIC or WebP picture.");
    if (file.size > most) return setNote(`It is larger than ${megabytes(most)}, so it isn’t added.`);
    setAdding(true);
    setNote("");
    try {
      const { file: card } = await bring.file(file);
      if (card.trouble) return setNote(card.trouble);
      const added = await lithophanes.add({ design, number, photo }, card.id);
      setAll(added.lithophanes);
      setEditing({ one: added.lithophane, fresh: true });
    } catch (error) {
      setNote(said(error));
    } finally {
      setAdding(false);
    }
  };
  const drop = (event: DragEvent) => {
    event.preventDefault();
    event.stopPropagation(); // it goes here, not to the message
    if (!disabled) void add(event.dataTransfer.files[0]);
  };
  const chosen = all?.find((one) => one.id === value && one.fits);
  const kept = (one: Lithophane, now: Lithophane[]) => {
    setAll(now);
    setEditing(null);
    onChoose(one.id);
  };
  const shown = [...(all ?? [])].sort((one, other) => Number(other.fits) - Number(one.fits)); // those for another lamp after the others
  return (
    <div className="size-photo" onDragOver={(event) => { event.preventDefault(); event.stopPropagation(); }} onDrop={drop}>
      <span className="name" id={named}>{label}</span>
      <div className="photos" role="radiogroup" aria-labelledby={named}>
        <button type="button" role="radio" className="photo none" aria-checked={value === ""} disabled={disabled} onClick={() => value && onChoose("")}>
          <span>No photo</span>
        </button>
        {shown.map((one) => (
          <button key={one.id} type="button" role="radio" className="photo" aria-checked={value === one.id} aria-label={one.says ? `${one.name}, ${one.says.toLowerCase()}` : one.name} disabled={disabled || !one.fits} data-hint={one.says || one.name} onClick={() => value !== one.id && onChoose(one.id)}>
            <img src={litPicture(one)} alt="" draggable={false} />
            {one.says ? <em>{one.says}</em> : null}
          </button>
        ))}
        <button type="button" className="photo add" disabled={disabled || adding || !takes} onClick={() => input.current?.click()}>
          <span>{adding ? "Adding…" : "Add a photo"}</span>
        </button>
      </div>
      {chosen && !editing ? (
        <button type="button" className="quiet-press" disabled={disabled} onClick={() => setEditing({ one: chosen, fresh: false })}>Make a lithophane</button>
      ) : null}
      {editing ? <LithophaneEditor key={editing.one.id} one={editing.one} whose={{ design, number, photo }} fresh={editing.fresh} onKept={kept} onClose={() => setEditing(null)} /> : null}
      <input ref={input} type="file" accept="image/*,.heic,.heif" hidden onChange={(event) => { void add(event.target.files?.[0]); event.target.value = ""; }} />
      {note ? <p className="hint" role="status">{note}</p> : null}
    </div>
  );
}
