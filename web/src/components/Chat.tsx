import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode, type UIEvent } from "react";
import type { AreaSelection, Design, Health, Line, Permission, Question, Said } from "../api/types";
import { Sent, useAround } from "../bring";
import { inWords, useWaiting } from "../lib/awake";
import { isHosted } from "../lib/hosted";
import { cannotVerify } from "../lib/verified";
import { useTyped } from "../lib/typed";
import { Thumb } from "../shell/Thumb";
import { SWITCH } from "../shell/words";
import type { Maker } from "../state";
import { Elsewhere, Row, type Waits } from "../waits";
import { DesignReview } from "./DesignReview";
import { Box } from "./Box";
import { Icon, IconButton } from "./Icon";
import { GoodFor, inCredits } from "./PickIncluded";
import { RichText } from "./RichText";

const CHANGES = ["Rounder edges", "A bit bigger", "Add my name to it"]; // where nobody knows better
const AIR = 12; // above an answer that is read from its beginning
export const LONG = 300; // seconds, after which it is asked whether to go on

interface ChatProps {
  health: Health | null;
  does: Maker["ai"];
  design: Design | null;
  talk: Said[];
  activity?: ReactNode;
  /** What fits this very design, while nobody has said anything yet. */
  ideas: string[];
  working: boolean;
  shown: number | null;
  reviewable?: boolean;
  permission: Permission | null;
  spot: AreaSelection | null;
  onSpot: (spot: null) => void;
  onSettings: () => void;
  onSend: (message: string) => Promise<boolean>;
  /** What was written while the AI is at work. */
  waits: Waits;
  onStop: () => void;
  onAnswer: (option: string | null) => void;
  onShow: (version: number) => void;
  onFold: () => void;
  /** The design of the last time is on its way. */
  opening?: boolean;
  /** On a phone: the AI has a question, and nothing else needs room until it is answered. */
  asks?: boolean;
  /** On a phone: somebody pressed the last answer, to read all of it. */
  reads?: boolean;
}

