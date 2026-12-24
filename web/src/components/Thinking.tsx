const WORDS: Record<string, string> = { xhigh: "Very high" };

/** The makers' word for a step, as people write it. */
export const levelOf = (level: string) => WORDS[level] ?? level.charAt(0).toUpperCase() + level.slice(1);

/** How hard the model thinks: the steps that it has itself. One is always chosen, in the middle at first. */
export function Thinking({ levels, chosen, onChoose }: { levels: string[]; chosen: string; onChoose: (level: string) => void }) {
  return (
    <div className="thinking" role="group" aria-label="Thinking">
      <p><b>Thinking</b> <span>{chosen === "medium" ? "right for most designs" : ["low", "minimal", "none"].includes(chosen) ? "quicker, for simple shapes" : "better shapes, slower, uses more"}</span></p>
      <div className="choice">
        {levels.map((level) => <button key={level} type="button" aria-pressed={level === chosen} onClick={() => onChoose(level)}>{levelOf(level)}</button>)}
      </div>
    </div>
  );
}
