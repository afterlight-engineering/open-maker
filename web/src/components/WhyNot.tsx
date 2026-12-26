import type { ReactNode } from "react";
import type { Health } from "../api/types";
import { OUR_APP } from "../shell/places";
import type { Maker } from "../state";
import { GettingReady } from "./GettingReady";

interface WhyNotProps {
  health: Health | null;
  does: Maker["ai"];
  onSettings: () => void;
  /** It stands under the box, and what was written stays in there. */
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
      {health?.left?.full ? <p className="under-box" role="status">{health.left.full}{stays}</p> : health?.left?.share === 0 ? <UsedUp ownKey={health.own_key === true} stays={stays} onSettings={onSettings} /> : left}
      {ai?.state === "failed" ? (
        <p className="under-box red" role="alert">{ai.says} <button type="button" className="link" onClick={() => void does.test(ai.id).catch(() => undefined)}>Try it again</button></p>
      ) : ai?.state === "signed_out" ? (
        <p className="under-box" role="status">{ai.says} <button type="button" className="link" onClick={() => void does.look().catch(() => undefined)}>I did</button></p>
      ) : well}
    </>
  );
}

function UsedUp({ ownKey, stays, onSettings }: { ownKey: boolean; stays: string; onSettings: () => void }) {
  return (
    <div className="under-box used-up" role="status">
      <p>You’ve used all of your credits.{stays} {ownKey ? "Continue here with your own API key, or in the free app with your own AI." : "Continue in the free app with your own AI."}</p>
      {ownKey ? <button type="button" className="done" onClick={onSettings}>Use your own API key</button> : null}
      <a className="done" href={OUR_APP} target="_blank" rel="noopener noreferrer">Get the free app</a>
    </div>
  );
}
