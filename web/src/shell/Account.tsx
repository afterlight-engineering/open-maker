import { useState, type ReactNode } from "react";
import type { Health } from "../api/types";
import { Icon } from "../components/Icon";
import { inCredits } from "../components/PickIncluded";
import { Pop } from "../components/Pop";
import { allLeft, creditsOf, percent } from "../lib/credits";
import { askAgain, canUpgrade, logsOut, useMe, useWaitsForMe, type Me } from "../lib/me";
import { CODE, CONTACT, onWebsite, OUR_APP, PRICING, type Section } from "./places";
import { api } from "../api/client";
import { Sign, type SignName } from "./signs";

const WRONG = "Something went wrong. Please try again.";

/** The first letter of the name, or of the address. */
const letter = ({ name, address }: Me) => (name || address || "").trim().charAt(0).toUpperCase();

interface AccountRowProps {
  health: Health | null;
  onSettings: (section?: Section) => void;
  /** Something was chosen that leads elsewhere, so a list that lies on top goes. */
  onGone: () => void;
  /** In the app, where the window stays. */
  onSignedOut?: (() => void) | undefined;
}

/** At the end of the list, where there is an account: who is signed in, and upwards from there all that one does with it. */
export function AccountRow({ health, onSettings, onGone, onSignedOut = () => undefined }: AccountRowProps) {
  const me = useMe();
  const [wrong, setWrong] = useState("");
  const [helps, setHelps] = useState(false);
  const waits = useWaitsForMe();
  if (!health?.account) return null;
  if (!me) return waits ? <div className="group me"><button type="button" className="me-row" aria-label="Your account" aria-busy="true" disabled><i className="face" /> <span className="me-name"><i className="me-quiet" /></span></button></div> : null;
  const { out, me: inApp } = health.account;
  const upgrade = canUpgrade(me);
  const manage = me.sells && !upgrade;
  const [left, plan] = [allLeft(health.left, me), me.plan || "Free"];
  const called = me.called || me.name || me.address?.split("@")[0] || "Account";
  const first = creditsOf(me, health.left)[0]; // their own, or the free ones while they have no other
  const link = (sign: SignName, says: string, href: string, more?: ReactNode, away = inApp !== undefined) => (
    <a className="row" href={href} {...(away ? { target: "_blank", rel: "noopener noreferrer" } : {})}>
      <Sign name={sign} /> <span className="two-lines"><b>{says}</b>{more}</span>
    </a>
  );
  return (
    <div className="group me">
      <Pop className="me-row" listClass="me-menu" label="Your account" hint={me.address ?? "Your account"} onOpen={() => { setWrong(""); setHelps(false); askAgain(); }}
        button={<>
          <Face me={me} /> <span className="me-name"><b>{called}</b><i> · {plan}</i></span>
          <i className="me-end"><Icon name="up" size="small" />{left === undefined || !first || first.free ? null : <Ring share={first.left / Math.max(1, first.of)} says={`${inCredits(left)} left`} />}</i>
        </>}>
        {(close) => {
          const goes = (section?: Section) => () => { close(); onGone(); onSettings(section); };
          return (
            <>
              {me.address ? <p className="me-is">{me.address}</p> : null}
              <button type="button" onClick={goes()}><Sign name="settings" /> <b>Settings</b></button>
              {link("account", "Account", out)}
              <button type="button" onClick={goes("ai")}><Sign name="usage" /> <b>Usage</b>{first ? <small>{first.free ? `${inCredits(first.left)} left` : first.left > 0 ? `${percent(first)}% used` : "Used up"}</small> : null}</button>
              <button type="button" aria-expanded={helps} onClick={() => setHelps(!helps)}><Sign name="help" /> <b>Help</b><Icon name={helps ? "down" : "fold"} size="small" /></button>
              {helps ? <div className="me-help">{link("designs", "Guide", `${CODE}#readme`, undefined, true)}{link("community", "Questions", `${CODE}/issues`, undefined, true)}{link("say", "Contact us", CONTACT)}</div> : null}
              {link("say", "Send feedback", `${CONTACT}?subject=Feedback%20about%20Open%20Maker`)}
              {!inApp || manage ? <hr /> : null}
              {manage ? link("plan", "Manage plan", `${out}/billing`) : null}
              {inApp ? null : link("app", "Get the app", OUR_APP, <small>Mac, Windows and Linux</small>)}
              <hr />
              <button type="button" onClick={() => void (inApp ? api.signOut().then(() => { close(); onSignedOut(); return true; }, () => false) : logsOut(out)).then((good) => setWrong(good ? "" : WRONG))}><Sign name="leave" /> <b>{inApp ? "Sign out" : "Log out"}</b></button>
              {wrong ? <p className="red" role="alert">{wrong}</p> : null}
            </>
          );
        }}
      </Pop>
      {upgrade ? <a className="me-up" href={onWebsite(health.account, PRICING)} target="_blank" rel="noopener noreferrer">Upgrade</a> : null}
    </div>
  );
}

function Face({ me }: { me: Me }) {
  const [broken, setBroken] = useState(false);
  return <i className="face" aria-hidden="true">{me.picture && !broken ? <img src={me.picture} alt="" onError={() => setBroken(true)} /> : letter(me) || <Sign name="account" size="small" />}</i>;
}

/** How much is left of all that somebody has. */
function Ring({ share, says }: { share: number; says: string }) {
  const round = 2 * Math.PI * 7;
  return (
    <svg className="me-ring" viewBox="0 0 18 18" role="img" aria-label={says}>
      <circle cx="9" cy="9" r="7" />
      <circle cx="9" cy="9" r="7" strokeDasharray={`${Math.min(1, Math.max(0, share)) * round} ${round}`} transform="rotate(-90 9 9)" />
    </svg>
  );
}
