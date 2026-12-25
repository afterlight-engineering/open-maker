import { useEffect, useId, useRef, useState, type DragEvent, type ReactNode } from "react";
import { bring, type Takes } from "../bring/api";
import { kindOf, megabytes } from "../bring/useBrought";
import { litPicture, lithophanes, type Lithophane, type Whose } from "../lithophanes/api";
import { said } from "../state";
import { lightIt, useLightIt } from "../viewer/lightIt";
import { Icon, IconButton } from "./Icon";
import { LithophaneEditor } from "./LithophaneEditor";
import { Panel } from "./Panel";

interface PhotoChoiceProps {
  label: string;
  /** The number of the one chosen, or "" for none. */
  value: string;
  whose: Whose;
  /** What the server takes. A photo is brought the way any picture is, with the same limits. */
  takes: Takes | undefined;
  disabled?: boolean;
  /** The size a lithophane is made at now: where the choice that sets its panel stands (`sized_by`). */
  size?: number | undefined;
  /** That choice itself, which stands with the lithophanes: the lamp is made around the lithophane. */
  sizing?: ReactNode;
  /** One was chosen, and the size it was made at, if it says one. */
  onChoose: (id: string, size?: number) => void;
}

/** In two rows of the panel, with "Plain" first. More are in the whole library. */
export const IN_VIEW = 8;

type Editing = { one: Lithophane; fresh: boolean };

/**
 * The lithophane first, and the lamp around it. **Make a lithophane** asks for a photo, frames it, and Generate makes it. Under it,
 * **Choose lithophane**: two rows of My lithophanes as they look lit, and the whole library behind a button. Then its size.
 */
