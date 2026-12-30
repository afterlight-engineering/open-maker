import type { ReactNode } from "react";
import type { Health } from "../api/types";
import { opensSignIn } from "../lib/signIn";
import { OUR_APP, onWebsite, PRICING } from "../shell/places";
import type { Maker } from "../state";
import { CreditActions } from "./Credits";
import { GettingReady } from "./GettingReady";

interface WhyNotProps {
  health: Health | null;
  does: Maker["ai"];
  onSettings: () => void;
  /** The composer already shows the credit notice above the field. */
  box?: boolean;
  /** What the box says there while there is something left. */
  left?: ReactNode;
  /** And while its AI is well. */
  well?: ReactNode;
}

/** Why nothing comes yet, or nothing can be sent: under the box, and on a phone below the design as well. While all is as usual it says nothing. */
export function WhyNot({ health, does, onSettings, box = false, left = null, well = null }: WhyNotProps) {
  const ai = health?.ais.find((one) => one.chosen) ?? null;
  const stays = box ? " Your text stays here." : "";
  return (
    <>
      {health?.hosted === true ? <GettingReady /> : null}
      {box ? null : <UsedUp health={health} />}
      {health?.left?.full ? <p className="under-box" role="status">{health.left.full}{stays}</p> : health?.left?.share === 0 ? <OtherWays health={health} onSettings={onSettings} /> : left}
      {ai?.state === "failed" ? (
        <p className="under-box red" role="alert">{ai.says} <button type="button" className="link" onClick={() => void does.test(ai.id).catch(() => undefined)}>Try it again</button></p>
      ) : ai?.included && ai.state === "signed_out" ? (
        <p className="under-box" role="status">Open Maker draws for you once you sign in. <button type="button" className="link" onClick={opensSignIn}>Sign in</button> or <button type="button" className="link" onClick={onSettings}>use your own AI</button></p>
      ) : ai?.state === "signed_out" ? (
        <p className="under-box" role="status">{ai.says} <button type="button" className="link" onClick={() => void does.look().catch(() => undefined)}>I did</button></p>
      ) : well}
    </>
  );
}

/** Above the composer, or below the design when chat is closed on a phone. */
export function UsedUp({ health, box = false }: { health: Health | null; box?: boolean }) {
  if (health?.left?.share !== 0 || health.left.full) return null;
  return (
    <div className="under-box used-up" role="status">
      <p>You’ve used all of your credits.{box ? <span> Your text stays here.</span> : null}</p>
      <CreditActions href={onWebsite(health.account, PRICING)} />
    </div>
  );
}

function OtherWays({ health, onSettings }: { health: Health; onSettings: () => void }) {
  return (
    <div className="other-ways">
      {!health.hosted || health.own_key ? <button type="button" className="link" onClick={onSettings}>{health.hosted ? "Use your own API key" : "Use your own AI"}</button> : null}
      {health.hosted ? <a className="link" href={OUR_APP} target="_blank" rel="noopener noreferrer">Get the free app</a> : null}
    </div>
  );
}
