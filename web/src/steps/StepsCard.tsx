import { Fragment, useEffect, useRef, useState } from "react";
import type { Filament } from "../api/types";
import { Icon, IconButton } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { fileName } from "../lib/words";
import { asText, boughtIn, called, inWords, needsOf } from "./needs";
import type { Said } from "./said";
import { useWalk, type Steps } from "./useSteps";
import type { Walk } from "./walk";
import "./steps.css";

/** What only the window around the design knows. */
export interface ForSteps {
  title: string;
  filament: (part: string) => Filament | undefined;
  /** Says this to the person's AI. */
  onAsk: (message: string) => void;
}

export interface StepsCardProps extends ForSteps {
  steps: Steps;
  right: number;
  rests: boolean;
  onClose: () => void;
}

/** At the right of the design: the steps, or what one needs for them. */
export function StepsCard({ steps, right, rests, onClose, title, filament, onAsk }: StepsCardProps) {
  const [list, setList] = useState(false);
  const { said, trouble, version, walk } = steps;
  useEscape(onClose);
  return (
    <section className="card steps" aria-label="How to put it together" data-below={!right || undefined} style={{ right: right || undefined }}>
      <div className="head"><b>How to put it together</b><IconButton icon="close" label="Close" onClick={onClose} /></div>
      <div className="choice" role="group" aria-label="Show">
        <button type="button" aria-pressed={!list} onClick={() => setList(false)}>Steps</button>
        <button type="button" aria-pressed={list} onClick={() => setList(true)}>What you need</button>
      </div>
      {said && walk ? (
        <>
          <Whose of={said.version} version={version} rests={rests} onAsk={onAsk} />
          {list ? <Needs said={said} parts={steps.parts.list} title={title} version={version} filament={filament} /> : <List walk={walk} parts={steps.parts.list} />}
        </>
      ) : <p className="whose" role="status">{trouble || "Looking how the parts go together"}</p>}
    </section>
  );
}

/** Nothing, when the steps were written for this very version. */
function Whose({ of, version, rests, onAsk }: { of: number | null; version: number; rests: boolean; onAsk: (message: string) => void }) {
  if (of === version) return null;
  const [says, press, message] = of === null
    ? ["This order comes from the shapes alone. Your AI can write what to do in each step, and what you need to buy.", "Let my AI write it", "Write down how I put this together, step by step, and what I need to buy for it."]
    : [`These steps are from version ${of}. The design has changed since then.`, "Bring them up to date", "The design has changed. Bring the steps for putting it together up to date, and what I need to buy for it."];
  return <div className="whose"><p>{says}</p><button type="button" className="quiet-press" disabled={rests} onClick={() => onAsk(message)}>{press}</button></div>;
}

function List({ walk, parts: list }: { walk: Walk; parts: { name: string; label?: string | undefined; group?: string | undefined; bought?: string | undefined }[] }) {
  const now = useWalk(walk, (one) => Math.ceil(one.at) - 1, 0);
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => void row.current?.scrollIntoView?.({ block: "nearest" }), [now]);
  const bought = walk.steps.map((step) => boughtIn(step, list));
  return (
    <ol>
      {walk.steps.map(({ says, careful, needs, parts }, at) => (
        <Fragment key={at}>
          {bought[at]!.length && !bought[at - 1]?.length ? <li className="bought-run" aria-hidden="true"><Icon name="cart" size="small" /> Bought parts</li> : null}
          <li ref={at === now ? row : undefined} data-bought={bought[at]!.length ? "" : undefined}>
            <button type="button" aria-current={at === now ? "step" : undefined} onClick={() => walk.go(at + 1)}>
              <b>{at + 1}</b>
              <span>
                {says || parts.map((part, at) => {
                  const { name, side } = list[part] ? called(list[part]) : { name: "", side: "" };
                  return <Fragment key={part}>{at ? ", " : ""}{name}{side ? <span className="side"> {side}</span> : null}</Fragment>;
                })}
                {bought[at]!.map((what) => <span key={what} className="bought"><Icon name="cart" size="small" /> Bought part: {what}</span>)}
                {careful ? <span className="careful"><Icon name="look" size="small" /> {careful}</span> : null}
                {needs.length ? <small>{needs.map(inWords).join(" · ")}</small> : null}
              </span>
            </button>
          </li>
        </Fragment>
      ))}
    </ol>
  );
}

function Needs({ said, parts, title, version, filament }: Pick<ForSteps, "title" | "filament"> & { said: Said; parts: { name: string; bought?: string | undefined }[]; version: number }) {
  const [copied, setCopied] = useState("Copy");
  const groups = needsOf(said.steps, parts, filament);
  const text = asText(title, version, groups);
  const copy = () => void navigator.clipboard.writeText(text).then(() => setCopied("Copied"), () => setCopied("Not copied"));
  useEffect(() => {
    if (copied === "Copy") return;
    const timer = window.setTimeout(() => setCopied("Copy"), 1600);
    return () => window.clearTimeout(timer);
  }, [copied]);
  return (
    <>
      <div className="needs">
        {groups.map(([says, things]) => <section key={says}><h3>{says}</h3><ul>{things.map((thing) => <li key={thing}>{thing}</li>)}</ul></section>)}
      </div>
      <div className="take">
        <button type="button" className="quiet-press" aria-live="polite" onClick={copy}>{copied}</button>
        <button type="button" className="quiet-press" onClick={() => save(text, fileName(`${title} what you need`, version, "txt"))}>Save as text</button>
      </div>
    </>
  );
}

function save(text: string, name: string) {
  const address = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  Object.assign(document.createElement("a"), { href: address, download: name }).click();
  window.setTimeout(() => URL.revokeObjectURL(address), 1000);
}
