import { useState, type RefObject } from "react";
import type { AboutAI, Model } from "../api/types";
import { Icon } from "./Icon";
import { Pop } from "./Pop";
import { Thinking, levelOf } from "./Thinking";
import { useHosted } from "../lib/hosted";

const MANY = 8;

/** Its name without the maker, who stands above the group. */
const short = (name: string) => name.slice(name.indexOf("/") + 1);
const makerOf = (name: string) => (name.includes("/") ? name.slice(0, name.indexOf("/")).replace(/ \(.*\)$/, "") : "");

/** The one that answers now: the chosen one, or the one that works when none is chosen. */
export const modelOf = (ai: AboutAI): Model | undefined => ai.models?.find((one) => one.id === (ai.model ?? ""));

/** The usual one, by its name. It stands in the list once, also when somebody chose the very same one. */
const isUsual = (one: Model | undefined, usual: Model | undefined) => !one?.id || (usual?.name !== "" && one.name === usual?.name);

interface PickModelProps {
  ai: AboutAI;
  onModel: (model: string) => void;
  /** Its models are chosen somewhere else. */
  only?: "thinking" | undefined;
  /** Then how hard it thinks stands in the same list, under the models. */
  onThinking?: (level: string) => void;
  /** Ask an OpenAI-compatible API for its models right away, rather than waiting out its ten minutes. */
  onLook?: () => void;
  backTo?: RefObject<HTMLElement | null>;
  opener?: RefObject<HTMLButtonElement | null>;
}

/** Which of its models. The names come from the AI itself, with their version. */
export function PickModel({ ai, onModel, only, onThinking, onLook, backTo, opener }: PickModelProps) {
  const [typed, setTyped] = useState("");
  const [older, setOlder] = useState(false);
  const usual = ai.models?.find((one) => !one.id);
  const models = ai.models?.filter((one) => one.id && !isUsual(one, usual)) ?? [];
  const now = modelOf(ai);
  const hosted = useHosted();
  const why = ai.id === "openai" ? "The first on its list" : hosted ? "Recommended" : `Recommended by ${ai.name}`; // a mere list recommends nothing
  const choice = !only && (!hosted || models.length > 0); // with one model there is nothing to choose but how hard it thinks
  const wanted = typed.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const found = models.filter(({ id, name }) => wanted.every((word) => `${id} ${name}`.toLowerCase().includes(word)));
  const hidden = wanted.length || older ? [] : found.filter((one) => one.older && one.id !== ai.model);
  const shown = found.filter((one) => !hidden.includes(one));
  const pick = (model: string, close: () => void) => {
    close();
    if (model !== (ai.model ?? "")) onModel(model);
  };
  const on = (one: Model) => one.id === (ai.model ?? "") || (!one.id && isUsual(now, usual));
  const row = (one: Model, says: string, close: () => void) => (
    <button key={one.id} type="button" aria-pressed={on(one)} onClick={() => pick(one.id, close)}>
      <span className="two-lines"><b>{short(one.name) || "Default"}</b>{says ? <small>{says}</small> : null}</span>
      {on(one) ? <Icon name="good" size="small" /> : null}
    </button>
  );
  if (!choice && !now?.thinking.length) return null;
  return (
    <Pop
      backTo={backTo}
      opener={opener}
      anchor="picker"
      className="pick"
      listClass="models"
      label={choice ? "The model" : "Thinking"}
      more={choice ? "Some answer faster, some think longer" : "How long it thinks before it draws"}
      onOpen={() => { setTyped(""); setOlder(false); onLook?.(); }}
      button={<><span>{choice ? short(now?.name ?? "") || "Default" : "Thinking"}{ai.thinking ? <em>, {levelOf(ai.thinking).toLowerCase()}</em> : null}</span> <Icon name="down" size="small" /></>}
    >
      {(close) => (
        <>
          {choice && (models.length > MANY || !models.length) ? (
            <input value={typed} placeholder={models.length ? "Search a model" : "Write a model’s name"} aria-label={models.length ? "Search a model" : "A model’s name"} spellCheck={false} autoComplete="off" onChange={(event) => setTyped(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && typed.trim()) { event.preventDefault(); pick(shown[0]?.id ?? typed.trim(), close); } }} />
          ) : null}
          {choice ? <div className="rows-that-scroll">
            {usual && !wanted.length ? row(usual, usual.name ? why : ai.asking ? `Asking ${ai.name} for its models` : "As you set it up there", close) : null}
            {[...new Set(shown.map(({ name }) => makerOf(name)))].map((who) => (
              <div key={who} role="group" aria-label={who || undefined}>
                {who ? <p>{who}</p> : null}
                {shown.filter(({ name }) => makerOf(name) === who).map((one) => row(one, one.about, close))}
              </div>
            ))}
            {hidden.length ? <button type="button" className="soft" onClick={() => setOlder(true)}>{hidden.length === 1 ? "1 older one" : `${hidden.length} older ones`} <Icon name="down" size="small" /></button> : null}
            {wanted.length && !shown.length ? <button type="button" onClick={() => pick(typed.trim(), close)}><b>Use “{typed.trim()}”</b></button> : null}
          </div> : null}
          {onThinking && now?.thinking.length ? <Thinking levels={now.thinking} chosen={ai.thinking ?? ""} onChoose={onThinking} /> : null}
        </>
      )}
    </Pop>
  );
}
