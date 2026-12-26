import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { FolderPlan, Health, Kept } from "../api/types";
import { chosenInApp } from "../explorer/choose";
import { useEscape } from "../lib/keyboard";
import { said } from "../state";
import { Page } from "./Page";
import { Sign } from "./signs";
import { APP, BIN, FILES } from "./words";
import { isHosted } from "../lib/hosted";

const many = (count: number) => (count === 1 ? "design" : `${count} designs`);

/** The computer's own window to choose a folder: in the app the app's, else the server asks for it. */
async function ask(): Promise<FolderPlan | null> {
  if (!APP) return (await api.askFolder()).plan;
  const folder = await chosenInApp();
  return folder ? (await api.planFolder(folder)).plan : null;
}

type Step = { at: "asking" | "nothing" } | { at: "question"; plan: FolderPlan } | { at: "moving"; plan: FolderPlan; kept: Kept["moving"] } | { at: "done"; says: string } | { at: "wrong"; says: string };

interface FolderChoiceProps {
  /** Where they are now. Its name stands here, and the whole way to it when one points at it. */
  folder?: string;
  /** `stayed`: the designs are still in the old folder, so the open one isn't here any more. */
  onChanged: (stayed: boolean) => void;
}

/** The folder of the designs: look into it, or choose another one and say whether those that are there now should come along. */
export function FolderChoice({ folder, onChanged }: FolderChoiceProps) {
  const [step, setStep] = useState<Step>({ at: "nothing" });
  useEscape(() => setStep({ at: "nothing" }), step.at === "question");
  const moving = step.at === "moving";
  useEffect(() => {
    if (!moving) return;
    const timer = window.setInterval(() => void api.health().then(({ designs }) => setStep((now) => (now.at === "moving" ? { ...now, kept: designs.moving } : now)), () => undefined), 500);
    return () => window.clearInterval(timer);
  }, [moving]);

  const choose = async () => {
    setStep({ at: "asking" });
    try {
      const plan = await ask();
      setStep(plan ? { at: "question", plan } : { at: "nothing" });
    } catch (error) {
      setStep({ at: "wrong", says: said(error) });
    }
  };
  const show = () => void api.folder().catch((error: unknown) => setStep({ at: "wrong", says: said(error) }));
  const use = async (plan: FolderPlan, move: boolean) => {
    setStep({ at: "moving", plan, kept: null });
    try {
      const { moved, left, folder, from } = await api.useFolder(plan.folder, move);
      const old = moved ? (left === moved ? ` The old ones could not go to the ${BIN} and are still in ${from}.` : left ? ` ${left === 1 ? "One" : left} of the old ones ${left === 1 ? "is" : "are"} still in ${from}: something was changed there in the last moment. The others are in the ${BIN}.` : ` The old ones are in the ${BIN}.`) : left ? ` ${left === 1 ? "The one" : `The ${left}`} in ${from} will show again when you choose that folder.` : "";
      setStep({ at: "done", says: (moved ? `Your ${many(moved)} ${moved === 1 ? "is" : "are"} in ${folder} now.` : `New designs are kept in ${folder} now.`) + old });
      onChanged(!move);
    } catch (error) {
      setStep({ at: "wrong", says: said(error) });
    }
  };

  if (step.at === "question") {
    const { plan } = step;
    return (
      <div className="permission" role="alertdialog" aria-label="Another folder">
        <p>Your designs will be kept in <b>{plan.shown}</b>.{plan.there ? ` There ${plan.there === 1 ? "is one design" : `are ${plan.there} designs`} already, and you will see all of them together.` : ""}</p>
        {plan.here ? <p>Move your {many(plan.here)} there too?</p> : null}
        <div>
          <button type="button" className="strong" autoFocus onClick={() => void use(plan, plan.here > 0)}>{plan.here ? (plan.here === 1 ? "Move it" : "Move them") : "Use this folder"}</button>
          {plan.here ? <button type="button" className="done" onClick={() => void use(plan, false)}>{plan.here === 1 ? "Leave it where it is" : "Leave them where they are"}</button> : null}
          <button type="button" className="link" onClick={() => setStep({ at: "nothing" })}>Cancel</button>
        </div>
      </div>
    );
  }
  return (
    <>
      <div className="kept">
        {folder ? <><b data-hint={folder}><Sign name="folder" size="small" /> {folder.split(/[\\/]/).at(-1)}</b> <button type="button" className="done" disabled={moving} onClick={show}>Show in {FILES}</button></> : null}
        <button type="button" className="done" disabled={step.at === "asking" || moving} onClick={() => void choose()}>{step.at === "asking" ? "Choose it in the other window" : "Change folder"}</button>
      </div>
      {moving ? <p role="status"><span className="dots" aria-hidden="true"><i /><i /><i /></span>{step.kept ? `Copying and comparing: ${step.kept.done} of ${step.kept.of}` : "One moment"}</p> : null}
      {step.at === "done" ? <p role="status">{step.says}</p> : null}
      {step.at === "wrong" ? <p className="red" role="alert">{step.says}</p> : null}
    </>
  );
}

/** Instead of every page, while the folder of the designs isn't there. An empty one is never begun without a word. */
export function FolderGone({ kept, onLook, onChanged }: { kept: Health["designs"]; onLook: () => void } & FolderChoiceProps) {
  if (isHosted()) return (
    <Page title="Your designs are not here right now" onClose={onLook}>
      <p>They can’t be reached right now. Try it again in a moment.</p>
      <p><button type="button" className="strong" onClick={onLook}>Look again</button></p>
    </Page>
  );
  return (
    <Page title="Your designs are not here right now" onClose={onLook}>
      <p>They are kept in <b>{kept.folder}</b>, and this folder is not there right now. If it is on a drive, plug that drive in. If you renamed or moved the folder, or another drive has its name, choose the right one.</p>
      <p><button type="button" className="strong" onClick={onLook}>Look again</button></p>
      <FolderChoice onChanged={onChanged} />
    </Page>
  );
}
