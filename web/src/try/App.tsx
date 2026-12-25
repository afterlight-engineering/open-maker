import { useEffect, useMemo, useState, useSyncExternalStore, type CSSProperties, type ReactNode } from "react";
import type { BuiltRevision, Design, Filament, Version } from "../api/types";
import { keys } from "../bring/context";
import { Icon, IconButton, OpenMaker } from "../components/Icon";
import { digits, SizeSlider } from "../components/SizeSlider";
import { Colour } from "../filaments/Colour";
import { useColours } from "../filaments/useColours";
import { COLOURS } from "../lib/colours";
import { useStepKeys } from "../lib/keyboard";
import { size } from "../lib/sizes";
import { measures, unitOf } from "../lib/words";
import { goAway, onTrouble, useBent, useChanges, useSeen, useSizes } from "../live/live";
import { Beta } from "../shell/signs";
import { asOne, piecesOf } from "../tryit/pieces";
import { Stage } from "../viewer/Stage";
import { api, nearest, said, trials, type Trial } from "./client";
import { stl } from "./shape";
import { Start } from "./Start";

const NO_FACINGS = {};
const nothing = () => undefined;
/** With less than this across, what one sets stands under the design (try.css has the same). */
const NARROW = 760;

const listen = (tell: () => void) => {
  window.addEventListener("hashchange", tell);
  window.addEventListener("resize", tell);
  return () => {
    window.removeEventListener("hashchange", tell);
    window.removeEventListener("resize", tell);
  };
};

/** The window of the app without a server behind it. Which design is open stands in the address, so the browser's own Back leads to the shelf. */
export function App() {
  const open = useSyncExternalStore(listen, () => window.location.hash.slice(1));
  const [ours, setOurs] = useState<Trial[]>([]);
  const [version, setVersion] = useState<Version | null>(null);
  const [trouble, setTrouble] = useState("");
  const one = ours.find(({ name }) => name === open);
  useEffect(() => {
    trials().then(setOurs, (error: unknown) => setTrouble(said(error)));
    onTrouble((error) => setTrouble(said(error)));
  }, []);
  useEffect(() => {
    if (!one) return;
    let here = true;
    api.open(one.name).then((found) => here && setVersion(found), (error: unknown) => here && setTrouble(said(error)));
    return () => {
      here = false;
      setTrouble("");
    };
  }, [one]);
  if (one) return <Opened key={one.name} one={one} version={version?.design === one.name ? version : null} trouble={trouble} onClear={() => setTrouble("")} />;
  return (
    <Frame bar={<Beta />}>
      <main className="maker frame"><Start trials={ours} trouble={trouble} onOpen={(name) => (window.location.hash = name)} /></main>
    </Frame>
  );
}

function Frame({ bar, design = false, children }: { bar: ReactNode; design?: boolean; children: ReactNode }) {
  return (
    <div className="window" data-design={design || undefined}>
      <header className="strip">
        <button type="button" className="text-button brand" data-hint="All designs" onClick={() => (window.location.hash = "")}><OpenMaker /> <b>Open Maker</b></button>
        {bar}
      </header>
      <div className="room">{children}</div>
    </div>
  );
}

const plain = (name: string, hex: string): Filament => ({ id: "", maker: "", line: "", name, hexes: [hex], finish: "", material: "" });

