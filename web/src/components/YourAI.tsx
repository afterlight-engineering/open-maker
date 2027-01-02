import { useState, type ReactNode } from "react";
import type { AboutAI, Health } from "../api/types";
import { api } from "../api/client";
import { before, Install, Trouble } from "../installs/Install";
import { useInstalls } from "../installs/useInstalls";
import { ago } from "../lib/words";
import { opensSignIn } from "../lib/signIn";
import { Sign } from "../shell/signs";
import { Usage } from "../shell/Usage";
import { besideTheSwitch, SWITCH } from "../shell/words";
import { said, type Maker } from "../state";
import { AT_ONCE, Kind, WORDS, usable } from "./PickAI";
import { PickModel, modelOf } from "./PickModel";
import { Thinking } from "./Thinking";

const OWN = ["api-key", "openai", "local", "agent", "open-maker"];

/** Everything about the AIs, in the settings: the one in use, the others that are here, and how to get more. */
export function YourAI({ health, does, onChanged, onLooksUp }: { health: Health; does: Maker["ai"]; onChanged: () => void; onLooksUp: (on: boolean) => Promise<unknown> }) {
  const { ais } = health;
  const [wrong, setWrong] = useState("");
  const [adding, setAdding] = useState<string | null>(null);
  const attempt = (work: Promise<unknown>) => void work.then(() => setWrong(""), (error: unknown) => setWrong(said(error)));
  const use = (ai: AboutAI) => attempt(does.change({ id: ai.id }).then(() => (ai.state === "ready" ? undefined : does.test(ai.id))));
  const look = () => attempt(does.look());
  const installs = useInstalls(look);
  const programOf = (ai: AboutAI) => installs.programs.find((one) => one.id === ai.id);

  const chosen = ais.find((ai) => ai.chosen);
  const ours = ais.find((ai) => ai.included);
  const signedIn = ours !== undefined && ours.state !== "signed_out";
  const known = ais.filter((ai) => !OWN.includes(ai.id));
  const here = known.filter((ai) => ai.state !== "missing" && ai !== chosen);
  const away = known.filter((ai) => ai.state === "missing" && ai !== chosen);
  const [key, openai, agent, local] = ["api-key", "openai", "agent", "local"].map((id) => ais.find((ai) => ai.id === id));
  const own = chosen?.included ? undefined : chosen;
  const signOut = <button type="button" className="link" onClick={() => attempt(api.signOut().then(() => does.look()).then(onChanged))}>Sign out</button>;

  const link = (words: string, press: () => void) => <button type="button" className="link" onClick={press}>{words}</button>;
  const out = (words: string, to: string | undefined) => <a className="link" href={to} target="_blank" rel="noopener noreferrer">{words} <Sign name="out" size="small" /></a>;
  const name = (ai: AboutAI) => (
    <b>{ai.name}{ai.version ? <em> {ai.version}</em> : null}{ai.tried || OWN.includes(ai.id) ? null : <span className="mark" data-hint="None of us has made designs with it yet.">New here</span>}</b>
  );
  const row = (ai: AboutAI, says: ReactNode, action: ReactNode, more: ReactNode = null) => (
    <div key={ai.id}>
      <Kind ai={ai} />
      <p>{name(ai)}{says ? <small>{says}</small> : null}</p>
      {action}
      {more}
    </div>
  );
  const usual = (ai: AboutAI) =>
    ai.state === "signed_out" ? row(ai, ...signingIn(ai)) : row(ai, ai.state === "failed" ? ai.says : ai.state === "ready" ? "" : WORDS[ai.state], <button type="button" className="done" onClick={() => use(ai)}>{ai.state === "failed" ? "Try it again" : "Use"}</button>);
  const signingIn = (ai: AboutAI): [ReactNode, ReactNode] => {
    const its = programOf(ai);
    if (!ai.signs_in) return [ai.says, link("I signed in", look)];
    return [its?.job?.state === "failed" ? <Trouble program={its} /> : "Not signed in. It opens your browser for that.", its?.job ? <Install program={its} does={installs} /> : <button type="button" className="done" onClick={() => installs.signIn(ai.id)}>Sign in</button>];
  };
  const toAdd = (ai: AboutAI) => {
    const its = programOf(ai);
    return its && !its.here ? row(ai, its.job?.state === "failed" ? <Trouble program={its} /> : before(its), <Install program={its} does={installs} />) : row(ai, "", out("Get it", ai.get));
  };
  /** A way that has to be set up first, with one line to fill in. */
  const way = (ai: AboutAI, empty: string, words: string, field: ReactNode) =>
    row(ai, usable(ai) ? "" : empty, <>{usable(ai) && !ai.chosen ? <button type="button" className="done" onClick={() => use(ai)}>Use</button> : null}{link(usable(ai) ? "Change" : words, () => { setWrong(""); setAdding(adding === ai.id ? null : ai.id); })}</>, adding === ai.id ? field : null);

  const oursRow = ours ? row(ours, signedIn ? "The same models and credits as at open-maker.app." : AT_ONCE, signedIn
    ? <>{signOut}{ours.chosen ? null : <button type="button" className="done" onClick={() => use(ours)}>Use</button>}</>
    : <button type="button" className={own ? "done" : "strong"} onClick={opensSignIn}>Sign in</button>) : null;

  return (
    <div className="your-ai">
      <p className="lead">{own ? "Open Maker draws with an AI that you bring. What you say goes from this computer straight to it." : "Use Open Maker or choose your own provider."}</p>
      {(wrong && adding !== "openai") || installs.wrong ? <p className="red" role="alert">{installs.wrong || wrong}</p> : null}
      {ours ? <div className="rows">{oursRow}</div> : null}
      {signedIn && !own ? <Usage health={health} /> : null}
      {own ? <InUse ai={own} name={name(own)} signIn={own.state === "signed_out" && own.signs_in ? signingIn(own) : null} onTest={() => attempt(does.test(own.id))} onChange={(what) => attempt(does.change({ id: own.id, ...what }))} onLook={own.id === "openai" ? () => void does.look("openai").catch(() => undefined) : undefined} /> : null}
      <OnTheWeb ais={ais} looksUp={health.looks_up} onLooksUp={(on) => attempt(onLooksUp(on))} />
      {here.length ? <><h3>{own ? "Also on this computer" : "Your own, on this computer"}</h3><div className="rows">{here.map(usual)}</div></> : null}
      <p>{here.length || own ? null : "There is no AI of yours on this computer yet. "}{link("Look again who is here", look)}</p>
      {away.length ? (
        <details>
          <summary>You can add {away.length} more</summary>
          <div className="rows">{away.map(toAdd)}</div>
        </details>
      ) : null}
      <h3>Other providers</h3>
      <div className="rows">
        {key ? way(key, "Pay Anthropic directly with your own key.", "Add a key", (
          <OneLine label="Key from Anthropic" secret value="" placeholder={key.can_forget ? "One is saved" : "sk-ant-…"} says={<>It is kept in a file on this computer that only you can read. {out("Make a key", key.get)}{key.can_forget ? <> {link("Forget the saved one", () => attempt(does.change({ api_key: "" })))}</> : null}</>} onSave={(api_key) => { setAdding(null); attempt(does.change({ id: key.id, api_key }).then(() => does.test(key.id))); }} />
        )) : null}
        {openai ? way(openai, "For OpenAI, OpenRouter, Ollama, LM Studio and others.", "Set it up", (
          <ItsBaseURL
            ai={openai}
            wrong={wrong}
            how={out("Read how", openai.get)}
            forget={openai.can_forget ? link("Forget the saved one", () => attempt(does.change({ id: openai.id, api_key: "" }))) : null}
            onSave={(where) => attempt(does.change({ id: openai.id, ...where }).then(() => { setAdding(null); return does.look(); }).then(() => (where.api_key ? does.test(openai.id) : onChanged())))}
          />
        )) : null}
        {agent ? way(agent, "Any that speaks the Agent Client Protocol.", "Set it up", (
          <OneLine label="The command that starts it" value={agent.command ?? ""} placeholder="my-agent --acp" says={<>What you type in the Terminal to start it. {out("What it has to speak", agent.get)}</>} onSave={(command) => { setAdding(null); attempt(does.change({ id: agent.id, command }).then(() => (command ? does.test(agent.id) : undefined))); }} />
        )) : null}
        {local ? row(local, local.says, out("Read how", local.get)) : null}
      </div>
      <p className="hint">Open Maker isn’t made or endorsed by the companies behind these agents. Their names belong to them.</p>
    </div>
  );
}

