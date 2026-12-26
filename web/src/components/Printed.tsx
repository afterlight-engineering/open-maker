import { useState, type ReactNode, type RefObject } from "react";
import type { Version } from "../api/types";
import { fileName } from "../lib/words";
import { Sign } from "../shell/signs";
import { useHosted } from "../lib/hosted";
import { IconButton, Sun } from "./Icon";
import { Pop } from "./Pop";
import { below } from "../lib/below";

/** Saves a file as a link would, without leaving the page. */
function save(address: string, name: string) {
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  link.click();
}

/** The way to a printed one. `wait`: what stands here until the version is the one that is on the screen. Nothing is saved or opened before "Continue", and afterwards the card stays: whoever comes back has to know what is next. */
export function Printed({ version, title, page, onOpen, wait, opener }: { version: Version; title: string; page: string; onOpen: () => void; wait: ReactNode; opener?: RefObject<HTMLButtonElement | null> }) {
  const hosted = useHosted(); // on our server it's the one thing that one can buy with the design. In the app it stays quiet
  const [saved, setSaved] = useState("");
  const address = below(`/api/designs/${version.design}/${version.number}.3mf`);
  const file = fileName(title, version.number, "3mf");
  return (
    <Pop opener={opener} className={hosted ? "strong order" : "text-button"} listClass="have" label="Order a print" hint="Afterlight Engineering prints it and ships it to you" onOpen={() => { setSaved(""); onOpen(); }} stays button={<>{hosted ? null : <Sun />} Order a print</>}>
      {(close) => wait ?? (saved ? (
        <>
          <h3>Your file is downloaded</h3>
          <p>Attach <b>{saved}</b> on the page that just opened. It’s usually in your Downloads folder.</p>
          <div>
            <a className="link" href={page} target="_blank" rel="noopener noreferrer">Open the page again</a>
            <button type="button" className="strong" onClick={close}>Done</button>
          </div>
        </>
      ) : (
        <>
          <h3>Afterlight Engineering prints it and ships it to you</h3>
          <p>Your file is downloaded and our website opens. Attach it there, and we’ll email you a quote. Nothing is printed until you approve it.</p>
          <div>
            <a className="strong" href={page} target="_blank" rel="noopener noreferrer" onClick={() => { save(address, file); setSaved(file); }}>Continue <Sign name="out" size="small" /></a>
          </div>
          <IconButton icon="close" label="Close" onClick={close} />
        </>
      ))}
    </Pop>
  );
}
