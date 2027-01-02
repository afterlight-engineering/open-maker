import { useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { api } from "../api/client";
import type { Health } from "../api/types";
import { FilamentBrandPreference } from "../filaments/FilamentBrand";
import { IconButton, Sun } from "../components/Icon";
import { useEscape } from "../lib/keyboard";
import { wholeUndo } from "../lib/wholeUndo";
import { said } from "../state";
import { Programs } from "../installs/Programs";
import { LookSettings } from "../themes/LookSettings";
import { FolderChoice } from "./FolderChoice";
import { Notices } from "./notices";
import { CODE, ON_X, onWebsite, PARTS, partsOf, type Section, SHOP } from "./places";
import { Updates } from "./Updates";
import { onTheWeb, WITH } from "./words";
import { below } from "../lib/below";
import { isHosted } from "../lib/hosted";
import { WhereTheyAre } from "./Hosted";

const NAMES = Object.fromEntries(PARTS.flat()) as Record<Section, string>;
/** So long it takes to go (shell.css). */
const GOES = 80;

interface SettingsProps {
  health: Health;
  section: Section;
  onSection: (section: Section) => void;
  /** Choosing the AI: what stands under "Your AI". */
  ai: ReactNode;
  /** Choosing the printer, in "My workshop". */
  printer?: ReactNode;
  onChanged: () => void;
  /** The designs are kept in another folder now. */
  onFolder: (stayed: boolean) => void;
  onClose: () => void;
}

/** A sheet over the window, with a list of its own. Behind it everything goes on. */
export function Settings({ health, section, onSection, ai, printer, onChanged, onFolder, onClose }: SettingsProps) {
  const sheet = useRef<HTMLDivElement>(null);
  const hosted = health.hosted === true;
  const all = partsOf(hosted);
  const name = all.flat().find(([id]) => id === section)?.[1] ?? "";
  const [going, setGoing] = useState(false);
  const close = () => {
    if (going) return;
    if (!moves()) return onClose();
    setGoing(true);
    window.setTimeout(onClose, GOES);
  };
  useEscape(close);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    sheet.current?.focus();
    return () => before?.focus?.();
  }, []);
  const parts: Record<Section, () => ReactNode> = {
    ai: () => ai,
    workshop: () => <>{printer}{!hosted && health.filaments ? <FilamentBrandPreference /> : null}<Knows text={health.knows} most={health.knows_chars} onChanged={onChanged} /></>,
    programs: () => <Programs onChanged={onChanged} />,
    designs: () => <Kept folder={health.designs_folder} onChanged={onFolder} />,
    look: () => <LookSettings />,
    notices: () => <Notices />,
    keyboard: () => <Keyboard />,
    updates: () => <Updates health={health} onChanged={onChanged} />,
    leaves: () => (hosted ? <WhereTheyAre account={health.account} ais={health.ais} looks_up={health.looks_up} /> : <Leaves health={health} onPart={onSection} />),
    about: () => <About version={health.version} source={health.source} />,
  };
  return (
    <div className="behind" data-going={going || undefined} onPointerDown={(event) => event.target === event.currentTarget && close()}>
      <div className="sheet" role="dialog" aria-modal="true" aria-label="Settings" tabIndex={-1} ref={sheet}>
        <nav aria-label="Parts of the settings">
          <h2>Settings</h2>
          {all.map((group) => (
            <ul key={group[0]?.[0]}>
              {group.map(([id, name]) => (
                <li key={id}><button type="button" aria-current={id === section ? "page" : undefined} onClick={() => onSection(id)}><span>{name}</span> {id === "updates" && health.update.version ? <Sun /> : null}</button></li>
              ))}
            </ul>
          ))}
        </nav>
        <section className="place settings" aria-label={name} key={section}>
          <div className="top"><h1>{name}</h1><IconButton icon="close" label="Close" onClick={close} /></div>
          <div className="scroll">{parts[section]()}</div>
        </section>
      </div>
    </div>
  );
}

const moves = () => typeof window.matchMedia === "function" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** It is saved when one leaves the field, however one does that. */
function Knows({ text, most, onChanged }: { text: string; most: number; onChanged: () => void }) {
  const [typed, setTyped] = useState(text);
  const [says, setSays] = useState<{ wrong?: string; done?: boolean }>({});
  const now = useRef({ typed, kept: text, onChanged });
  useEffect(() => {
    now.current = { ...now.current, typed, onChanged };
  }, [typed, onChanged]);
  const save = () => {
    const { typed, kept, onChanged } = now.current;
    if (typed.trim() === kept.trim()) return;
    now.current.kept = typed;
    api.know(typed).then(
      () => { setSays({ done: true }); onChanged(); },
      (error: unknown) => { now.current.kept = kept; setSays({ wrong: said(error) }); },
    );
  };
  const last = useRef(save);
  useEffect(() => () => last.current(), []);
  return (
    <section>
      <h3><label htmlFor="knows">What my AI should always know</label></h3>
      <textarea ref={wholeUndo} id="knows" rows={7} maxLength={most} value={typed} placeholder="I print in PETG. Round all edges. Holes for M3 screws." onChange={(event) => { setTyped(event.target.value); setSays({}); }} onBlur={save} />
      <p className="hint" role="status">{says.done ? "Saved. Your AI knows it from your next message on." : isHosted() ? "It goes to the AI with every message." : "It goes to your AI with every message. It is a plain file beside your designs, “For my AI.txt”."}</p>
      {says.wrong ? <p className="red" role="alert">{says.wrong}</p> : null}
    </section>
  );
}

