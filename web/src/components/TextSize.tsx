import { useId, useState, type KeyboardEvent } from "react";

interface TextSizeProps {
  label: string;
  value: string;
  /** How many characters it takes. */
  longest: number;
  disabled?: boolean;
  onWrite: (value: string) => void;
}

/** Words that a design takes, like a name on a stand. They are drawn when one presses Enter or leaves the field, not with each letter. */
export function TextSize({ label, value, longest, disabled = false, onWrite }: TextSizeProps) {
  const named = useId();
  const [typed, setTyped] = useState<string | null>(null);
  const take = () => {
    if (typed !== null && typed !== value) onWrite(typed);
    setTyped(null);
  };
  const press = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") take();
    if (event.key === "Escape") setTyped(null);
  };
  return (
    <div className="size-text">
      <label className="name" htmlFor={named}>{label}</label>
      <input id={named} type="text" value={typed ?? value} maxLength={longest} disabled={disabled} spellCheck={false} autoComplete="off" onChange={(event) => setTyped(event.target.value.replace(/[\r\n\t]/g, " "))} onBlur={take} onKeyDown={press} />
    </div>
  );
}
