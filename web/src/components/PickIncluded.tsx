import type { RefObject } from "react";
import type { AboutAI, Health, Left, Model } from "../api/types";
import { useMe } from "../lib/me";
import { Icon } from "./Icon";
import { Pop } from "./Pop";

const named = (ai: AboutAI) => ai.models?.filter((one) => one.id) ?? [];

/** Our AI on a server, with more than one model. With a key of one's own it is as in the app. */
export const isIncluded = (ai: AboutAI) => !ai.can_forget && named(ai).length > 1;

/** Which one answers now: the chosen one, or when nothing is left for it, the next best. When it isn't there for anybody, the row that chooses by itself goes on. The server does the same. */
export function answering(ai: AboutAI, left: Left | undefined): Model | undefined {
  const [models, over, away] = [named(ai), left?.over ?? [], left?.away ?? {}];
  const chosen = models.find((one) => one.id === ai.model) ?? models[0];
  const can = (one: Model) => !over.includes(one.id) && !(one.id in away);
  if (!chosen || can(chosen)) return chosen;
  const next = models.find((one) => one.maker && can(one));
  return (chosen.id in away ? models.find((one) => !one.maker && can(one)) ?? next : next) ?? chosen;
}

const ANY = "Any model"; // as the server calls what is for each of them

/** What somebody has for this one: of its kind, and what is for any. The row that chooses by itself can take of all. */
const leftFor = (model: Model, pots: Left["pots"]) => pots?.filter((pot) => !model.pot || pot.name === model.pot || pot.name === ANY).reduce((sum, pot) => sum + pot.left, 0) ?? 0;

/** Before one sends: that this may take the last of it. Nothing is stopped by that. */
export function LastOnes({ ai, left }: { ai: AboutAI; left: Left | undefined }) {
  const now = answering(ai, left);
  const there = now?.takes ? leftFor(now, left?.pots) : 0;
  return now?.takes && there && there < now.takes ? <p className="under-box" role="status">This may use your last {inCredits(there)}. It will be finished in any case.</p> : null;
}

export const inCredits = (number: number) => `${number.toLocaleString("en")} credit${number === 1 ? "" : "s"}`;

/** For whoever has chosen a model: its name, and what kind of designs it is good for. The first row chooses by itself, and has no such line. */
export function GoodFor({ health }: { health: Health | null }) {
  const ai = health?.hosted ? health.ais.find((one) => one.chosen) : undefined;
  const now = ai && isIncluded(ai) ? answering(ai, health?.left) : undefined;
  return now?.good_for ? <p className="good-for">{now.name}: {now.good_for}</p> : null;
}

/** What is left for each kind of models: exactly, so that whoever adds up the numbers under the answers finds the same. */
export function WhatIsLeft({ pots, says }: { pots: NonNullable<Left["pots"]>; says?: "status" }) {
  const again = useMe()?.again;
  return (
    <div className="left-of" role={says}>
      <dl>{pots.map(({ name, left, of }) => <div key={name}><dt>{name}</dt><dd>{left.toLocaleString("en")} of {inCredits(of)}</dd><i aria-hidden="true"><b style={{ width: `${(100 * left) / Math.max(1, of)}%` }} /></i></div>)}</dl>
      {again ? <small>New credits on {again}</small> : null}
      <small>What a design takes depends on the model and on how much there is to work out. You see it under each answer.</small>
    </div>
  );
}

interface PickIncludedProps {
  ai: AboutAI;
  left: Left | undefined;
  onModel: (model: string) => void;
  onOpen: () => void;
  backTo?: RefObject<HTMLElement | null>;
  opener?: RefObject<HTMLButtonElement | null>;
}

/** Which model draws, where our AI is included: it stands in the place of "Your AI" and looks like that. The best one stands first and answers until somebody chooses. */
export function PickIncluded({ ai, left, onModel, onOpen, backTo, opener }: PickIncludedProps) {
  const now = answering(ai, left);
  return (
    <Pop backTo={backTo} opener={opener} className="pick which" listClass="models left-open" label="Your AI" more="Choose which model draws for you" onOpen={onOpen} button={<><span>{now?.name}</span> <Icon name="down" size="small" /></>}>
      {(close) => (
        <>
          <div className="rows-that-scroll">
            {named(ai).map((one) => {
              const [over, back] = [left?.over?.includes(one.id) === true, left?.away?.[one.id]];
              const away = back !== undefined;
              return (
                <button key={one.id} type="button" aria-pressed={one === now} disabled={over || away} onClick={() => { close(); if (one.id !== ai.model) onModel(one.id); }}>
                  <span className="two-lines"><b>{one.name}{one.maker ? <i> {one.maker}</i> : null}</b>{away || one.about ? <small>{away ? ["Unavailable right now", back].filter(Boolean).join(", ") : one.about}</small> : null}</span>
                  {over ? <small>No credits left</small> : one === now ? <Icon name="good" size="small" /> : null}
                </button>
              );
            })}
          </div>
          {left?.pots ? <><hr /><WhatIsLeft pots={left.pots} /></> : null}
        </>
      )}
    </Pop>
  );
}