/** Whether the AI may look things up on the web. It stands on until somebody switches it off. */
export function OnTheWeb({ ais, looksUp, onLooksUp }: { ais: AboutAI[]; looksUp: boolean | undefined; onLooksUp: (on: boolean) => void }) {
  if (looksUp === undefined) return null;
  return (
    <label className="switch">
      <input type="checkbox" checked={looksUp} onChange={(event) => onLooksUp(event.target.checked)} />
      <span>
        {SWITCH}
        <span className="hint">{besideTheSwitch(ais)}</span>
      </span>
    </label>
  );
}

/** The one that answers, with the two things one can choose about it. */
function InUse({ ai, name, signIn, onTest, onChange, onLook }: { ai: AboutAI; name: ReactNode; signIn: [ReactNode, ReactNode] | null; onTest: () => void; onChange: (what: { model?: string; thinking?: string }) => void; onLook?: () => void }) {
  const levels = modelOf(ai)?.thinking ?? [];
  const says = ai.state === "ready" ? `It works. It last drew here ${ai.worked_at ? ago(ai.worked_at) : "a while ago"}.` : ai.state === "untested" ? "Not tested here yet." : ai.state === "testing" ? "Testing it: it draws a small cube." : ai.says;
  return (
    <section className="in-use" aria-label="In use">
      <Kind ai={ai} />
      <p>{name}<small className={ai.state === "failed" ? "red" : undefined}>{signIn ? signIn[0] : says}</small></p>
      {signIn ? signIn[1] : ai.state === "testing" ? null : <button type="button" className="link" onClick={onTest}>Test it</button>}
      {usable(ai) ? (
        <div className="choices">
          <span>Model</span>
          <div className="its-model"><PickModel ai={{ ...ai, thinking: "" }} onModel={(model) => onChange({ model })} onLook={onLook} /></div>
          {levels.length ? (
            <>
              <Thinking levels={levels} chosen={ai.thinking ?? ""} onChoose={(thinking) => onChange({ thinking })} />
              <small>More thinking often makes better shapes. It takes longer and uses more of your plan.</small>
            </>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

/** The base URL of an API, and the key for it. They are saved together: a key that went alone would go to the URL from before. */
function ItsBaseURL({ ai, wrong, how, forget, onSave }: { ai: AboutAI; wrong: string; how: ReactNode; forget: ReactNode; onSave: (where: { base: string; api_key?: string }) => void }) {
  const [base, setBase] = useState(ai.base ?? "");
  const [key, setKey] = useState("");
  const same = usable(ai) && base.trim() === ai.base && !key.trim();
  return (
    <form className="fill-in" onSubmit={(event) => { event.preventDefault(); if (!same) onSave({ base: base.trim(), ...(key.trim() ? { api_key: key.trim() } : {}) }); }}>
      <div className="one-line"><label>Base URL<input autoComplete="off" spellCheck={false} autoFocus value={base} placeholder="https://api.openai.com/v1" onChange={(event) => setBase(event.target.value)} /></label></div>
      {wrong ? <small><span className="red" role="alert">{wrong}</span></small> : <small>For Ollama on this computer it’s http://127.0.0.1:11434/v1. {how}</small>}
      <div className="one-line"><label>API key<input type="password" autoComplete="off" spellCheck={false} value={key} placeholder={ai.can_forget ? "One is saved" : "sk-…"} onChange={(event) => setKey(event.target.value)} /></label></div>
      <small>Ollama and LM Studio don’t need one. It’s kept for this URL only, in a file on this computer that only you can read. {forget}</small>
      <div className="one-line"><button type="submit" className="done" disabled={same}>Save</button></div>
    </form>
  );
}

export function OneLine({ label, value, placeholder, says, secret = false, onSave }: { label: string; value: string; placeholder: string; says: ReactNode; secret?: boolean; onSave: (value: string) => void }) {
  const [typed, setTyped] = useState(value);
  const same = secret ? !typed.trim() : typed.trim() === value;
  return (
    <form className="fill-in" onSubmit={(event) => { event.preventDefault(); if (!same) onSave(typed.trim()); }}>
      <div className="one-line">
        <input type={secret ? "password" : "text"} aria-label={label} autoComplete="off" spellCheck={false} autoFocus value={typed} placeholder={placeholder} onChange={(event) => setTyped(event.target.value)} />
        <button type="submit" className="done" disabled={same}>Save</button>
      </div>
      <small>{says}</small>
    </form>
  );
}
