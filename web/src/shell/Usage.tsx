import { useEffect } from "react";
import type { AboutAI, Health, Left, Model } from "../api/types";
import { Icon } from "../components/Icon";
import { answering, inCredits, isIncluded, WhatIsLeft } from "../components/PickIncluded";
import { askAgain, useMe, type Me } from "../lib/me";
import { PRICING } from "./places";

const day = (at: number) => new Date(at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" });

/** What is left, with until when, and what a design takes with each model. One chooses it here, too. */
export function Usage({ health: { ais, left }, onModel }: { health: Pick<Health, "ais" | "left">; onModel: (model: string) => void }) {
  const me = useMe();
  const ai = ais.find(({ chosen }) => chosen) ?? ais[0];
  useEffect(askAgain, [left]);
  return (
    <div className="usage">
      {me?.credits?.length ? <Bars credits={me.credits} /> : left?.pots ? <WhatIsLeft pots={left.pots} says="status" /> : null}
      {me?.sells ? <a className="done" href={PRICING}>{me.plan ? "Change plan" : "Get credits"}</a> : null}
      {ai && isIncluded(ai) ? <Models ai={ai} left={left} onModel={onModel} /> : null}
    </div>
  );
}

const Bars = ({ credits }: { credits: NonNullable<Me["credits"]> }) => (
  <dl className="bars" role="status">
    {credits.map(({ name, left, of, until }) => (
      <div key={`${name} ${until}`}><dt>{name}</dt><dd>{left.toLocaleString("en")} of {inCredits(of)}</dd><i aria-hidden="true"><b style={{ width: `${(100 * left) / Math.max(1, of)}%` }} /></i><small>{until ? `Until ${day(until)}` : name === "Bought credits" ? "Never expire" : ""}</small></div>
    ))}
  </dl>
);

function Models({ ai, left, onModel }: { ai: AboutAI; left: Left | undefined; onModel: (model: string) => void }) {
  const now = answering(ai, left);
  const line = (one: Model) => {
    const back = left?.away?.[one.id];
    const over = left?.over?.includes(one.id) === true;
    const takes = one.takes && one.maker ? `about ${inCredits(one.takes)}` : "";
    return (
      <li key={one.id}>
        <button type="button" aria-pressed={one === now} disabled={over || back !== undefined} onClick={() => one.id !== ai.model && onModel(one.id)}>
          <span><b>{one.name}{one.maker ? <i> {one.maker}</i> : null}{one.sign ? <em className="soon">{one.sign}</em> : null}</b><small>{back !== undefined ? ["Unavailable right now", back].filter(Boolean).join(", ") : one.good_for || (one.maker ? "" : one.about.split(" · ")[0])}</small></span>
          <small>{over ? "No credits left" : takes}</small>
          <Icon name="good" size="small" />
        </button>
      </li>
    );
  };
  return (
    <>
      <h3>What a design usually takes</h3>
      <ul className="models-list">{ai.models?.filter((one) => one.id).map(line)}</ul>
      <p className="hint">It depends on how much there is to work out. A change takes less. You see the number under each answer.</p>
    </>
  );
}
