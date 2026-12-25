import { useState } from "react";
import { api } from "../api/client";
import type { Health, Update } from "../api/types";
import { ago } from "../lib/words";
import { said } from "../state";
import { NEWEST } from "./places";
import { Sign } from "./signs";

/** Which version this is, whether there is a newer one, and when that was looked up. */
export function Updates({ health: { version, update, examples_on }, onChanged }: { health: Health; onChanged: () => void }) {
  const [wrong, setWrong] = useState("");
  const ask = (does: () => Promise<unknown>) => {
    setWrong("");
    does().then(onChanged, (error: unknown) => setWrong(said(error)));
  };
  return (
    <>
      <p className="lead">You have version {version}.</p>
      {update.version ? (
        <section className="update" aria-label={`Version ${update.version}`}>
          <h3>Version {update.version} {update.state === "ready" || update.state === "relaunching" ? "is ready" : update.state === "new-app" ? "needs a new app" : update.state === "failed" ? "isn’t ready here yet" : "is out"}</h3>
          {update.what.length ? <ul>{update.what.map((one) => <li key={one}>{one}</li>)}</ul> : null}
          {update.state === "relaunching" ? (
            <p role="status">Open Maker starts again as soon as your AI is done, and this page loads by itself. If it doesn’t, start Open Maker in the Terminal.</p>
          ) : update.state === "ready" ? (
            <>
              <p><button type="button" className="strong" onClick={() => ask(api.relaunch)}>Relaunch to update</button></p>
              <p className="hint">It has drawn something on this computer already. Your designs, your settings and what you typed stay as they are.</p>
            </>
          ) : update.state === "new-app" ? (
            <>
              <p>Download <b>Open-Maker.exe</b> from our page and open it. It installs itself over this one, and your designs and settings stay. Windows may show its blue warning once more, as the first time: press <b>More info</b>, then <b>Run anyway</b>.</p>
              <p><a className="strong" href={NEWEST} target="_blank" rel="noopener noreferrer">Get the new app <Sign name="out" size="small" /></a></p>
            </>
          ) : update.state === "working" ? (
            <p role="status"><span className="dots" aria-hidden="true"><i /><i /><i /></span>It’s being downloaded and tried. You can go on designing.</p>
          ) : (
            <>
              {update.state === "failed" ? <p>{update.says}{update.on ? " Open Maker tries it again by itself." : ""}</p> : null}
              <p><button type="button" className="done" onClick={() => ask(api.update)}>{update.state === "failed" ? "Try again" : "Download"}</button></p>
            </>
          )}
        </section>
      ) : null}
      {update.possible ? (
        <>
          <div className="rows">
            <div>
              <p role="status">{update.looking ? <><span className="dots" aria-hidden="true"><i /><i /><i /></span>Checking for updates</> : looked(update)}</p>
              <button type="button" className="done" disabled={update.looking || update.state === "working" || update.state === "relaunching"} onClick={() => ask(() => api.look(true))}>Check now</button>
            </div>
          </div>
          <label className="switch">
            <input type="checkbox" checked={update.on} onChange={(event) => ask(() => api.updates(event.target.checked))} />
            <span>
              Download updates automatically
              <span className="hint">When this page opens, and every six hours while it is open, Open Maker checks GitHub for a new version. It downloads it, about 3 MB, and tries it in the background, and you get it when you relaunch. GitHub sees your internet address then, as every website does. Nothing else is sent. Switched off, Open Maker only checks when you press “Check now”.</span>
            </span>
          </label>
        </>
      ) : (
        <p className="hint">This copy doesn’t check for updates. The app or the folder of code that it came with keeps it up to date.</p>
      )}
      <label className="switch">
        <input type="checkbox" checked={examples_on} onChange={(event) => ask(() => api.ours(event.target.checked))} />
        <span>
          Check for new designs from us once a day
          <span className="hint">They come from our website, which sees your internet address then, as every website does. Without this you keep the ones that you have.</span>
        </span>
      </label>
      {wrong ? <p className="red" role="alert">{wrong}</p> : null}
    </>
  );
}

function looked({ looked, version, passed, on }: Update) {
  if (!looked) return on ? "It hasn’t checked for updates yet." : "It only checks when you press “Check now”.";
  const when = ago(new Date(looked.at * 1000).toISOString());
  if (looked.trouble) return <><b>It couldn’t check for updates</b><small>It tried {when}. {looked.trouble} {on ? "It tries again in about ten minutes." : "Press “Check now” to try again."} The version that you have works as before.</small></>;
  if (version) return <small>Checked {when}</small>;
  if (passed) return <><b>You went back from version {passed}</b><small>So it isn’t offered again, and the next one will be. Checked {when}</small></>;
  return <><b>You have the newest version</b><small>Checked {when}</small></>;
}