export function PhotoChoice({ label, value, whose, takes, disabled = false, size, sizing, onChoose }: PhotoChoiceProps) {
  const named = useId();
  const input = useRef<HTMLInputElement>(null);
  const [all, setAll] = useState<Lithophane[] | null>(null);
  const [note, setNote] = useState("");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Editing | null>(null);
  const [library, setLibrary] = useState(false);
  const { design, number, photo } = whose;
  const lit = useLightIt(design, value !== "");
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
      const added = await lithophanes.add(whose, card.id, size);
      setAll(added.lithophanes);
      setEditing({ one: added.lithophane, fresh: true });
    } catch (error) {
      setNote(said(error));
    } finally {
      setAdding(false);
    }
  };
  const ask = () => input.current?.click();
  const drop = (event: DragEvent) => {
    event.preventDefault();
    event.stopPropagation(); // it goes here, not to the message
    if (!disabled) void add(event.dataTransfer.files[0]);
  };
  /** A photo that was just added and isn't wanted after all goes again, so that the library keeps only what was generated. */
  const forget = async (one: Lithophane) => {
    try {
      setAll((await lithophanes.remove(whose, one.id)).lithophanes);
    } catch (error) {
      setNote(said(error));
    }
  };
  const close = () => {
    if (editing?.fresh) void forget(editing.one);
    setEditing(null);
  };
  const another = () => {
    close();
    ask();
  };
  const kept = (one: Lithophane, now: Lithophane[]) => {
    setAll(now);
    setEditing(null);
    setLibrary(false);
    onChoose(one.id, one.size);
    lightIt(design, true); // what was just made is seen as it will look: lit
  };
  const remove = async (one: Lithophane) => {
    await forget(one);
    if (one.id === value) onChoose("");
  };
  const usable = (all ?? []).filter((one) => one.fits && !(editing?.fresh && one.id === editing.one.id)); // one being made is there once it is generated
  const chosen = usable.find((one) => one.id === value);
  // The chosen one is always in view, even when it is not among the newest
  const shown = chosen && !usable.slice(0, IN_VIEW - 1).includes(chosen) ? [chosen, ...usable.filter((one) => one !== chosen)].slice(0, IN_VIEW - 1) : usable.slice(0, IN_VIEW - 1);
  const choose = (one: Lithophane) => {
    if (one.id === value) return;
    onChoose(one.id, one.size);
    lightIt(design, true);
  };
  return (
    <div className="size-photo" role="group" aria-labelledby={named} onDragOver={(event) => { event.preventDefault(); event.stopPropagation(); }} onDrop={drop}>
      <span className="name" id={named}>{label}</span>
      <div className="make-row">
        <button type="button" className="quiet-press strong make" disabled={disabled || adding || !takes} onClick={ask}>
          {adding ? "Adding the photo…" : "Make a lithophane"}
        </button>
        <button type="button" className="quiet-press light-it" aria-pressed={lit} data-hint={lit ? "The light off again, to see the plastic" : "See it lit from behind, in a dark room, as the lamp will be"} onClick={() => lightIt(design, !lit)}>
          <Icon name="bulb" /> {lit ? "Lit" : "Light it"}
        </button>
      </div>
      <span className="name small" id={`${named}-choose`}>Choose lithophane</span>
      <div className="photos" role="radiogroup" aria-labelledby={`${named}-choose`}>
        <button type="button" role="radio" className="photo none" aria-checked={value === ""} disabled={disabled} onClick={() => value && onChoose("")}>
          <span>Plain</span>
        </button>
        {shown.map((one) => (
          <button key={one.id} type="button" role="radio" className="photo" aria-checked={value === one.id} aria-label={one.name} disabled={disabled} data-hint={one.name} onClick={() => choose(one)}>
            <img src={litPicture(one)} alt="" draggable={false} />
            {one.sample ? <span className="photo-tag">Sample</span> : null}
          </button>
        ))}
      </div>
      {all?.length ? (
        <button type="button" className="text-button library-button" onClick={() => setLibrary(true)}>
          Open full library{all.length > shown.length ? ` (${all.length})` : ""}
        </button>
      ) : null}
      {sizing}
      {library ? (
        <Library all={all ?? []} value={value} disabled={disabled} onChoose={(one) => { choose(one); setLibrary(false); }} onEdit={(one) => setEditing({ one, fresh: false })} onRemove={(one) => void remove(one)} onClose={() => setLibrary(false)} />
      ) : null}
      {editing ? <LithophaneEditor key={editing.one.id} one={editing.one} whose={whose} fresh={editing.fresh} size={size} onKept={kept} onAnother={editing.fresh ? another : undefined} onClose={close} /> : null}
      <input ref={input} type="file" accept="image/*,.heic,.heif" hidden onChange={(event) => { void add(event.target.files?.[0]); event.target.value = ""; }} />
      {note ? <p className="hint" role="status">{note}</p> : null}
    </div>
  );
}

interface LibraryProps {
  all: Lithophane[];
  value: string;
  disabled: boolean;
  onChoose: (one: Lithophane) => void;
  onEdit: (one: Lithophane) => void;
  onRemove: (one: Lithophane) => void;
  onClose: () => void;
}

/** All of My lithophanes, each as it looks lit: choose one, frame it again, or take it away. Those for another kind of lamp are there too. */
function Library({ all, value, disabled, onChoose, onEdit, onRemove, onClose }: LibraryProps) {
  const ordered = [...all].sort((one, other) => Number(other.fits) - Number(one.fits));
  return (
    <Panel title="My lithophanes" wide onClose={onClose}>
      <ul className="litho-library">
        {ordered.map((one) => (
          <li key={one.id} data-chosen={one.id === value || undefined}>
            <button type="button" className="photo" aria-label={one.says ? `${one.name}, ${one.says.toLowerCase()}` : `Choose ${one.name}`} aria-pressed={one.id === value} disabled={disabled || !one.fits} onClick={() => onChoose(one)}>
              <img src={litPicture(one)} alt="" draggable={false} />
              {one.says ? <em>{one.says}</em> : null}
            </button>
            <span className="its-name" data-hint={one.name}>{one.name}</span>
            <span className="acts">
              <IconButton icon="pen" label={`Frame ${one.name} again`} disabled={disabled || !one.fits} onClick={() => onEdit(one)} />
              <IconButton icon="trash" label={`Take ${one.name} away`} disabled={disabled} onClick={() => onRemove(one)} />
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
