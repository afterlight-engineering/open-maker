import { useId } from "react";

interface ChoicesProps {
  label: string;
  choices: string[];
  /** The number of the one that is chosen. */
  value: number;
  disabled?: boolean;
  onChoose: (value: number) => void;
}

/** A size that is one of a few things, like Small or Medium: a button for each, side by side, and the chosen one stands out. */
export function Choices({ label, choices, value, disabled = false, onChoose }: ChoicesProps) {
  const named = useId();
  return (
    <div className="size-choice">
      <span className="name" id={named}>{label}</span>
      <div className="choice" role="group" aria-labelledby={named}>
        {choices.map((one, at) => (
          <button key={one} type="button" aria-pressed={at === value} disabled={disabled} onClick={() => at !== value && onChoose(at)}>
            {one}
          </button>
        ))}
      </div>
    </div>
  );
}
