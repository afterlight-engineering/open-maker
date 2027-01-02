import { useState, type RefObject } from "react";
import type { AboutAI } from "../api/types";
import { opensSignIn } from "../lib/signIn";
import { Sign } from "../shell/signs";
import type { Maker } from "../state";
import { Icon, Sun } from "./Icon";
import { Pop } from "./Pop";

/** What kind of AI it is: an agent, a key, a model on this computer. The logo of its makers stands there only when they gave it to us. */
export const Kind = ({ ai }: { ai: AboutAI | null }) => (
  <i className="kind" data-state={ai?.state} aria-hidden="true">
    {ai?.logo ? <img src={ai.logo} alt="" /> : ai?.included ? <Sun /> : ai?.id === "local" ? <Sign name="electronics" /> : <Icon name={ai?.id === "api-key" ? "key" : "prompt"} />}
  </i>
);
/** That it works needs no sign. That it doesn't, does. */
const wrong = (ai: AboutAI | null) => ai?.state === "failed" || (ai?.state === "signed_out" && !ai.included);

/** Can one write to it? It may still fail, and then it says why. */
export const usable = (ai: AboutAI | null | undefined) => Boolean(ai && ["ready", "untested", "testing", "failed"].includes(ai.state));

export const WORDS: Partial<Record<AboutAI["state"], string>> = { ready: "Ready", testing: "Testing it", untested: "Not tested yet", failed: "Didn’t work", signed_out: "Not signed in" };

/** Sign in right from the first row of the provider list. */
const Ours = ({ ai, close }: { ai: AboutAI; close: () => void }) => (
  <button type="button" onClick={() => { close(); opensSignIn(); }}><Kind ai={ai} /> <span className="two-lines"><b>{ai.name}</b><small>{AT_ONCE}</small></span> <span>Sign in</span></button>
);
export const AT_ONCE = "Works at once. Free to start.";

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
  const choose = async (one: AboutAI, close: () => void) => {
    if (one.state === "signed_out") return setAsked(asked === one.id ? "" : one.id);
    close();
    if (one.chosen && one.state !== "failed") return;
    await does.change({ id: one.id });
    if (one.state === "untested" || one.state === "failed") await does.test(one.id);
  };
  const name = ai?.id === "openai" ? <em>OpenAI-compatible</em> : ai?.name; // beside a design that is too long, and an <em> leaves its place there to the model's name
  return (
    <Pop anchor="picker" backTo={backTo} className={`pick${ai?.included && usable(ai) ? " whose" : ""}`} listClass="ais" label="Your AI" more={wrong(ai) ? ai!.says : ai ? "It draws for you. Press to choose another" : "Open Maker draws with an AI of yours"} onOpen={() => { setAsked(""); void does.look().catch(() => undefined); }} button={<><Kind ai={ai} /> <span>{name ?? "Choose your AI"}</span> {wrong(ai) ? <><Icon name="look" size="small" /><span className="unseen">{WORDS[ai!.state]}</span></> : null} <Icon name="down" size="small" /></>}>
      {(close) => (
        <>
          {here.map((one) => one.included && one.state === "signed_out" ? <Ours key={one.id} ai={one} close={close} /> : (
            <div key={one.id}>
              <button type="button" aria-pressed={one.chosen} onClick={() => void choose(one, close).catch(() => undefined)}>
                <Kind ai={one} /> <b>{one.name}</b> <span>{wrong(one) ? <Icon name="look" size="small" /> : null} {one.state === "ready" ? null : WORDS[one.state]}</span>
              </button>
              {asked === one.id ? <p>{one.says}</p> : null}
            </div>
          ))}
          <hr />
          <button type="button" onClick={() => { close(); onSettings(); }}><Icon name="plus" /> <b>{here.some((one) => !one.included || usable(one)) ? "Add another AI" : "Use your own AI"}</b></button>
        </>
      )}
    </Pop>
  );
}
