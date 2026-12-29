import { useEffect, useMemo, useRef, useState, type ComponentProps, type CSSProperties, type ReactNode, type RefObject } from "react";
import { flushSync } from "react-dom";
import { Group, Panel, Separator, type PanelImperativeHandle } from "react-resizable-panels";
import { api } from "./api/client";
import type { AreaSelection, BuiltRevision } from "./api/types";
import { announce, doingOf } from "./atwork/doing";
import { Words } from "./atwork/Words";
import { AroundTheBox, Bring, commandsOf, Help, useBrought } from "./bring";
import { Adjust } from "./components/Adjust";
import { usable } from "./components/PickAI";
import { Colour } from "./filaments/Colour";
import { useColours } from "./filaments/useColours";
import { useFolders } from "./explorer/useFolders";
import { FIRST, nameOf, same, type Where } from "./explorer/where";
import { Chat } from "./components/Chat";
import { Icon, IconButton } from "./components/Icon";
import { hasAddresses, inTheAddress } from "./lib/address";
import { useMe } from "./lib/me";
import { Pop } from "./components/Pop";
import { Printed } from "./components/Printed";
import { saveFile, SaveStep, saveStep } from "./components/SaveStep";
import { Program } from "./components/Program";
import { Sheet } from "./components/Sheet";
import { Start } from "./components/Start";
import { Stays } from "./components/Stays";
import { YourAI } from "./components/YourAI";
import { keys } from "./bring/context";
import { useOlder } from "./lib/awake";
import { useStepKeys } from "./lib/keyboard";
import { NO_TRAIL, walk } from "./lib/trail";
import { size } from "./lib/sizes";
import { giveBack } from "./lib/typed";
import { HALF, highOf, MOST, roomInSmall, shareOf, useKeyboard, useSmall, useTall } from "./lib/small";
import { useFollow, useWidths } from "./lib/widths";
import { ago, ideasIn } from "./lib/words";
import { useChanges, useSeen } from "./live/live";
import { Unsaved } from "./live/Unsaved";
import { roomToPick, SaveParts } from "./parts";
import { DesignPrinter, MyPrinter } from "./printers/MyPrinter";
import { Sign } from "./shell/signs";
import { CommunityPage, DesignsPage, FolderGone, IncludedAI, PluginsPage, DesignMenu, Settings, Sidebar, Window, useActions, useDesigns, useNotices, useRelaunch, useShell, type Place, type Section } from "./shell";
import { said, useMaker } from "./state";
import { useOutside } from "./outside";
import { useFolding } from "./lib/folding";
import { useInUse } from "./inuse/useInUse";
import { Stage } from "./viewer/Stage";
import type { Room } from "./viewer/View";
import { useWaits } from "./waits";
import { Without3D } from "./Without3D";
import { below } from "./lib/below";

type Open = "program" | "help" | null;
/** With less than this across, Adjust and the chat stand over the design. */
const COLUMNS = 1100;
/** On a phone the chat lies over the 3D view. In the gap that is left nothing is told or moved. */
const NARROW = 180;
/** With less than this, Adjust begins folded: the design needs the room more. */
const ROOMY = 1360;
/** With less than this, the chat begins folded as well. */
const HARDLY = 760;
const NO_FACINGS = {};
/** On a phone nothing is open then, and in a wider window what there is room for. */
const AWAY = { adjust: null, chat: null };

