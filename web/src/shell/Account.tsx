import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import type { Health } from "../api/types";
import { Icon } from "../components/Icon";
import { inCredits } from "../components/PickIncluded";
import { Pop } from "../components/Pop";
import { creditsOf, percent } from "../lib/credits";
import { askAgain, canUpgrade, logsOut, useMe, useWaitsForMe, type Me } from "../lib/me";
import { CODE, CONTACT, OUR_APP, PRICING, type Section } from "./places";
import { Sign, type SignName } from "./signs";

const WRONG = "Something went wrong. Please try again.";

/** The first letter of the name, or of the address. */
const letter = ({ name, address }: Me) => (name || address || "").trim().charAt(0).toUpperCase();

/** How many are left in all. The number of the last answer counts, because it is the newest. */
export const allLeft = (left: Health["left"], me: Me | null) => (left?.pots ?? me?.credits)?.reduce((sum, one) => sum + one.left, 0);

interface AccountRowProps {
  health: Health | null;
  onSettings: (section?: Section) => void;
  /** Something was chosen that leads elsewhere, so a list that lies on top goes. */
  onGone: () => void;
}

/** At the end of the list, where there is an account: who is signed in, and upwards from there all that one does with it. */
export function AccountRow({ health, onSettings, onGone }: AccountRowProps) {
  const me = useMe();
  const [wrong, setWrong] = useState("");
  const [helps, setHelps] = useState(false);
  const waits = useWaitsForMe();
  if (!health?.account) return null;
  if (!me) return waits ? <div className="group me"><button type="button" className="me-row" aria-label="Your account" aria-busy="true" disabled><i className="face" /> <span className="me-name"><i className="me-quiet" /></span></button></div> : null;
  const { out } = health.account;
  const [left, plan] = [allLeft(health.left, me), me.plan || "Free"];
  const called = me.called || me.name || me.address?.split("@")[0];
  const first = creditsOf(me, health.left)[0]; // their own, or the free ones while they have no other
  const link = (sign: SignName, says: string, href: string, more?: ReactNode, away = false) => (
    <a className="row" href={href} {...(away ? { target: "_blank", rel: "noopener noreferrer" } : {})}><Sign name={sign} /> <b>{says}</b>{more}</a>
  );
  return (
    <div className="group me">
      <Pop className="me-row" listClass="me-menu" label="Your account" hint={me.address ?? "Your account"} onOpen={() => { setWrong(""); setHelps(false); askAgain(); }}
        button={<><Face me={me} /> <span className="me-name"><b>{called}</b><i> · {plan}</i></span></>}>
        {(close) => {
          const goes = (section?: Section) => () => { close(); onGone(); onSettings(section); };
          return (
            <>
              {me.address ? <p className="me-is">{me.address}</p> : null}
              <button type="button" onClick={goes()}><Sign name="settings" /> <b>Settings</b></button>
              {link("account", "Account", out)}
              <button type="button" onClick={goes("ai")}><Sign name="usage" /> <b>Usage</b>{first ? <small>{first.left > 0 ? `${percent(first)}% used` : "Used up"}</small> : null}</button>
              <button type="button" aria-expanded={helps} onClick={() => setHelps(!helps)}><Sign name="help" /> <b>Help</b><Icon name={helps ? "down" : "fold"} size="small" /></button>
              {helps ? <div className="me-help">{link("designs", "Guide", `${CODE}#readme`, undefined, true)}{link("community", "Questions", `${CODE}/issues`, undefined, true)}{link("say", "Contact us", CONTACT)}</div> : null}
              {link("say", "Send feedback", `${CONTACT}?subject=Feedback%20about%20Open%20Maker`)}
              <hr />
              {me.sells ? canUpgrade(me) ? <span className="me-up">{link("plan", "Upgrade plan", PRICING)}</span> : link("plan", "Manage plan", `${out}/billing`) : null}
              {link("app", "Get the app", OUR_APP, <small>Mac and Windows</small>)}
              <hr />
              <button type="button" onClick={() => void logsOut(out).then((good) => setWrong(good ? "" : WRONG))}><Sign name="leave" /> <b>Log out</b></button>
              {wrong ? <p className="red" role="alert">{wrong}</p> : null}
            </>
          );
        }}
      </Pop>
      {canUpgrade(me) ? <Upgrade key={`${called} ${plan}`} /> : null}
      <span className="me-end"><Icon name="up" size="small" />{left === undefined ? null : <Ring share={first ? first.left / Math.max(1, first.of) : 0} says={`${inCredits(left)} left`} />}</span>
    </div>
  );
}

/** Beside the plan, where there is room for it. The name goes first, so it's measured anew whenever the row is wider or narrower. */
function Upgrade() {
  const it = useRef<HTMLAnchorElement>(null);
  useLayoutEffect(() => {
    const [up, row] = [it.current, it.current?.parentElement];
    const name = row?.querySelector(".me-name b");
    if (!up || !row || !name) return;
    const wide = () => name.getBoundingClientRect().width;
    const look = () => {
      up.hidden = true;
      const alone = wide();
      up.hidden = false;
      up.hidden = wide() < alone - 0.1;
    };
    look();
    if (typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(look);
    watch.observe(row);
    return () => watch.disconnect();
  }, []);
  return <a ref={it} className="up" href={PRICING}>Upgrade</a>;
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