/** What one says in words. It is a conversation and nothing else: no slider, no colour, no tool. */
export function Chat({ health, does, design, talk, activity, ideas, working, shown, reviewable = false, permission, spot, onSpot, onSettings, onSend, waits, onStop, onAnswer, onShow, onFold, opening = false, asks = false, reads = false }: ChatProps) {
  const list = useRef<HTMLDivElement>(null);
  const { brought } = useAround();
  const blocked = cannotVerify(health, !!design && shown !== null, !!spot || brought.reading || !!brought.waiting.length);
  const follows = useRef(true); // it stays at the end, but nobody who reads further up is pulled away
  const last = talk.at(-1);
  const long = talk.length + waits.ones.length;
  /** The first answer that names the switch for the web, as long as it is off. An AI that can't search has nothing to offer. */
  const offers = health?.looks_up === false && health.ais.some((ai) => ai.chosen && ai.looks_up) ? talk.findIndex((one) => one.who === "ai" && one.text.includes(SWITCH)) : -1;
  const [back, setBack] = useState<{ text: string } | null>(null);
  const [other, setOther] = useState<number | null>(null); // so long was the talk when somebody wanted to write something else than an answer
  const alone = asks && other !== long && !health?.left?.full && health?.left?.share !== 0; // the box says when nothing is left, so it stays then
  useLayoutEffect(() => {
    follows.current = true;
  }, [long, design?.id]);
  const was = useRef(0);
  /** Only who scrolls up leaves the end. A picture that has just come makes the talk longer, and nobody has moved. */
  const scrolled = ({ currentTarget: box }: UIEvent<HTMLElement>) => {
    if (box.scrollHeight - box.scrollTop - box.clientHeight < 40) follows.current = true;
    else if (box.scrollTop < was.current) follows.current = false;
    was.current = box.scrollTop;
  };
  const toTheEnd = () => {
    const box = list.current;
    if (!follows.current || !box) return;
    const answer = alone || (reads && !working) ? [...box.querySelectorAll(":scope > .ai")].at(-1) : null; // it is read from its beginning
    box.scrollTo?.({ top: answer ? box.scrollTop + answer.getBoundingClientRect().top - box.getBoundingClientRect().top - AIR : box.scrollHeight });
  };
  useLayoutEffect(toTheEnd, [last, permission, long, working, design, alone, reads, activity]);
  // A phone's keyboard takes half of the room. The field that somebody types in stays in sight, with its question.
  useEffect(() => {
    const [box, seen] = [list.current, window.visualViewport];
    if (!alone || !box) return;
    const keeps = () => window.requestAnimationFrame(() => document.activeElement?.closest(".questions label")?.scrollIntoView({ block: "nearest" }));
    box.addEventListener("focusin", keeps);
    seen?.addEventListener("resize", keeps);
    return () => {
      box.removeEventListener("focusin", keeps);
      seen?.removeEventListener("resize", keeps);
    };
  }, [alone]);

  return (
    <section className="card chat" aria-label="Chat" data-quiet={(!activity && talk.length === 0) || undefined} data-asks={alone || undefined}>
      <div className="head">
        <b>Chat</b>
        <IconButton icon="fold" label="Fold the chat away" onClick={onFold} />
      </div>
      <GoodFor health={health} />
      <div className="talk" ref={list} aria-live="polite" onLoadCapture={() => window.requestAnimationFrame(toTheEnd)} onScroll={scrolled}>
        {talk.length === 0 && opening ? <Opening /> : !activity && talk.length === 0 ? (
          <div className="empty">
            <p>Move a slider, or say what should change.</p>
            <div className="next">{(ideas.length ? ideas : CHANGES).map((idea) => <button key={idea} type="button" onClick={() => void onSend(idea)}>{idea}</button>)}</div>
          </div>
        ) : null}
        {talk.map((one, at) =>
          one.who === "you" ? (
            <p key={at} className="you"><span className="unseen">You: </span><Sent files={one.files} design={design?.id ?? null} />{one.text}</p>
          ) : (
            <Answer blocked={blocked} key={at} one={one} design={design} now={working && at === talk.length - 1} last={at === talk.length - 1 && !working} onNext={alone} shown={shown} onShow={onShow} onSend={(text) => void onSend(text)} onStop={onStop} onSwitch={at === offers ? onSettings : undefined} asked={permission !== null} />
          ),
        )}
        {activity}
        {reviewable && !blocked && !working && !permission && design && shown !== null && !design.unsaved?.[shown] &&
          <DesignReview key={JSON.stringify([design.id, shown])} design={design.id} shown={shown} />}
        {permission ? (
          <div className="permission" role="alertdialog" aria-label="Your agent asks for a permission">
            <p>{permission.why ?? "Your agent wants to do something of its own on this computer:"}</p>
            {permission.why ? <p className="wants">{permission.wants}</p> : <code>{permission.wants}</code>}
            <div>
              {permission.options.map((option) => (
                <button key={option.id} type="button" className={option.kind.startsWith("allow") ? "done" : "strong"} onClick={() => onAnswer(option.id)}>{option.says}</button>
              ))}
              {permission.options.some((option) => option.kind.startsWith("reject")) ? null : <button type="button" className="strong" onClick={() => onAnswer(null)}>Don’t allow it</button>}
            </div>
          </div>
        ) : null}
        <Row {...waits} onChange={(key) => setBack({ text: waits.onChange(key) })} />
        {alone ? <button type="button" className="link" onClick={() => setOther(long)}>Write something else</button> : null}
      </div>
      {waits.elsewhere ? <Elsewhere {...waits.elsewhere} /> : null}
      {alone ? null : <Box saved={!!design && shown !== null} of={design?.id ?? "new"} health={health} does={does} working={working} back={back} placeholder={spot ? "What should change here?" : "What should change?"} spot={spot} onSpot={onSpot} onSettings={onSettings} onSend={onSend} onWait={waits.onAdd} onStop={onStop} />}
    </section>
  );
}

interface AnswerProps {
  blocked: string;
  one: Said;
  design: Design | null;
  now: boolean;
  last: boolean;
  /** With "return" one goes from one question to the next, as phones do it. */
  onNext: boolean;
  shown: number | null;
  onShow: (version: number) => void;
  onSend: (text: string) => void;
  onStop: () => void;
  /** To the settings, when the AI has just said that a search on the web would help. */
  onSwitch?: () => void;
  /** The person is asked for a permission, and until they answer nothing goes on. */
  asked: boolean;
}