export function App() {
  const maker = useMaker();
  const { now } = maker;
  const { design, version, health, talk } = now;
  const [panel, setPanel] = useState<Open>(null);
  const [place, setPlace] = useState<Place>("make");
  const [part, setPart] = useState<Section | null>(null); // of the settings, while they are open
  const small = useSmall();
  const phone = small === "below";
  const keyboard = useKeyboard(small);
  const [share, setShare] = useState(HALF); // of the sheet
  const [reads, setReads] = useState<number | null>(null); // the same while somebody reads the last answer
  const [tall, staysRef] = useTall(); // what stays below while the sheet is away
  const [folded, setFolded] = useFolding({ design: design?.id ?? null, version, working: now.working, asks: now.permission !== null }, small !== null, phone && !talk.at(-1)?.trouble);
  const [picking, setPicking] = useState(false);
  const [spot, setSpot] = useState<AreaSelection | null>(null);
  /** "Will it print?" is open. It goes up each time somebody types the command, so that it comes into view again. */
  const [checking, setChecking] = useState(0);

  /** From the first word on it is a design, before anything is drawn or even saved: so nothing jumps when the answer comes. */
  const making = design !== null || talk.length > 0 || now.drawing;
  const shell = useShell(place === "make" && making);
  const { all, designs, deleted, wrong, onAll } = useDesigns(design, now.working, health?.designs.there ? health.designs_folder : ""); // read again when its drive is back
  const folders = useFolders(all);
  const [into, setInto] = useState<Where | null>(null); // the folder for the next new design, when it isn't the first one
  const brought = useBrought(health?.takes, design?.id ?? null);
  const files = useRef<HTMLInputElement>(null);
  const colour = useColours(design, designs, version?.mesh.parts);
  const ai = health?.ais.find((one) => one.chosen) ?? null;
  const built = useMemo<BuiltRevision | null>(() => (version ? { kind: version.design, revision: `${version.design}/${version.number}`, mesh: version.mesh, of: version } : null), [version]);
  const changes = useChanges(version);
  const seen = useSeen(built);
  const here = spot && spot.revision === seen?.revision ? spot : null; // a spot belongs to the shape it was drawn on
  const [trail, setTrail] = useState(NO_TRAIL);
  const walked = design && version ? walk(trail, design.id, design.versions.map((one) => one.number), version.number) : trail;
  if (walked !== trail) setTrail(walked);
  const [before, after] = [walked.seen[walked.at - 1], walked.seen[walked.at + 1]];
  // First along what was done by hand, and then along the versions.
  const resting = !now.working && !now.drawing && !now.settling;
  const undo = resting ? (changes.undo ?? (before === undefined ? undefined : () => void maker.show(before))) : undefined;
  const redo = resting ? (changes.redo ?? (after === undefined ? undefined : () => void maker.show(after))) : undefined;
  const checks = now.checks && version && now.checks.design === version.design && now.checks.number === version.number ? now.checks.rows : null;
  const width = useWidth();
  const older = useOlder();
  // It was open while Open Maker became a newer one over there. As soon as nothing goes on here, it comes anew. What stands in the fields comes back.
  useEffect(() => {
    if (older && !now.working && !now.drawing && !now.settling) window.location.reload();
  }, [older, now.working, now.drawing, now.settling]);
  const columns = width >= COLUMNS;
  const adjust = version !== null && !(folded.adjust ?? width < ROOMY);
  const chat = !(folded.chat ?? (small !== null || width < HARDLY)) && !(small && adjust);
  const { widths, onLayoutChanged } = useWidths("open-maker.columns", { adjust: size("--side"), chat: size("--chat") });
  const [adjustPanel, chatPanel] = [useRef<PanelImperativeHandle>(null), useRef<PanelImperativeHandle>(null)];
  const adjustWidth = Math.max(columns ? widths.adjust : size("--side"), size("--adjust-least")); // also when it was drawn narrower by an older Open Maker
  useFollow(adjustPanel, adjustWidth);
  useFollow(chatPanel, widths.chat);
  // The 3D view fills the whole window, and everything else floats on it. The design is moved to where it can be seen.
  const [beside, across] = [adjustWidth, columns ? widths.chat : size("--chat")];
  const [gap, air] = [size("--gap"), size("--x24")];
  const briefly = roomToPick(picking, width);
  // On a phone a question of the AI has all the room, and the chat opens for it. Whoever puts it away has the design again.
  const asks = small !== null && !now.working && (talk.at(-1)?.questions?.length ?? 0) > 0;
  const [asked, setAsked] = useState(false);
  if (asked !== asks) {
    setAsked(asks);
    if (asks) setFolded({ adjust: true, chat: false });
  }
  // The same for a permission. After that the sheet is away again, and the AI goes on.
  const may = phone && now.permission !== null;
  const [wanted, setWanted] = useState(false);
  if (wanted !== may) {
    setWanted(may);
    setFolded(may ? { adjust: true, chat: false } : AWAY);
  }
  const high = highOf(reads ?? share, keyboard, asks && chat);
  const away = phone && making && !adjust && !chat;
  const room: Room = small ? roomInSmall(small, adjust || chat, high, keyboard, tall) : { briefly, left: (adjust ? beside + 2 * gap : 0) + briefly, right: chat ? across + 2 * gap : 0, top: size("--bar") + air, bottom: size("--tool") + 2 * air };

  const settings = (section?: Section) => {
    void maker.refresh();
    setPart((is) => section ?? is ?? "ai");
  };
  const sheet = (which: "adjust" | "chat" | null, read = false) => {
    setReads(read ? Math.max(share, MOST) : null);
    setFolded({ adjust: which !== "adjust", chat: which !== "chat" });
  };
  const send = async (message: string) => {
    setFolded((is) => (phone && health?.left?.share !== 0 ? AWAY : { ...is, chat: false })); // the box says when nothing is left
    setSpot(null);
    const cards = brought.take();
    brought.lend(cards);
    const sent = await maker.send(message, here, cards, into);
    if (!sent) brought.giveBack(cards);
    if (!sent && design && phone) sheet("chat"); // there the words are again
    if (!sent && !design) giveBack("box:start", message); // the start page went when it was sent, and comes back without its words
    return sent;
  };
  // What somebody typed before they signed in goes by itself, as if they had sent it here. If they are at something else already, it waits in the box.
  const first = useRef(() => undefined as void);
  useEffect(() => {
    first.current = () => {
      const words = maker.typed();
      if (words && making && !now.expects) giveBack("box:start", words);
      else if (words) void send(words);
    };
  });
  useEffect(() => {
    if (now.typed) first.current();
  }, [now.typed]);
  const begin = (where: Where | null = null) => {
    maker.begin();
    setInto(where && !same(where, FIRST) ? where : null);
    setPart(null); // the app has a menu for this, also while the settings are open
    setPanel(null);
    setPlace("make");
  };
  const open = (one: string) => {
    setPart(null); // a notice can be pressed while the settings are open
    setPlace("make");
    if (one !== design?.id) void maker.open(one);
  };
  const back = () => setPlace("make");
  // The browser's own buttons for back and forth.
  const moved = useRef(() => undefined as void);
  useEffect(() => {
    moved.current = () => { const to = inTheAddress(); if (to) open(to); else begin(); };
  });
  useEffect(() => {
    if (!hasAddresses()) return;
    const hears = () => moved.current();
    window.addEventListener("popstate", hears);
    return () => window.removeEventListener("popstate", hears);
  }, []);
  const { does, line, hush } = useActions({ open: design?.id ?? null, onAll, onOpen: open, onGone: () => { maker.begin(); setPanel(null); }, onRename: maker.rename, onSave: maker.save });
  const listed = designs?.find((one) => one.id === design?.id);
  const named = useRef<HTMLInputElement>(null);
  const versions = useRef<HTMLButtonElement>(null); // on a phone the menu presses it
  const me = useMe();
  useNotices(designs, open);
  const folder = (stayed: boolean) => {
    if (stayed) maker.begin(); // the open one is still in the old folder
    void maker.refresh();
  };
  const gone = health ? !health.designs.there : false;
  const waits = useWaits({ now, ready: usable(ai), brought, designs, onOpen: open, onSend: (text, cards) => maker.send(text, null, cards), onBehind: maker.catchUp });
  const busy = now.working || now.drawing || waits.going || Boolean(designs?.some((one) => one.busy));
  const relaunches = useRelaunch(health, busy, () => void maker.refresh());
  const outside = useOutside({
    open: place === "make" && part === null ? (design?.id ?? null) : null, // else something else is on the screen
    middle: (now.working && !now.visitor) || now.drawing || now.settling || changes.unsaved || brought.waiting.length > 0 || part !== null || panel !== null,
    unsaved: changes.unsaved,
    onChanged: (those) => {
      void api.designs().then(onAll, () => undefined);
      if (design && those.includes(design.id)) void maker.follow(design.id).catch(() => undefined);
    },
    onOpen: async (one) => {
      setPart(null);
      setPlace("make");
      return (await maker.open(one)) !== null;
    },
  });
  useStepKeys(undo, redo, place === "make" && part === null && panel === null);
  const open3d = place === "make" && making && width - room.left - room.right > NARROW;
  useEffect(() => announce(doingOf(now), open3d), [now, open3d]);
  const example = (name: string) => {
    back();
    void maker.example(name, into);
  };

  /** A file of what is on the screen. */
  const take = async (ending: string) => {
    const made = await maker.save();
    if (made) saveFile(below(`/api/designs/${made.design}/${made.number}${ending}`));
  };
  /** A row for a file. While something is unsaved it is no link: that would lead to the old sizes. */
  const file = (close: () => void) => (ending: string, says: ReactNode) =>
    changes.unsaved ? <button key={ending} type="button" onClick={() => { close(); void take(ending); }}>{says}</button> : <a key={ending} href={below(`/api/designs/${version!.design}/${version!.number}${ending}`)} onClick={close}>{says}</a>;
  const save = async (kind: "3mf" | "stl" | "step") => {
    if (kind !== "step") return take(`.${kind}`);
    const version = await maker.save();
    if (!version) return;
    brought.say("Making the STEP file, a few seconds.");
    await saveStep(version.design, version.number).catch((error: unknown) => maker.tell(said(error)));
    brought.say("");
  };
  /** What opens there measures by itself, and what it measures is what one sees. */
  const check = async (open: number) => {
    if (open && !(await maker.save())) return;
    setFolded((is) => ({ ...is, adjust: false }));
    setChecking(open);
  };
  const unsaved = changes.unsaved ? <Unsaved changes={changes} saving={now.settling} onSave={() => void maker.save()} /> : null;
  /** In the card for printing, until its file is that of what is on the screen. Then there is nothing to say. */
  const wait = changes.unsaved ? <p role="status">{now.settling ? "Saving what you changed" : "This can’t be saved as it is. Change it, or press Reset."}</p> : null;
  const commands = commandsOf({
    design: design !== null,
    version: version !== null,
    ours: version?.ours ?? false,
    busy: now.working || now.drawing,
    undo,
    redo,
    check: () => check(checking + 1),
    save: (kind) => void save(kind),
    rename: (title) => void maker.rename(title),
    begin: () => begin(),
    designs: () => setPlace("designs"),
    model: () => settings("ai"),
    plugins: () => setPlace("plugins"),
    settings: () => settings(),
    help: () => setPanel("help"),
  });

  const painting = { rests: now.working || now.drawing, filaments: health?.filaments ?? false };
  const ownPrinter = design ? health?.own_printers?.[design.id] : undefined;
  const colouring = (part: string, onPicking: (open: boolean) => void) => {
    const its = colour.parts?.[part] ?? colour;
    return <Colour {...painting} part={part} filament={design?.dressed?.[part] ?? design?.filament} hex={its.hexes[0]!} onPaint={(one) => void maker.paint(one, part)} onPicking={onPicking} />;
  };
  const onAsk = (message: string) => (usable(ai) ? void send(message) : settings());
  const adjusting = design && version && adjust ? (
    <Adjust
      version={version}
      rests={now.working ? "Your AI is changing it" : now.drawing ? "Drawing a new version" : null}
      colour={<Colour {...painting} filament={design.filament} hex={colour.hexes[0]!} paintsAll={colour.parts !== undefined} onPaint={(one) => void maker.paint(one)} onPicking={setPicking} />}
      checks={checks}
      old={now.checks?.old}
      printer={<DesignPrinter key={design.id} printer={health?.printer ?? null} design={design.id} own={ownPrinter} rests={!resting} onChoose={maker.printer} />}
      checking={checking}
      onChecking={(open) => void check(open ? 1 : 0)}
      saving={now.settling}
      unsaved={unsaved}
      onCheck={() => void maker.check()}
      onFix={onAsk}
      onProgram={() => { maker.clear(); setPanel("program"); }}
      onFold={() => setFolded({ ...folded, adjust: true })}
    />
  ) : null;
  const chatting = chat ? (
    <Chat
      health={health}
      does={maker.ai}
      design={design}
      talk={talk}
      ideas={version ? ideasIn(version.code) : []}
      working={now.working}
      shown={version?.number ?? null}
      permission={now.permission}
      spot={here}
      onSpot={setSpot}
      onSettings={() => settings()}
      onSend={send}
      waits={waits}
      onStop={() => maker.stop()}
      onAnswer={maker.answer}
      onShow={(number) => void maker.show(number)}
      onFold={() => setFolded({ ...folded, chat: true })}
      opening={design === null && now.drawing}
      asks={asks}
      reads={reads !== null}
    />
  ) : null;
  /** In the same press, or an iPhone doesn't bring its keyboard. */
  const write = () => {
    flushSync(() => sheet("chat"));
    document.querySelector<HTMLTextAreaElement>(".chat .box textarea")?.focus();
  };
  /** What the bar has no room for on a phone. */
  const others: ComponentProps<typeof DesignMenu>["more"] = version ? [
    { sign: <Icon name="undo" />, says: "Undo", press: undo },
    { sign: <Icon name="redo" />, says: "Redo", press: redo },
    { sign: <Icon name="picture" />, says: `Version ${version.number}`, press: () => versions.current?.click() },
    { sign: <Icon name="plus" />, says: "New design", press: () => begin() },
    ...(me ? [{ sign: <Sign name="account" />, says: "Account", press: () => window.location.assign(health?.account?.out ?? "/") }] : []),
  ] : undefined;
  const inUse = useInUse(design?.title ?? "", version, colour, room, maker.save, now.scenes);
  const viewing = (
    <div className="view">
      <Without3D>
        <Stage built={built} version={version?.number ?? null} colour={colour} room={room} plate={(ownPrinter ?? health?.printer)?.size} dimmed={now.drawing} area={here} onArea={usable(ai) && !now.working ? setSpot : undefined} facings={health?.facings ?? NO_FACINGS} rests={!resting} seen={seen} unsaved={adjust ? null : unsaved} colouring={colouring} more={inUse.button} onAsk={now.working || now.drawing ? undefined : onAsk} forSteps={{ title: design?.title ?? "", filament: (part) => design?.dressed?.[part] ?? design?.filament, onAsk }} />
        {inUse.scene}
      </Without3D>
      {open3d && !(away && (now.working || talk.at(-1)?.trouble)) ? <Words style={{ left: room.left, right: room.right }} /> : null}
      <div className="told" style={{ left: room.left }} aria-live="polite">
        {now.trouble && panel !== "program" ? <p className="card news red">{now.trouble} <IconButton icon="close" label="Close" onClick={maker.clear} /></p> : null}
      </div>
    </div>
  );

  /** What one takes away of a design: at the right of the bar, and on a phone below the design. */
  const taking = version && design ? (
    <>
      <div className="group">
        <Pop className="text-button" listClass="save-menu" label="Download" hint="Get a file for a printer or another program. The design itself is always saved already" button={<><Icon name="save" /> Download</>}>
          {(close) => {
            const step = <SaveStep key={version.design} version={version} onSave={maker.save} onTrouble={maker.tell} onDone={close} />;
            if (version.mesh.parts?.length) return <SaveParts revision={changes.unsaved ? null : `${version.design}/${version.number}`} parts={version.mesh.parts} file={file(close)}>{step}</SaveParts>;
            return (
              <>
                {FILES.map(([kind, says]) => file(close)(`.${kind}`, <><b>{kind.toUpperCase()}</b> <span>{says}</span></>))}
                {step}
              </>
            );
          }}
        </Pop>
      </div>
      {health?.print_page ? <div className="group"><Printed key={version.design} version={version} title={design.title} page={health.print_page} onOpen={() => void maker.save()} wait={wait} /></div> : null}
    </>
  ) : null;

  const stays = phone ? (
    <Stays
      ref={staysRef}
      health={health}
      does={maker.ai}
      doing={now.working ? doingOf(now) : null}
      last={talk.at(-1)}
      waits={waits}
      field={here ? "What should change here?" : "What should change?"}
      onSettings={() => settings()}
      onChat={() => sheet("chat")}
      onRead={() => sheet("chat", true)}
      onWrite={write}
      onAdjust={() => sheet("adjust")}
      onStop={() => maker.stop()}
    >
      {taking}
    </Stays>
  ) : undefined;

  return (
    <AroundTheBox value={{ brought, commands, designs: designs?.filter((one) => one.id !== design?.id && one.versions > 0 && !one.archived) ?? [], onFiles: () => files.current?.click(), onPlugins: () => setPlace("plugins"), onSwitched: () => void maker.refresh() }}>
    <Window
      shell={shell}
      under={part !== null}
      small={small !== null}
      designOpen={place === "make" && making}
      busy={busy}
      news={relaunches.ready ? "An update is ready" : relaunches.needsApp ? "There is a new app" : undefined}
      onUpdates={() => { settings("updates"); void api.look(true).then(() => maker.refresh(), () => undefined); }}
      onRelaunch={relaunches.go}
      onNew={() => begin()}
      onDesigns={() => { setPart(null); setPlace("designs"); }}
      onSettings={settings}
      bar={making && place === "make" ? (
        <>
          {design ? <Title key={design.id} title={design.title} field={named} onRename={maker.rename} /> : null}
          {listed ? <DesignMenu one={listed} folders={folders} does={does} here onRename={() => { named.current?.focus(); named.current?.select(); }} more={small ? others : undefined} /> : null}
          <i className="space" />
          {version && design ? (
            <>
              <IconButton icon="undo" label="Undo" data-more="Takes back your last step" data-hotkey={keys("Z")} disabled={!undo} onClick={undo} />
              <IconButton icon="redo" label="Redo" data-more="Puts it there again" data-hotkey={keys("Z", true)} disabled={!redo} onClick={redo} />
              <div className="group in-menu">
                <Pop opener={versions} className="text-button" listClass="versions-menu" label={`Version ${version.number}`} hint="All versions" button={<>Version {version.number} <Icon name="down" size="small" /></>}>
                  {(close) => [...design.versions].reverse().map((one) => (
                    <button key={one.number} type="button" aria-current={one.number === version.number} disabled={now.working || now.settling} onClick={() => { close(); void maker.show(one.number); }}>
                      <b>Version {one.number}</b>
                      <span>{one.why}, {ago(one.made_at)}</span>
                    </button>
                  ))}
                </Pop>
              </div>
              {phone ? null : taking}
            </>
          ) : null}
        </>
      ) : null}
      list={<Sidebar shell={shell} place={place} health={health} designs={designs} folders={folders} does={does} open={design?.id ?? null} onNew={() => begin()} onOpen={open} onGo={setPlace} onSettings={settings} relaunches={relaunches} />}
    >
      {place === "designs" && !gone ? <DesignsPage designs={designs} folders={folders} deleted={deleted} does={does} onAll={onAll} onBack={hush} wrong={wrong} open={design?.id ?? null} onNew={begin} onGone={maker.begin} onClose={back} /> : null}
      {place === "plugins" ? <PluginsPage onChanged={() => void maker.refresh()} onClose={back} /> : null}
      {health && gone ? <FolderGone kept={health.designs} onLook={() => void maker.refresh()} onChanged={folder} /> : null}
      {line ?? outside.line}
      {health?.designs.note ? <p className="card news note" role="status">{health.designs.note} <IconButton icon="close" label="Close" onClick={() => void api.noted().then(maker.refresh)} /></p> : null}
      {place === "community" ? <CommunityPage examples={health?.examples ?? []} onExample={example} onClose={back} /> : null}
      <main className={`maker${making ? "" : " frame"}`} data-sheet={(small && making && (adjust || chat)) || undefined} style={phone && making && (!away || tall) ? ({ "--covered": `${away ? tall : high + keyboard}px` } as CSSProperties) : undefined} data-settling={now.settling || undefined} data-asks={(phone && asks && chat) || undefined} inert={place !== "make" || gone}>
        {making ? (
          <>
            {viewing}
            {small ? (
              <div className="over"><Sheet open={adjust ? "adjust" : chat ? "chat" : null} adjust={version !== null} working={now.working} high={high} onOpen={sheet} onHigh={(to) => { const share = asks ? (to < high / 2 ? null : HALF) : shareOf(to, keyboard); if (share) (reads === null ? setShare : setReads)(share); else sheet(null); }} stays={stays}>{adjusting}{chatting}</Sheet></div>
            ) : columns ? (
              <Group orientation="horizontal" className="columns" onLayoutChanged={onLayoutChanged}>
                {adjusting ? <Panel key="adjust" id="adjust" panelRef={adjustPanel} defaultSize={adjustWidth} minSize={size("--adjust-least")} maxSize={size("--side-most")} groupResizeBehavior="preserve-pixel-size"><div className="side left">{adjusting}</div></Panel> : null}
                {adjusting ? <Separator key="adjust-edge" className="edge" aria-label="Width of Adjust" /> : null}
                <Panel key="view" id="view" minSize="34%" />
                {chatting ? <Separator key="chat-edge" className="edge" aria-label="Width of the chat" /> : null}
                {chatting ? <Panel key="chat" id="chat" panelRef={chatPanel} defaultSize={widths.chat} minSize={size("--chat-least")} maxSize={size("--chat-most")} groupResizeBehavior="preserve-pixel-size"><div className="side right">{chatting}</div></Panel> : null}
              </Group>
            ) : (
              <div className="over">{adjusting}{chatting}</div>
            )}
            {version && !adjust && !small ? <button type="button" className="card pill left" onClick={() => setFolded({ ...folded, adjust: false })}><Icon name="adjust" /> Adjust</button> : null}
            {chat || small ? null : <button type="button" className="card pill right" onClick={() => setFolded({ ...folded, chat: false })}>{now.working ? <span className="dots" aria-hidden="true"><i /><i /><i /></span> : <Icon name="talk" />} Chat</button>}
          </>
        ) : (
          <>
            <Start health={health} does={maker.ai} onExample={example} onMore={() => setPlace("community")} onSettings={() => settings()} onSend={send} into={into ? nameOf(into, folders.roots) : null} onInto={() => setInto(null)} />
            {now.trouble ? <div className="told" aria-live="polite"><p className="card news red">{now.trouble} <IconButton icon="close" label="Close" onClick={maker.clear} /></p></div> : null}
          </>
        )}
        {panel === "program" && version ? <Program version={version} busy={now.drawing} trouble={now.trouble} onDraw={maker.program} onClose={() => setPanel(null)} /> : null}
      </main>
      <Bring brought={brought} files={files} onArrived={() => { back(); setFolded((is) => ({ ...is, chat: false })); }} />
      {panel === "help" ? <Help commands={commands} onClose={() => setPanel(null)} /> : null}
    </Window>
    {part && health ? <Settings health={health} section={part} onSection={setPart} ai={health.hosted ? <IncludedAI health={health} does={maker.ai} onChanged={() => void maker.refresh()} /> : <YourAI ais={health.ais} does={maker.ai} />} printer={<MyPrinter printer={health.printer ?? null} onChoose={maker.printer} />} onChanged={() => void maker.refresh()} onFolder={folder} onClose={() => setPart(null)} /> : null}
    </AroundTheBox>
  );
}

