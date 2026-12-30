import { useEffect } from "react";
import type { AboutAI, Health } from "../api/types";
import { CreditActions, CreditsLeft } from "../components/Credits";
import { inCredits, isIncluded } from "../components/PickIncluded";
import { askAgain, useMe } from "../lib/me";
import { onWebsite, PRICING } from "./places";

/** What is left, and what a design takes with each model. Which one draws is chosen beside the box. */
export function Usage({ health: { ais, left, account } }: { health: Pick<Health, "ais" | "left" | "account"> }) {
  const me = useMe();
  const ai = ais.find(({ included }) => included) ?? ais[0];
  const away = account?.me ? { target: "_blank", rel: "noopener noreferrer" } : {}; // from the app it's another window
  useEffect(askAgain, [left]);
  return (
    <div className="usage">
      {me?.credits?.length || left?.pots ? <CreditsLeft left={left} large /> : null}
      {me?.sells ? <p className="ways"><CreditActions href={onWebsite(account, PRICING)} />{account ? <a className="link" href={`${account.out}/billing`} {...away}>Billing</a> : null}</p> : null}
      {ai && isIncluded(ai) ? <Takes ai={ai} /> : null}
    </div>
  );
}

/** The question is asked before one chooses a model, so the answer is one short line for each. */
const Takes = ({ ai }: { ai: AboutAI }) => (
  <>
    <h3>What does a design take?</h3>
    <dl className="takes-so-much">{ai.models?.filter((one) => one.maker && one.takes).map((one) => <div key={one.id}><dt>{one.name}</dt><dd>about {inCredits(one.takes!)}</dd></div>)}</dl>
    <p className="hint">It depends on how much there is to work out, and a change takes less. You see the number under each answer.</p>
  </>
);
