import type { CSSProperties, InputHTMLAttributes } from "react";

interface SliderProps extends InputHTMLAttributes<HTMLInputElement> {
  min: number;
  max: number;
  value: number;
}

/** The browser handles the drag and keys. The track follows its value, even between steps. */
export function Slider({ children, min, max, value, ...input }: SliderProps) {
  const at = (Math.min(max, Math.max(min, value)) - min) / (max - min || 1);
  return (
    <span className="slide" style={{ "--at": at } as CSSProperties}>
      {children}
      <i />
      <input {...input} type="range" min={min} max={max} value={value} disabled={input.disabled || max === min} />
    </span>
  );
}
