import { useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { Health } from "../api/types";
import { Kind } from "../components/PickAI";
import { OneLine, OnTheWeb } from "../components/YourAI";
import { said, type Maker } from "../state";
import { Sign } from "./signs";
import { Usage } from "./Usage";
import { onTheWeb } from "./words";

/** What the settings say when Open Maker runs on our server and not on the person's own computer (`open_maker/hosted.py`). */

/** "Usage", in the place of "Your AI": the AI is included, so it says what is left, and what each model takes. Where the server allows it, a person may use a key of their own instead. */
export function IncludedAI({ health, does, onChanged }: { health: Health; does: Maker["ai"]; onChanged: () => void }) {
  const { ais, own_key } = health;
  const [wrong, setWrong] = useState("");
  const [adding, setAdding] = useState(false);
  const ai = ais[0];
  const theirs = ai?.can_forget === true;
  /** Another key may use other models, so it is asked for them at once. */
  const use = (api_key: string) => void does.change({ api_key }).then(() => does.look()).then(() => (api_key && ai ? does.test(ai.id) : undefined)).then(() => { setWrong(""); onChanged(); }, (error: unknown) => setWrong(said(error)));
  return (
    <div className="your-ai">
      {theirs ? null : <Usage health={health} />}
      {wrong && !own_key ? <p className="red" role="alert">{wrong}</p> : null}
      <OnTheWeb ais={ais} looksUp={health.looks_up} onLooksUp={(on) => void api.looksUp(on).then(() => { setWrong(""); onChanged(); }, (error: unknown) => setWrong(said(error)))} />
      {own_key && ai ? (
        <>
          <h3>For people who want more</h3>
          {wrong ? <p className="red" role="alert">{wrong}</p> : null}
          <div className="rows">
            <div>
              <Kind ai={ai} />
              <p>
                <b>{theirs ? "Your own Anthropic key" : "Use your own Anthropic key"}</b>
                <small className={theirs && ai.state === "failed" ? "red" : undefined}>{!theirs ? "Then Anthropic bills you, and none of your credits are used." : ai.state === "ready" ? "In use. It works." : ai.says}</small>
              </p>
              {theirs ? <button type="button" className="done" onClick={() => use("")}>Remove</button> : <button type="button" className="link" onClick={() => setAdding(!adding)}>Add a key</button>}
              {adding && !theirs ? <OneLine label="Key from Anthropic" secret value="" placeholder="sk-ant-…" says={<>It is kept in your own space with us until you remove it. <a className="link" href={ai.get ?? "https://platform.claude.com/settings/keys"} target="_blank" rel="noopener noreferrer">Make a key <Sign name="out" size="small" /></a></>} onSave={(key) => { setAdding(false); use(key); }} /> : null}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}

/** In the place of "What leaves this computer". */
export function WhereTheyAre({ account, ais, looks_up }: Pick<Health, "account" | "ais" | "looks_up">) {
  const several = ais[0]?.models?.some((one) => one.maker && one.maker !== "Anthropic");
  const row = (name: string, says: ReactNode) => <p><b>{name}</b><small>{says}</small></p>;
  return (
    <>
      <p className="lead">Your designs lie in your own space with us, at Afterlight Engineering.</p>
      <div className="rows">
        {row(several ? "What goes to the AI" : "What goes to Claude", (several ? "What you say goes to the model that answers. Its name stands beside the box in which you write. It gets" : "What you say goes to Claude, the AI of Anthropic:") + " your words, the files and pictures you add, and the design it works on, with its program, pictures of it, and what was said before.")}
        {looks_up === undefined ? null : row("What goes to the web", looks_up ? onTheWeb(ais) : "Nothing. It’s switched off under Usage.")}
        {row("Take them with you", "“Download” in a design has its files. In My projects you can choose several designs and download them together.")}
        {row("Delete them", <>What you delete lies under Deleted in My projects until you remove it for good.{account ? <> You can delete your whole account under <a href={account.out}>Account</a>.</> : null}</>)}
        {row("What goes to our shop", "“Shop” and “Order a print” open our website. Your design goes there only if you attach its file.")}
      </div>
    </>
  );
}