const FILES = [["3mf", "With its size in millimetres"], ["stl", "Only the shape, for any program"]] as const;

/** The name can be typed over at any time. It follows what the design becomes, until the person gives it one. */
function Title({ title, field, onRename }: { title: string; field: RefObject<HTMLInputElement | null>; onRename: (title: string) => Promise<unknown> }) {
  const [typed, setTyped] = useState<string | null>(null);
  const says = typed ?? title;
  const leave = (value: string) => {
    if (typed === null) return;
    if (!value.trim() || value.trim() === title) setTyped(null);
    else void onRename(value.trim()).finally(() => setTyped(null));
  };
  const press = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") event.currentTarget.value = title; // as it was
    if (event.key === "Enter" || event.key === "Escape") event.currentTarget.blur();
  };
  return (
    <>
      <i className="slash">/</i>
      <input ref={field} className="title" aria-label="Name of the design" data-hint="Rename" size={Math.max(6, says.length)} maxLength={80} value={says} onChange={(event) => setTyped(event.target.value)} onBlur={(event) => leave(event.currentTarget.value)} onKeyDown={press} />
    </>
  );
}

function useWidth(): number {
  const [width, setWidth] = useState(() => window.innerWidth);
  useEffect(() => {
    const look = () => setWidth(window.innerWidth);
    window.addEventListener("resize", look);
    return () => window.removeEventListener("resize", look);
  }, []);
  return width;
}
