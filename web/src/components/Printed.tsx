import { useState, type ReactNode, type RefObject } from "react";
import type { Version } from "../api/types";
import { fileName } from "../lib/words";
import { Sign } from "../shell/signs";
import { IconButton, Sun } from "./Icon";
import { Pop } from "./Pop";

/** Saves a file as a link would, without leaving the page. */
function save(address: string, name: string) {
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  link.click();
}

/** The way to a printed one. `wait`: what stands here until the version is the one that is on the screen. Nothing is saved or opened before "Continue", and afterwards the card stays: whoever comes back has to know what is next. */
export function Printed({ version, title, page, onOpen, wait, opener }: { version: Version; title: string; page: string; onOpen: () => void; wait: ReactNode; opener?: RefObject<HTMLButtonElement | null> }) {
  const [saved, setSaved] = useState("");
  const address = `/api/designs/${version.design}/${version.number}.3mf`;
  const file = fileName(title, version.number, "3mf");
  return (
    <Pop opener={opener} className="text-button" listClass="have" label="Have it printed" hint="Afterlight Engineering prints it and sends it to you" onOpen={() => { setSaved(""); onOpen(); }} stays button={<><Sun /> Have it printed</>}>
      {(close) => wait ?? (saved ? (
        <>
          <h3>Your file is saved</h3>
          <p>Attach <b>{saved}</b> on the page that just opened. Your browser says where it put the file, usually in Downloads.</p>
          <div>
            <a className="link" href={page} target="_blank" rel="noopener noreferrer">Open the page again</a>
            <button type="button" className="strong" onClick={close}>Done</button>
          </div>
        </>
      ) : (
        <>
          <h3>Afterlight Engineering prints it and sends it to you</h3>
          <p>Your file is saved and our website opens. Attach it there, and we email you a price. Nothing is made before you agree.</p>
          <div>
            <a className="strong" href={page} target="_blank" rel="noopener noreferrer" onClick={() => { save(address, file); setSaved(file); }}>Continue <Sign name="out" size="small" /></a>
          </div>
          <IconButton icon="close" label="Close" onClick={close} />
        </>
      ))}
    </Pop>
  );
}
