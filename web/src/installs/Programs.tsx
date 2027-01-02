import { Sign } from "../shell/signs";
import type { Program } from "../api/types";
import { before, Install, Trouble } from "./Install";
import { atWork, useInstalls } from "./useInstalls";

const KINDS = [["slicer", "Slicers"], ["ai", "AIs"], ["runtime", "For plugins"]] as const;

/** In the settings: everything that Open Maker can put on this computer, and what is here already. */
export function Programs({ onChanged }: { onChanged: () => void }) {
  const does = useInstalls(onChanged);
  return (
    <>
      <p className="lead">Open Maker works with programs from other makers. Here it gets them for you.</p>
      {does.wrong ? <p className="red" role="alert">{does.wrong}</p> : null}
      {KINDS.map(([kind, title]) => {
        const these = does.programs.filter((one) => one.kind === kind);
        return these.length ? (
          <section key={kind} aria-label={title}>
            <h3>{title}</h3>
            <div className="rows">
              {these.map((one) => (
                <div key={one.id}>
                  <p><b>{one.name}</b><small>{about(one)}</small><Trouble program={one} /></p>
                  {one.ours && !atWork(one) ? <button type="button" className="link" aria-label={`Remove ${one.name}`} onClick={() => does.remove(one.id)}>Remove</button> : null}
                  <a className="link" href={one.page} target="_blank" rel="noopener noreferrer" aria-label={`The page of ${one.name}`}>Its page <Sign name="out" size="small" /></a>
                  <Install program={one} does={does} />
                </div>
              ))}
            </div>
          </section>
        ) : null;
      })}
      <p className="hint">Nothing is installed before you press it, and Open Maker never changes a program that you installed yourself. Slicers, Node.js and uv come in a version that we chose, and have to match its checksum. An AI comes in its newest version, through its own installer. Each of them has terms of its own.</p>
    </>
  );
}

function about(one: Program): string {
  if (one.ours) return one.ours === one.version ? `Version ${one.ours}. Installed by Open Maker` : `You have version ${one.ours}. Version ${one.version} is here`;
  if (one.here && !atWork(one)) return "On this computer";
  return before(one);
}