/** Only to read. The first two stand in Window.tsx, Undo and Redo in App.tsx, the others in Box.tsx. */
const KEYS: [string[], string][] = [
  [[WITH, "B"], "Show the list, or fold it away"],
  [[WITH, ","], "Settings"],
  [[WITH, "U"], "Add files or photos"],
  [[WITH, "Z"], "Undo"],
  [["Shift", WITH, "Z"], "Redo"],
  [["Enter"], "Send what you wrote"],
  [["Shift", "Enter"], "A new line in it"],
  [["Esc"], "Close what is open on top"],
];

function Keyboard() {
  return <dl className="keys">{KEYS.map(([keys, does]) => <div key={does}><dt>{does}</dt><dd>{keys.map((key) => <kbd key={key}>{key}</kbd>)}</dd></div>)}</dl>;
}

function Kept(folder: ComponentProps<typeof FolderChoice>) {
  return (
    <>
      <p className="lead">They belong to you: the program, the shape as an STL file, and what you and your AI said. Copy the folder to keep a copy, and delete a design by deleting its folder.</p>
      <FolderChoice {...folder} />
    </>
  );
}

/** Every case in which something goes out. If the server gets a new one, it belongs here. */
function Leaves({ health: { ais, account, knows, printer, own_printers = {}, update, examples_on, looks_up }, onPart }: { health: Health; onPart: (section: Section) => void }) {
  const ai = ais.find(({ chosen }) => chosen);
  const signedIn = account !== undefined; // to Open Maker
  const to = (section: Section) => <button type="button" className="link" onClick={() => onPart(section)}>{NAMES[section]}</button>;
  return (
    <>
      <p className="lead">{signedIn ? "You’re signed in to Open Maker, which counts your credits. Nothing else counts what you do." : "We don’t count what you do, and you need no account."}</p>
      <div className="rows">
        <p><b>To your AI</b><small>What you write, the files and pictures you add, what it reads in a folder that you added, and the design it works on: its program, pictures of it, and what was said before. In a folder it reads only what it needs, never what is hidden or looks like a key or a password, and the chat shows each file. {knows ? <>Also what it should always know: {to("workshop")}. </> : null}{printer || Object.keys(own_printers).length ? "Also which printer you chose, and how large it prints. " : null}{ai?.included && ai.state === "signed_out" ? <>There is none yet, so nothing goes anywhere. You can choose one: {to("ai")}</> : ai ? <>At the moment that is <b>{ai.name}</b>. {ai.included ? <>It works on our server, which hands them on to the maker of the model that answers. <a className="link" href={onWebsite(account, "/privacy")} target="_blank" rel="noopener noreferrer">Privacy</a>. </> : "How it treats them is between you and it. "}You can change it: {to("ai")}</> : "There is none yet, so nothing goes anywhere."}</small></p>
        <p><b>To the web, through your AI</b><small>{onTheWeb(ais, looks_up)} The switch is here: {to("ai")}</small></p>
        <p><b>To GitHub</b><small>{!update.possible ? "This copy doesn’t look for new versions by itself." : update.on ? "When this page opens, and every six hours while it is open, our list of versions is fetched from there and compared here, so nobody learns which one you have. A new version is fetched from there too, about 3 MB." : "It isn’t asked for new versions: you switched that off."} A plugin or a slicer is fetched from there when you press its button. An AI comes from its own makers.</small></p>
        <p><b>To Afterlight Engineering</b><small>{examples_on ? "Our own designs come from our website: at the first start, and once a day for new ones. It sees your internet address then, as every website does, and nothing else about you." : "Our own designs came from our website at the first start. It isn’t asked for new ones: you switched that off."} “Shop” and “Order a print” open our website, and your design goes there only if you attach its file.{signedIn ? " Open Maker knows your account, your plan and your credits." : null}</small></p>
      </div>
      <p className="lead">A plugin whose programs you allowed can reach the internet by itself.</p>
    </>
  );
}

function About({ version, source }: { version: string; source: string }) {
  const [licences, setLicences] = useState("");
  const read = () => {
    if (licences) return;
    fetch(below("/licences.txt")).then((answer) => (answer.ok ? answer.text() : Promise.reject())).then(setLicences, () => setLicences(isHosted() ? "They could not be read. Try it again in a moment." : "They could not be read. They are in the file THIRD_PARTY.md, beside the program."));
  };
  return (
    <>
      <p className="lead">Open Maker is made by Afterlight Engineering in Bengaluru, India. We make personalised products, from home decor to mini robots. Our AI designs them and we 3D print them ourselves.</p>
      <p className="links">
        <a href={SHOP} target="_blank" rel="noopener noreferrer">afterlight.engineering</a>
        <a href={CODE} target="_blank" rel="noopener noreferrer">Open Maker on GitHub</a>
        <a href={source} target="_blank" rel="noopener noreferrer">Source code of this version</a>
        <a href={ON_X} target="_blank" rel="noopener noreferrer">@openmakerapp on X</a>
      </p>
      <p><small>Open Maker {version} beta. Copyright 2026 Opus Aether Private Limited, trading as Afterlight Engineering, and the people who contributed to it. Open source: you may change it and pass it on, under the <a href={`${CODE}/blob/main/LICENSE`} target="_blank" rel="noopener noreferrer">GNU AGPL, version 3</a>. It comes without any warranty. What you design with it is yours, and <a href={`${CODE}/blob/main/PERMISSIONS.md`} target="_blank" rel="noopener noreferrer">you may sell it</a>.</small></p>
      <details onToggle={(event) => event.currentTarget.open && read()}>
        <summary>What it is made of, and those licences</summary>
        <pre className="licences" tabIndex={0}>{licences || "Reading them"}</pre>
      </details>
    </>
  );
}