function Answer({ blocked, one, design, now, last, onNext, shown, onShow, onSend, onStop, onSwitch, asked }: AnswerProps) {
  const took = [one.model, one.credits && inCredits(one.credits)].filter(Boolean).join(" · ");
  const steps = one.lines?.filter((line) => line.status !== "now" && !line.links) ?? [];
  const web = one.lines?.filter((line) => line.links) ?? [];
  const newest = one.lines?.at(-1);
  const made = one.versions?.at(-1);
  const about = design?.versions.find((version) => version.number === made);
  const before = design?.versions.findLast((version) => version.number < (one.versions?.[0] ?? 0))?.number;
  return (
    <div className="ai">
      {one.ai === "local" ? <p className="note">Local edit</p> : <span className="unseen">Your AI: </span>}
      {one.note ? <p className="note">{one.note}</p> : null}
      {one.text.trim() ? <RichText text={one.text.trim()} className="text" /> : null}
      {onSwitch && !now ? <button type="button" className="done" onClick={() => onSwitch()}>Open Settings, {isHosted() ? "Usage" : "Your AI"}</button> : null}
      {web.length ? <OnTheWeb lines={web} now={now} /> : null}
      {now ? <Working says={asked ? "Waiting for your answer" : newest?.links ? "Looking it up" : (newest?.says ?? "Thinking")} begun={one.seconds ?? 0} onStop={onStop} /> : null}
      {made && design && !now ? (
        <button type="button" className="made" aria-current={made === shown} onClick={() => onShow(made)}>
          <Thumb design={design.id} number={made} />
          <span>
            <b>Version {made}</b>
            {about?.why ? <em>{about.why}</em> : null}
            {one.credits ? <small>{took}</small> : one.seconds || one.model ? <small>Drawn{one.model ? ` by ${one.model}` : ""}{one.seconds ? ` in ${time(one.seconds)}` : ""}</small> : null}
          </span>
        </button>
      ) : null}
      {!now && (steps.length || (one.versions?.length ?? 0) > 1) ? (
        <div className="how">
          <details>
            <summary>How it got there</summary>
            <ul>{steps.map((line, at) => <li key={at} className={line.status === "failed" ? "failed" : undefined}>{line.says}</li>)}</ul>
            <p className="versions">{one.versions?.slice(0, -1).map((version) => <button key={version} type="button" className="link" aria-current={version === shown} onClick={() => onShow(version)}>Version {version}</button>)}</p>
          </details>
        </div>
      ) : null}
      {one.after ? <p className="note">{one.after}</p> : null}
      {one.questions?.length ? <Questions local={one.ai === "local"} blocked={blocked} questions={one.questions} open={last} onNext={onNext} onSend={onSend} /> : null}
      {took && !made && !now ? <p className="note">{took}</p> : null}
      {one.trouble ? <p className="red" role="alert">{one.trouble}</p> : null}
      {last && (one.next?.length || (made && before)) ? (
        <div className="next" role="group" aria-label="What next">
          {made && before ? (
            shown === before ? <button type="button" className="undo" onClick={() => onShow(made)}><Icon name="redo" size="small" /> Put it back</button> : <button type="button" className="undo" data-hint={`Back to version ${before}`} onClick={() => onShow(before)}><Icon name="undo" size="small" /> Undo</button>
          ) : null}
          {one.next?.map((idea) => <button key={idea} type="button" onClick={() => onSend(idea)}>{idea}</button>)}
        </div>
      ) : null}
    </div>
  );
}

const FEW = 3;
const count = (many: number, one: string, more: string) => (many ? [`${many} ${many === 1 ? one : more}`] : []);

