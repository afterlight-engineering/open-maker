import { before, Install, Trouble } from "./Install";
import { atWork, useInstalls } from "./useInstalls";

/** What the programs of a plugin run on, as long as it isn't on this computer. */
export function Needs({ runsOn }: { runsOn: string[] }) {
  const does = useInstalls();
  const missing = does.programs.filter((one) => runsOn.includes(one.id) && !one.here);
  return missing.length ? (
    <div className="rows">
      {does.wrong ? <p className="red" role="alert">{does.wrong}</p> : null}
      {missing.map((one) => (
        <div key={one.id}>
          <p><b>Needs {one.name}</b>{atWork(one) ? null : <small>{before(one)}</small>}<Trouble program={one} /></p>
          <Install program={one} does={does} />
        </div>
      ))}
    </div>
  ) : null;
}
