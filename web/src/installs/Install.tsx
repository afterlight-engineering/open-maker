import type { Program } from "../api/types";
import { IconButton } from "../components/Icon";
import "../shell/plugins/plugins.css";
import { atWork, type Installs } from "./useInstalls";

const mega = (bytes: number) => Math.round(bytes / 1e6);

/** What goes on with it, in words. */
function inWords({ state, done, of }: NonNullable<Program["job"]>): string {
  if (state === "fetching") return of ? `Downloading ${mega(done)} of ${mega(of)} MB` : "Downloading";
  if (state === "unpacking") return of ? `Unpacking ${Math.round((100 * done) / of)}%` : "Unpacking";
  return { waiting: "Waiting", comparing: "Checking the file", starting: "Trying whether it starts", installing: "Its installer is running", "signing-in": "Sign in in your browser", removing: "Removing" }[state as string] ?? "Working";
}

/** The one thing to press: install it, or see how far it is and stop it. What it says when something went wrong stands beside it (`Trouble`). */
export function Install({ program, does, words, strong = false }: { program: Program; does: Installs; words?: string; strong?: boolean }) {
  const { id, name, job, ours, version, here } = program;
  if (job && atWork(program)) {
    const says = inWords(job);
    return (
      <div className="press going" role="status">
        <span>{says}</span>
        {job.kind === "remove" ? null : <IconButton icon="close" label={`Stop ${name}`} onClick={() => does.stop(id)} />}
        {job.of ? <progress aria-label={name} aria-valuetext={says} value={job.done / job.of} /> : null}
      </div>
    );
  }
  const again = job ? { install: does.start, update: does.start, remove: does.remove, "sign-in": does.signIn }[job.kind] : null;
  if (again) return <button type="button" className="done" aria-label={`Try again: ${name}`} onClick={() => again(id)}>Try again</button>;
  if (here && (!ours || ours === version)) return null;
  return <button type="button" className={strong ? "strong" : "done"} aria-label={`${ours ? "Update" : "Install"} ${name}`} onClick={() => does.start(id)}>{words ?? (ours ? "Update" : "Install")}</button>;
}

/** Why it didn't work. */
export const Trouble = ({ program }: { program: Program }) => (program.job?.state === "failed" ? <small className="red" role="alert">{program.job.says}</small> : null);

/** What somebody should know before they press it. */
export const before = ({ kind, name, size }: Program) => (kind === "ai" ? `This runs ${name}’s own installer. It may add a line to the settings of your Terminal.` : kind === "runtime" ? `${mega(size ?? 0)} MB, only for Open Maker’s plugins` : size ? `${mega(size)} MB, from its makers’ page on GitHub` : "");