/** One design, what one sets for it at the left, and the file of what one sees. */
function Opened({ one, version, trouble, onClear }: { one: Trial; version: Version | null; trouble: string; onClear: () => void }) {
  const [design, setDesign] = useState<Design>(() => ({ id: one.name, title: one.title, made_at: "", shown: 1, versions: [], filament: plain(one.colour, COLOURS.find(([, name]) => name === one.colour)?.[0] ?? COLOURS[0]![0]) }));
  const [folded, setFolded] = useState(false);
  const width = useSyncExternalStore(listen, () => window.innerWidth);
  const built = useMemo<BuiltRevision | null>(() => (version ? { kind: version.design, revision: `${version.design}/${version.number}`, mesh: version.mesh, of: version } : null), [version]);
  const colour = useColours(design, null, version?.mesh.parts);
  const changes = useChanges(version);
  const seen = useSeen(built);
  const { bent } = useBent(version);
  useStepKeys(changes.undo, changes.redo, true);

  const [gap, air] = [size("--gap"), size("--x24")];
  const beside = !folded && width >= NARROW;
  const room = { left: beside ? Math.max(size("--side"), size("--adjust-least")) + 2 * gap : 0, right: 0, top: size("--bar") + air, bottom: size("--tool") + 2 * air };
  const paint = (filament: Filament, part?: string) => setDesign((now) => (part ? { ...now, dressed: { ...now.dressed, [part]: filament } } : { ...now, filament, dressed: {} }));
  const colours = { rests: false, filaments: false, onPicking: nothing };
  const reset = changes.unsaved ? <span className="unsaved"><button type="button" className="done" data-hint="Back to how it began" onClick={changes.reset}>Reset</button></span> : null;
  const save = () => {
    const mesh = asOne(piecesOf(seen!.mesh, (seen!.mesh.parts ?? []).map(({ name, bends }) => (bends ? (bent[name] ?? bends.at) : 0))));
    const address = URL.createObjectURL(new Blob([stl(mesh)], { type: "model/stl" }));
    Object.assign(document.createElement("a"), { href: address, download: `${one.title.replace(/[^A-Za-z0-9]+/g, "-")}.stl` }).click();
    window.setTimeout(() => URL.revokeObjectURL(address), 1000);
  };
  return (
    <Frame
      design
      bar={
        <>
          <i className="slash">/</i>
          <h1 className="title">{one.title}</h1>
          <i className="space" />
          <IconButton icon="undo" label="Undo" data-more="Takes back your last step" data-hotkey={keys("Z")} disabled={!changes.undo} onClick={changes.undo} />
          <IconButton icon="redo" label="Redo" data-more="Puts it there again" data-hotkey={keys("Z", true)} disabled={!changes.redo} onClick={changes.redo} />
          <div className="group"><button type="button" className="text-button" data-hint="A file for your slicer, of what you see" disabled={!seen} onClick={save}><Icon name="save" /> Download STL</button></div>
        </>
      }
    >
      <main className="maker" data-folded={folded || undefined}>
        <div className="view">
          <Stage built={built} version={version?.number ?? null} colour={colour} room={room} dimmed={false} area={null} onArea={undefined} facings={NO_FACINGS} rests={false} seen={seen} unsaved={folded ? reset : null} colouring={(part) => <Colour {...colours} part={part} filament={undefined} hex={(colour.parts?.[part] ?? colour).hexes[0]!} onPaint={(to) => paint(to, part)} />} onAsk={nothing} forSteps={{ title: one.title, filament: (part) => design.dressed?.[part] ?? design.filament, onAsk: nothing }} />
          <div className="told" style={{ left: room.left }} aria-live="polite">
            {trouble ? <p className="card news red">{trouble} <IconButton icon="close" label="Close" onClick={onClear} /></p> : null}
          </div>
        </div>
        <div className="over">
          {!version ? null : folded ? <button type="button" className="card pill left" onClick={() => setFolded(false)}><Icon name="adjust" /> Adjust</button> : (
            <section className="card adjust" aria-label="Adjust">
              <div className="head"><b>Adjust</b><i className="space" />{reset}<IconButton icon="unfold" label="Fold Adjust away" onClick={() => setFolded(true)} /></div>
              <Sizes one={one} version={version}>
                <Colour {...colours} filament={undefined} hex={colour.hexes[0]!} paintsAll={colour.parts !== undefined} onPaint={(to) => paint(to)} />
              </Sizes>
            </section>
          )}
        </div>
      </main>
    </Frame>
  );
}

/** Each slider stops only where a shape was drawn. */
function Sizes({ one, version, children }: { one: Trial; version: Version; children: ReactNode }) {
  const held = useSizes(version);
  const to = (name: string, value: number) => nearest(one, held.sizes, name, value);
  return (
    <div className="body" onPointerLeave={goAway}>
      <div className="sizes" style={{ "--digits": digits(Object.values(one.sizes)) } as CSSProperties}>
        {Object.entries(one.sizes).map(([name, size]) => (
          <div key={name} className="one-size" {...held.near(name)}>
            <SizeSlider label={size.label} unit={unitOf(size.label)} size={size} value={held.sizes[name]!} onMove={(value) => held.move(name, to(name, value))} onDone={(value) => held.done(name, to(name, value))} />
          </div>
        ))}
      </div>
      {children}
      <p className="whole blue">{measures(held.size_mm)}</p>
    </div>
  );
}