/** Each search and each page, whole. Open while it works, so that nobody has to look for what goes out. Many of them, or many links, fold up behind the answer, and the line says how many there were. */
function OnTheWeb({ lines: saved, now }: { lines: Line[]; now: boolean }) {
  const lines = saved.filter(({ says }) => typeof says === "string").map(({ says, status, asks, links }) => ({
    says, status, asks: typeof asks === "string" ? asks : "",
    good: Array.isArray(links) ? links.filter((url) => typeof url === "string" && place(url)) : [],
  }));
  const pages = lines.filter(({ says }) => says.startsWith("Web page")).length;
  const many = lines.length > FEW || lines.flatMap(({ good }) => good).length > FEW ? `: ${[...count(lines.length - pages, "search", "searches"), ...count(pages, "page", "pages")].join(" and ")}` : "";
  return (
    <details className="web" open={now || !many}>
      <summary>Looked up on the web{many}</summary>
      <ul>
        {lines.map(({ says, status, asks, good }) => {
          const itself = good.find((url) => says.endsWith(url));
          const name = (url: string) => (url === itself ? url : good.some((other) => other !== url && place(other) === place(url)) ? url.slice("https://".length) : place(url)); // two pages of one website have to be told apart
          return (
            <li key={`${says} ${asks}`}>
              {itself ? says.slice(0, -itself.length) : says} {good.map((url) => <a key={url} className={url === itself ? "link whole" : "link"} href={url} target="_blank" rel="noopener noreferrer">{name(url)}</a>)}
              {status === "failed" ? <small>{says.startsWith("Web page") ? "It stayed shut, because it doesn’t lead out to the web." : "It brought nothing back."}</small> : null}
              {asks ? <small>It wanted to know: “{asks}”</small> : null}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

/** The name of a website, if it is one that may be pressed: a talk can come from somebody else, too. */
function place(url: string) {
  return /^https:\/\/(?:www\.)?([a-z0-9.-]+)(?:[/?#]|$)/.exec(url)?.[1] ?? "";
}

const time = (seconds: number) => (seconds === 1 ? "1 second" : seconds < 90 ? `${seconds} seconds` : `${Math.round(seconds / 60)} minutes`);

function Opening() {
  const { waits } = useWaiting();
  return <div className="ai"><p className="doing" role="status"><span className="dots" aria-hidden="true"><i /><i /><i /></span>{inWords(waits) ?? "Opening the design"}</p></div>;
}

/** What it does right now, and for how long already. */
function Working({ says, begun, onStop }: { says: string; begun: number; onStop: () => void }) {
  const { waits } = useWaiting();
  const [since] = useState(() => Date.now() - begun * 1000);
  const [seconds, setSeconds] = useState(begun);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds(Math.round((Date.now() - since) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [since]);
  return (
    <>
      <p className="doing"><span className="dots" aria-hidden="true"><i /><i /><i /></span>{inWords(waits) ?? says}{seconds >= 5 ? <small aria-hidden="true">{seconds} s</small> : null}</p>
      {seconds >= LONG ? <p className="hint">This takes long. You can let it go on, or <button type="button" className="link" onClick={onStop}>stop it</button> and ask for a simpler shape.</p> : null}
    </>
  );
}

function Questions({ local, blocked, questions, open, onNext, onSend }: { local: boolean; blocked: string; questions: Question[]; open: boolean; onNext: boolean; onSend: (text: string) => void }) {
  const [answers, setAnswers] = useState<string[]>(() => questions.map((question) => question.suggestion ?? ""));
  const [usual] = useState(() => JSON.stringify(answers));
  useTyped(open ? `answers:${questions.map((question) => question.question).join(" ")}` : "answers", open ? JSON.stringify(answers) : usual, (kept) => setAnswers(JSON.parse(kept) as string[]), usual);
  const unit = (question: Question) => question.unit && !(question.suggestion ?? "").includes(question.unit) ? question.unit : "";
  const text = questions.map((question, at) => `${question.question} ${answers[at]?.trim()}${/^[\d.,]+$/.test(answers[at]?.trim() ?? "") && unit(question) ? ` ${unit(question)}` : ""}`).join("\n");
  const next = (event: KeyboardEvent<HTMLInputElement>) => {
    const fields = [...(event.currentTarget.form?.querySelectorAll("input") ?? [])];
    const to = fields[fields.indexOf(event.currentTarget) + 1];
    if (!onNext || event.key !== "Enter" || !to) return;
    event.preventDefault();
    to.focus();
  };
  return (
    <form className="questions" onSubmit={(event) => { event.preventDefault(); if (open && !(local && blocked)) onSend(local ? "/verify " + answers.join(" ").trim() : text); }}>
      {questions.map((question, at) => (
        <label key={at}>
          {question.question}
          {question.why ? <span className="hint">{question.why}</span> : null}
          <span className="answer">
            <input value={answers[at]} disabled={!open} enterKeyHint={onNext ? (at < questions.length - 1 ? "next" : "send") : undefined} onKeyDown={next} onChange={(event) => setAnswers(answers.map((answer, other) => (other === at ? event.target.value : answer)))} />
            {unit(question)}
          </span>
        </label>
      ))}
      {open && local && blocked ? <p role="status" className="hint">{blocked}</p> : open ? <button type="submit" className="strong" disabled={answers.some((answer) => !answer.trim())}>{local ? "Answer locally" : "Send the answers"}</button> : null}
    </form>
  );
}
