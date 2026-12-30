const WORDS: Record<string, string> = { xhigh: "Very high" };

/** The makers' word for a step, as people write it. */
export const levelOf = (level: string) => WORDS[level] ?? level.charAt(0).toUpperCase() + level.slice(1);

/** How hard the model thinks: the steps that it has itself. One is always chosen, in the middle at first. */
export function Thinking({ levels, chosen, onChoose }: { levels: string[]; chosen: string; onChoose: (level: string) => void }) {
  return (
    <div className="thinking" role="group" aria-label="Thinking">
      <p><b>Thinking</b></p>
      <div className="choice">
        {levels.map((level) => <button key={level} type="button" aria-pressed={level === chosen} onClick={() => onChoose(level)}>{levelOf(level)}</button>)}
      </div>
      <p>{chosen === "medium" ? "Right for most designs" : ["low", "minimal", "none"].includes(chosen) ? "Quicker, for simple shapes" : "Better shapes, but slower, and it uses more"}</p>
    </div>
  );
}
