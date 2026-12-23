import { useState, type RefObject } from "react";
import type { AboutAI } from "../api/types";
import { Soon } from "../shell/signs";
import type { Maker } from "../state";
import { Icon, Sun } from "./Icon";
import { Pop } from "./Pop";

/** A tick when it has drawn something here, a ring when not. */
export const Mark = ({ state }: { state: AboutAI["state"] | null }) => (
  <i className="tick" data-state={state ?? undefined} aria-hidden="true">{state === "ready" ? <Icon name="good" size="small" /> : null}</i>
);

/** Can one write to it? It may still fail, and then it says why. */
export const usable = (ai: AboutAI | null | undefined) => Boolean(ai && ["ready", "untested", "testing", "failed"].includes(ai.state));

export const WORDS: Partial<Record<AboutAI["state"], string>> = { ready: "Ready", testing: "Testing it", untested: "Not tested yet", failed: "Didn’t work", signed_out: "Not signed in" };

interface PickAIProps {
  ais: AboutAI[];
  does: Maker["ai"];
  onSettings: () => void;
  backTo?: RefObject<HTMLElement | null>;
}

/** Whose AI it is. Here stand those that one can use; how to add another one stands in the settings. */
export function PickAI({ ais, does, onSettings, backTo }: PickAIProps) {
  const ai = ais.find((one) => one.chosen) ?? null;
  const [asked, setAsked] = useState("");
  const here = ais.filter((one) => usable(one) || one.state === "signed_out");
  const soon = ais.find((one) => one.state === "soon");
  const choose = async (one: AboutAI, close: () => void) => {
    if (one.state === "signed_out") return setAsked(asked === one.id ? "" : one.id);
    close();
    if (one.chosen && one.state !== "failed") return;
    await does.change({ id: one.id });
    if (one.state === "untested" || one.state === "failed") await does.test(one.id);
  };
  return (
    <Pop backTo={backTo} className="pick" listClass="ais" label="Your AI" title={ai?.says} onOpen={() => { setAsked(""); void does.look().catch(() => undefined); }} button={<><Mark state={ai?.state ?? null} /> <span>{ai?.name ?? "Choose your AI"}</span> <Icon name="down" size="small" /></>}>
      {(close) => (
        <>
          {here.length ? null : <p>There is no AI on this computer yet that Open Maker can use.</p>}
          {here.map((one) => (
            <div key={one.id}>
              <button type="button" aria-pressed={one.chosen} onClick={() => void choose(one, close).catch(() => undefined)}>
                <Mark state={one.state} /> <b>{one.name}</b> <span>{one.state === "ready" ? <span className="unseen">Ready</span> : WORDS[one.state]}</span>
              </button>
              {asked === one.id ? <p>{one.says}</p> : null}
            </div>
          ))}
          <hr />
          <button type="button" onClick={() => { close(); onSettings(); }}><Icon name="plus" /> <b>{here.length ? "Add another AI" : "See which ones it can use"}</b></button>
          {soon ? <div className="ours" title={soon.says}><Sun /> <b>{soon.name}</b> <Soon /></div> : null}
        </>
      )}
    </Pop>
  );
}
