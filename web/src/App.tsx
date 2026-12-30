import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ComponentProps, type CSSProperties, type ReactNode, type RefObject } from "react";
import { flushSync } from "react-dom";
import { Group, Panel, Separator, type PanelImperativeHandle } from "react-resizable-panels";
import { api } from "./api/client";
import type { AreaSelection, BuiltRevision, Filament } from "./api/types";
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
import { useHosted } from "./lib/hosted";
import { askAgain, asksAt, useMe } from "./lib/me";
import { Pop } from "./components/Pop";
import { OnPhone } from "./components/OnPhone";
import { Printed } from "./components/Printed";
import { saveFile, SaveStep, saveStep } from "./components/SaveStep";
import { Program } from "./components/Program";
import { Sheet } from "./components/Sheet";
import { Start } from "./components/Start";
import { Stays } from "./components/Stays";
import { YourAI } from "./components/YourAI";
import { LocalSignIn } from "./components/SignIn";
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
import { SaveParts } from "./parts";
import { DesignPrinter, MyPrinter } from "./printers/MyPrinter";
import { OUR_APP } from "./shell/places";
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
import { lastView, pendingSlice, rememberView } from "./printing/sliceSession";
import { AgentPanel, useAgentReview } from "./printing/AgentReview";
import { PrintPage } from "./printing/PrintPage";
import { SliceCheck } from "./printing/SliceAdvice";
import type { SliceSource } from "./printing/SlicePreview";
import type { PlateOverview } from "./printing/usePlates";
import { SliceDownload, type SliceFile } from "./printing/SliceDownload";
import { SliceNote, type SliceActivity } from "./printing/SliceNote";
import { PrintPath } from "./printing/PrintPath";
import { PrintCard, PrintSidebar } from "./printing/PrintSidebar";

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
  const hosted = useHosted();
  const [place, setPlace] = useState<Place>(() => {
    if (!hosted) {
      try {
        const saved = sessionStorage.getItem("open-maker.place");
        if (saved === "designs" || saved === "print" || saved === "plugins" || saved === "community") return saved;
      } catch { /* Session storage may be disabled. */ }
    }
    return "make";
  });
  useEffect(() => {
    if (hosted) return;
    try { sessionStorage.setItem("open-maker.place", place); } catch { /* Navigation still works. */ }
  }, [hosted, place]);
  const [part, setPart] = useState<Section | null>(null); // of the settings, while they are open
  const small = useSmall();
  const phone = small === "below";
  const keyboard = useKeyboard(small);
  const [share, setShare] = useState(HALF); // of the sheet
  const [reads, setReads] = useState<number | null>(null); // the same while somebody reads the last answer
  const [tall, staysRef] = useTall(); // what stays below while the sheet is away
  const [printRequest, setPrintRequest] = useState<{ revision: string; fix: boolean; sending: boolean } | null>(null);
  const [spot, setSpot] = useState<AreaSelection | null>(null);
  /** Print or the hosted checks are open. Another request brings the checks into view again. */
  const [checking, setChecking] = useState(0);
  const changes = useChanges(version);
  const ownPrinter = design ? health?.own_printers?.[design.id] : undefined;
  const chosenPrinter = ownPrinter ?? health?.printer;
  // Colours and printer changes in Adjust can leave the design version unchanged.
  const printSetup = () => JSON.stringify([design?.title, design?.filament, design?.dressed, chosenPrinter]);
  const agent = useAgentReview(version?.design, version?.number, printSetup(), maker.tell);
  const [folded, setFolded] = useFolding({ design: design?.id ?? null, version, working: now.working, asks: now.permission !== null }, small !== null, phone && !talk.at(-1)?.trouble, printRequest?.fix === true || !!agent.current);
  const printing = !hosted && (checking > 0 || !!agent.current);
  const [savedPreview, setSavedPreview] = useState<string>();
  const [checkSlice, setCheckSlice] = useState(true);
  if (checkSlice && !agent.current && place === "make" && version && health && design) {
    setCheckSlice(false);
    const interrupted = pendingSlice(version.design, version.number);
    const view = lastView(version.design, version.number, printSetup());
    const canOpen = interrupted && interrupted.design === version.design && interrupted.version === version.number && interrupted.reviewKey === printSetup();
    if (!hosted && canOpen && view === "adjust") setSavedPreview(JSON.stringify([version.design, version.number, printSetup()]));
    if (!hosted && (view === "prepare" || view === "settings" || (canOpen && view !== "adjust"))) {
      setChecking(1);
      setFolded((was) => ({ ...was, adjust: false, ...(small ? { chat: true } : {}) }));
    }
  }
  useEffect(() => {
    if (!checkSlice && version && !hosted && !printing) rememberView(version.design, version.number, "adjust");
  }, [checkSlice, version, hosted, printing]);
  const [adjustingPrint, setAdjustingPrint] = useState<string | null>(null);
  const ai = health?.ais.find((one) => one.chosen) ?? null;
  const cli = ai?.id === "codex" || ai?.id === "claude-code" ? ai.id : undefined;
  const [reviewRequest, setReviewRequest] = useState("");
  const reviewId = version ? JSON.stringify([version.design, version.number, printSetup(), ai?.id, ai?.model]) : "";
  // Undo or Redo can change the shape without changing the saved version.
  const reviewing = !!reviewRequest && reviewRequest === reviewId && !printing && !changes.unsaved;
  if (reviewRequest && !reviewing) setReviewRequest("");
  const printRevision = (printing || adjustingPrint || reviewing) && version ? `${version.design}/${version.number}` : null;
  const [lastSlicer, setLastSlicer] = useState<{ design: string; name: string }>();
  const designSlicer = lastSlicer && lastSlicer.design === design?.id ? lastSlicer.name : ownPrinter?.slicer;
  const [preview, setPreview] = useState<{ revision: string; source: SliceSource } | null>(null);
  const activePreview = agent.current ? agent.source : preview?.revision === printRevision ? preview.source : undefined;
  const sliced = printing && printRevision && !now.working && !now.drawing ? activePreview : undefined;
  const onPreview = (source: SliceSource | null) => setPreview(source && printRevision ? { revision: printRevision, source } : null);
  const [lastPrintRevision, setLastPrintRevision] = useState<string | null>(null);
  if (adjustingPrint && (printing || lastPrintRevision !== printRevision || adjustingPrint !== printSetup())) setAdjustingPrint(null);
  if (lastPrintRevision !== printRevision) {
    setLastPrintRevision(printRevision);
    if (preview && preview.revision !== printRevision) setPreview(null);
  }
  const fixing = printRequest?.fix === true && (printRequest.sending || now.working);
  const otherDesign = lastPrintRevision !== null && !lastPrintRevision.startsWith(`${version?.design}/`);
  const chatRedrew = printRequest && !printRequest.fix && (doingOf(now).doing === "drawing" || printRequest.revision !== printRevision);
  if (printing && (otherDesign || chatRedrew || changes.unsaved)) {
    if (agent.current) agent.close();
    setChecking(0);
    setFolded((is) => ({ ...is, adjust: false, ...(small ? { chat: true } : {}) }));
  }
  if (printRequest && !printRequest.sending && !now.working) setPrintRequest(null);
  const [printerChanges, setPrinterChanges] = useState(now.printerChanges);
  const [setupChanges, setSetupChanges] = useState(now.setupChanges);
  if (printerChanges !== now.printerChanges || setupChanges !== now.setupChanges) {
    if (printerChanges !== now.printerChanges) setLastSlicer(undefined);
    setSetupChanges(now.setupChanges);
    if (agent.current) agent.close();
    setPrinterChanges(now.printerChanges);
    setPreview(null);
    if (version && !hosted) {
      setChecking(1);
      setFolded((is) => ({ ...is, adjust: false, ...(small ? { chat: true } : {}) }));
    }
  }

  /** From the first word on it is a design, before anything is drawn or even saved: so nothing jumps when the answer comes. */
  const making = design !== null || talk.length > 0 || now.drawing;
  const shell = useShell(place === "make" && making);
  const { all, designs, deleted, wrong, onAll } = useDesigns(design, now.working, health?.designs.there ? health.designs_folder : ""); // read again when its drive is back
  const folders = useFolders(all);
  const [into, setInto] = useState<Where | null>(null); // the folder for the next new design, when it isn't the first one
  const brought = useBrought(health?.takes, design?.id ?? null);
  const files = useRef<HTMLInputElement>(null);
  const colour = useColours(design, designs, version?.mesh.parts);
  const built = useMemo<BuiltRevision | null>(() => (version ? { kind: version.design, revision: `${version.design}/${version.number}`, mesh: version.mesh, of: version } : null), [version]);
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
  const { refresh } = maker;
  const signedIn = useCallback(async () => {
    await refresh();
    // Sign-in is complete. Discovering other local AI tools can take several seconds.
    void api.aiLook().then(refresh).catch(() => undefined);
  }, [refresh]);
  useLayoutEffect(() => asksAt(health?.account?.me, health?.account?.session), [health?.account?.me, health?.account?.session]);
  // It was open while Open Maker became a newer one over there. As soon as nothing goes on here, it comes anew. What stands in the fields comes back.
  useEffect(() => {
    if (older && !now.working && !now.drawing && !now.settling) window.location.reload();
  }, [older, now.working, now.drawing, now.settling]);
  const columns = width >= COLUMNS;
  const adjust = !(phone && sliced) && version !== null && !(folded.adjust ?? width < ROOMY);
  const chat = !(folded.chat ?? (small !== null || width < HARDLY || (printing && !columns))) && !(small && adjust);
  const printWidth = Math.min(468, Math.max(356, Math.round(width * 0.31)));
  const minAdjust = printing ? Math.min(340, printWidth) : size("--adjust-least");
  const maxAdjust = printing ? Math.min(620, Math.floor(width * 0.48)) : size("--side-most");
  const { widths, onLayoutChanged } = useWidths("open-maker.columns", { adjust: printing ? printWidth : size("--side"), chat: size("--chat") });
  const [adjustPanel, chatPanel] = [useRef<PanelImperativeHandle>(null), useRef<PanelImperativeHandle>(null)];
  const adjustWidth = Math.min(maxAdjust, Math.max(minAdjust, columns ? widths.adjust : printing ? Math.min(396, Math.round(width * 0.44)) : size("--side")));
  useFollow(adjustPanel, adjustWidth);
  useFollow(chatPanel, widths.chat);
  // The 3D view fills the whole window, and everything else floats on it. The design is moved to where it can be seen.
  const [beside, across] = [adjustWidth, columns ? widths.chat : size("--chat")];
  const [gap, air] = [size("--gap"), size("--x24")];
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
  const room: Room = small ? roomInSmall(small, adjust || chat, high, keyboard, tall) : { left: adjust ? beside + 2 * gap : 0, right: chat ? across + 2 * gap : 0, top: size("--bar") + air, bottom: size("--tool") + 2 * air };

  const settings = (section?: Section) => {
    void maker.refresh();
    setPart((is) => section ?? is ?? "ai");
  };
  const sheet = (which: "adjust" | "chat" | null, read = false) => {
    if (phone && sliced && which) {
      if (agent.show) agent.show(false);
      else setPreview(null);
    }
    setReads(read ? Math.max(share, MOST) : null);
    setFolded({ adjust: which !== "adjust", chat: which !== "chat" });
  };
  const send = async (message: string, fix = false) => {
    const request = printing && printRevision ? { revision: printRevision, fix, sending: true } : null;
    if (request) setPrintRequest(request);
    setFolded((is) => fix && small ? { adjust: false, chat: true }
      : phone && health?.left?.share !== 0 ? AWAY : { ...is, chat: false }); // the box says when nothing is left
    setSpot(null);
    const cards = brought.take();
    brought.lend(cards);
    const sent = await maker.send(message, fix ? null : here, cards, into);
    if (request) setPrintRequest((current) => current === request ? { ...current, sending: false } : current);
    if (!sent) brought.giveBack(cards);
    if (!sent && design && phone && !fix) sheet("chat"); // there the words are again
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
  const { does, line, hush } = useActions({ open: design?.id ?? null, onAll, onOpen: (one) => { if (shell.over && !shell.folded) shell.onFold(); open(one); }, onGone: () => { maker.begin(); setPanel(null); }, onRename: maker.rename, onSave: maker.save });
  const listed = designs?.find((one) => one.id === design?.id);
  const named = useRef<HTMLInputElement>(null);
  const versions = useRef<HTMLButtonElement>(null); // on a phone the menu presses it
  const me = useMe();
  // Checkout runs in the browser. Recheck both the account and what each model can spend on return.
  const account = Boolean(health?.account);
  useEffect(() => {
    if (!account) return;
    const back = () => {
      askAgain();
      void api.refreshCredits().then(refresh).catch(() => undefined);
    };
    window.addEventListener("focus", back);
    window.addEventListener("online", back);
    return () => {
      window.removeEventListener("focus", back);
      window.removeEventListener("online", back);
    };
  }, [account, refresh]);
  useNotices(designs, open);
  const folder = (stayed: boolean) => {
    if (stayed) maker.begin(); // the open one is still in the old folder
    void maker.refresh();
  };
  const gone = health ? !health.designs.there : false;
  const waits = useWaits({ now, ready: usable(ai), brought, designs, onOpen: open, onSend: (text, cards) => maker.send(text, null, cards), onBehind: maker.catchUp });
  const busy = now.working || now.drawing || waits.going || Boolean(designs?.some((one) => one.busy));
  const relaunches = useRelaunch(health, busy, () => void maker.refresh());
  const [activity, setActivity] = useState<SliceActivity | null>(null);
  const outside = useOutside({
    printBusy: printing || !!adjustingPrint || reviewing || place === "print",
    reviewBlocked: !!activity?.busy || now.working || gone,
    onReview: (review, inspected) => {
      setCheckSlice(false);
      setChecking(0);
      setAdjustingPrint(null);
      setReviewRequest("");
      setPreview(null);
      agent.open(review, inspected);
      setFolded({ adjust: false, chat: small ? true : null });
    },
    open: place === "make" && part === null ? (design?.id ?? null) : null, // else something else is on the screen
    middle: (now.working && !now.visitor) || now.drawing || now.settling || changes.unsaved || brought.waiting.length > 0 || part !== null || panel !== null,
    unsaved: changes.unsaved,
    onChanged: (those) => {
      void api.designs().then(onAll, () => undefined);
      if (design && those.includes(design.id)) void maker.follow(design.id).catch(() => undefined);
    },
    onOpen: async (one, expected) => {
      setPart(null);
      setPlace("make");
      const opened = await maker.open(one);
      return !!opened && (expected === undefined || opened.shown === expected);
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
  const check = async (open: number, preview = false) => {
    if (open && !(await maker.save())) return;
    if (agent.current) agent.close();
    if (open && version && !printing) rememberView(version.design, version.number, preview ? "preview" : "prepare");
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

  const [printColour, setPrintColour] = useState<Filament | null>(null);
  const [tint, setTint] = useState<{ hex: string; part?: string | undefined } | null>(null);
  const previewTint = (hex: string | null, part?: string) => setTint(hex ? { hex, part } : null);
  const custom = tint && { hexes: [tint.hex], finish: "" as const };
  const shownColour = printing && printColour ? { ...printColour, parts: colour.parts }
    : custom && tint.part ? { ...colour, parts: { ...colour.parts, [tint.part]: custom } }
    : custom ?? colour;
  const painting = { rests: now.working || now.drawing };
  const colouring = (part: string) => {
    const its = colour.parts?.[part] ?? colour;
    return <Colour {...painting} part={part} onPreview={(hex) => previewTint(hex, part)} filament={design?.dressed?.[part] ?? design?.filament} hex={its.hexes[0]!} onPaint={(one) => void maker.paint(one, part)} />;
  };
  const onAsk = (message: string) => (usable(ai) ? void send(message) : settings());
  const printer = design && <DesignPrinter key={design.id} printer={health?.printer ?? null} design={design.id} own={ownPrinter} rests={!resting} onChoose={maker.printer} />;
  const foldDesigner = () => setFolded({ ...folded, adjust: true });
  const measure = () => maker.check();
  const [codeHost, setCodeHost] = useState<HTMLDivElement | null>(null);
  const [printCard, setPrintCard] = useState<HTMLElement | null>(null);
  const [arrangement, setArrangement] = useState<PlateOverview | null>(null);
  const [manualFile, setSliceFile] = useState<SliceFile | null>(null);
  const sliceFile = agent.current?.file ?? manualFile;
  const [printPath, setPrintPath] = useState<HTMLElement | null>(null);
  const aiReady = usable(ai) && ai?.state !== "failed";
  const activityNote = useMemo(() => activity && <SliceNote activity={activity} />, [activity]);
  const prepare = () => { agent.close(); setChecking(1); };
  const print = design && version && printRevision ? (
    <PrintSidebar
      key={now.printerChanges}
      agent={agent.current && {
        panel: <AgentPanel opened={agent.current} prepare={prepare} preview={() => agent.show?.(true)} />,
        prepare, adjust: agent.close,
      }}
      onPlugins={() => setPlace("plugins")}
      reviewKey={printSetup()}
      active={(printing || reviewing) && place === "make"}
      reviewing={reviewing}
      previewing={sliced?.job}
      placement={{ card: printCard, path: printPath, resume: adjustingPrint || reviewing ? () => void check(1) : undefined, reveal: () => {
        if (adjustingPrint) setChecking(1);
        if (small) sheet("adjust");
        else setFolded((was) => ({ ...was, adjust: false }));
      } }}
      fixing={fixing}
      version={version}
      filament={design.filament}
      filaments={health?.filaments}
      printerSetup={{ workshop: health?.printer ?? null, model: ownPrinter, onChoose: (one) => maker.printer(one, design.id) }}
      checks={{ rows: checks, old: now.checks?.old, busy: !resting, printer: undefined, onCheck: measure, onFix: (message) => usable(ai) ? void send(message, true) : settings() }}
      unsaved={unsaved}
      slicer={designSlicer}
      onBack={(name) => {
        setLastSlicer({ design: design.id, name });
        setAdjustingPrint(printSetup());
        setChecking(0);
      }}
      chatSetup={maker.chatSetup}
      aiReady={aiReady}
      cli={cli}
      onActivity={setActivity}
      onArrangement={setArrangement}
      onDownload={setSliceFile}
      onPreview={onPreview}
      onColour={setPrintColour}
      onFold={foldDesigner}
    />
  ) : null;
  const designSidebar = design && version && adjust ? (
    printing ? (
      <PrintCard ref={setPrintCard} />
    ) : (
      <Adjust
        version={version}
        locked={design.locked}
        locking={maker.locking}
        onLock={maker.lock}
        rests={now.working ? "Your AI is changing it" : now.drawing ? "Drawing a new version" : null}
        colour={<Colour {...painting} onPreview={previewTint} filament={design.filament} hex={colour.hexes[0]!} paintsAll={colour.parts !== undefined} onPaint={(one) => void maker.paint(one)} />}
        checks={checks}
        old={now.checks?.old}
        printer={printer}
        sliceReview={!hosted && aiReady && chosenPrinter?.kind === "filament" &&
          <SliceCheck cli={cli} reviewing={reviewing} status={activity?.values || activity?.status}
            toggle={() => setReviewRequest(reviewing ? "" : reviewId)} />}
        checking={checking}
        onChecking={(open) => void check(open ? 1 : 0)}
        saving={now.settling}
        unsaved={unsaved}
        onCheck={measure}
        onFix={onAsk}
        onProgram={() => { maker.clear(); setPanel("program"); }}
        onFold={foldDesigner}
      />
    )
  ) : null;
  const chatting = chat ? (
    <Chat
      health={health}
      does={maker.ai}
      design={design}
      talk={talk}
      activity={(printing || reviewing) && !now.working && activityNote}
      ideas={version ? ideasIn(version.code) : []}
      working={now.working}
      shown={version?.number ?? null}
      reviewable={!!version?.ours && resting && !changes.unsaved && !maker.locking}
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
  const opening = printing && !sliced ? activity?.opening : undefined;
  const overview = printing && !sliced && !opening ? arrangement : null;
  const shownPlate = printing ? sliced?.plate ?? overview?.size ?? chosenPrinter?.size : undefined;
  const viewerSlice = sliced ?? (opening && shownPlate ? { ...opening, plate: shownPlate } : undefined);
  const viewing = (
    <div className="view">
      <Without3D>
        <Stage built={built} version={version?.number ?? null} colour={shownColour} room={room} plate={shownPlate} overview={overview} sliced={viewerSlice} codeHost={codeHost} dimmed={now.drawing} area={here} onArea={usable(ai) && !now.working ? setSpot : undefined} facings={health?.facings ?? NO_FACINGS} rests={!resting} seen={seen} unsaved={adjust ? null : unsaved} colouring={colouring} more={inUse.button} onAsk={now.working || now.drawing ? undefined : onAsk} forSteps={{ title: design?.title ?? "", filament: (part) => design?.dressed?.[part] ?? design?.filament, onAsk }} />
        {inUse.scene}
        {shownPlate && place === "make" ? <div className="print-plate-caption" style={{ left: room.left, right: room.right }}>
          <p className="card">{overview && overview.count > 1 ? `${overview.count} plates` : "Build plate"} · {chosenPrinter?.name || "Selected printer"} · {shownPlate.slice(0, 2).join(" × ")} mm</p>
        </div> : null}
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
        <Pop fits className="text-button" listClass="save-menu" label="Download" hint="Get a file for a printer or another program. The design itself is always saved already" button={<><Icon name="save" /> Download</>}>
          {(close) => {
            const step = <SaveStep key={version.design} version={version} onSave={maker.save} onTrouble={maker.tell} onDone={close} />;
            return <>
              {sliceFile && <>
                <p>Printer files</p>
                <SliceDownload file={sliceFile} close={close} />
                <hr />
                <p>Model files</p>
              </>}
              {version.mesh.parts?.length
                ? <SaveParts revision={changes.unsaved ? null : `${version.design}/${version.number}`} parts={version.mesh.parts} file={file(close)}>{step}</SaveParts>
                : <>
                  {FILES.map(([kind, says]) => file(close)(`.${kind}`, <><b>{kind.toUpperCase()}</b> <span>{says}</span></>))}
                  {step}
                </>}
              {hosted && <>
                <hr />
                <a href={OUR_APP} target="_blank" rel="noopener noreferrer" onClick={close}>
                  <b>Download Open Maker</b>
                  <span>Slice on your computer with OrcaSlicer or Bambu Studio.</span>
                </a>
              </>}
            </>;
          }}
        </Pop>
      </div>
      {health?.hosted ? null : <div className="group"><OnPhone key={version.design} version={version} onSave={maker.save} /></div>}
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
      print={printing}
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
          {version && design && !hosted ? (
            <nav className="print-path" ref={setPrintPath} aria-label="Print steps">
              {print ? null : <PrintPath current="Adjust" prepare={resting ? () => void check(1) : undefined}
                layers={resting && !changes.unsaved && savedPreview === JSON.stringify([version.design, version.number, printSetup()]) ? () => void check(1, true) : undefined} />}
            </nav>
          ) : <i className="space" />}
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
      list={<Sidebar onSignedOut={() => void refresh()} shell={shell} place={place} health={health} designs={designs} folders={folders} does={does} open={design?.id ?? null} onNew={() => begin()} onOpen={open} onGo={setPlace} onSettings={settings} relaunches={relaunches} />}
    >
      {place === "designs" && !gone ? <DesignsPage designs={designs} folders={folders} deleted={deleted} does={does} onAll={onAll} onBack={hush} wrong={wrong} open={design?.id ?? null} onNew={begin} onGone={maker.begin} onClose={back} /> : null}
      {place === "print" && !hosted ? <PrintPage onPlugins={() => setPlace("plugins")} onClose={back} /> : null}
      {place === "plugins" ? <PluginsPage onChanged={() => void maker.refresh()} onClose={back} /> : null}
      {health && gone ? <FolderGone kept={health.designs} onLook={() => void maker.refresh()} onChanged={folder} /> : null}
      {line ?? outside.line}
      {health?.designs.note ? <p className="card news note" role="status">{health.designs.note} <IconButton icon="close" label="Close" onClick={() => void api.noted().then(maker.refresh)} /></p> : null}
      {place === "community" ? <CommunityPage examples={health?.examples ?? []} onExample={example} onClose={back} /> : null}
      <main className={`maker${making ? "" : " frame"}`} data-sheet={(small && making && (adjust || chat)) || undefined} style={phone && making && (!away || tall) ? ({ "--covered": `${away ? tall : high + keyboard}px` } as CSSProperties) : undefined} data-settling={now.settling || undefined} data-asks={(phone && asks && chat) || undefined} inert={place !== "make" || gone}>
        {making ? (
          <>
            {viewing}
            {print}
            {small ? (
              <div className="over"><Sheet open={adjust ? "adjust" : chat ? "chat" : null} adjust={version !== null} print={printing} working={now.working || !!activity?.busy} high={high} onOpen={sheet} onHigh={(to) => { const share = asks ? (to < high / 2 ? null : HALF) : shareOf(to, keyboard); if (share) (reads === null ? setShare : setReads)(share); else sheet(null); }} stays={stays}>{designSidebar}{chatting}</Sheet></div>
            ) : columns ? (
              <Group orientation="horizontal" className="columns" onLayoutChanged={onLayoutChanged}>
                {designSidebar ? <Panel key="adjust" id="adjust" panelRef={adjustPanel} defaultSize={adjustWidth} minSize={minAdjust} maxSize={maxAdjust} groupResizeBehavior="preserve-pixel-size"><div className="side left">{designSidebar}</div></Panel> : null}
                {designSidebar ? <Separator key="adjust-edge" className="edge" aria-label={printing ? "Width of Print" : "Width of Adjust"} /> : null}
                <Panel key="view" id="view" minSize="34%" />
                {chatting ? <Separator key="chat-edge" className="edge" aria-label="Width of the chat" /> : null}
                {chatting ? <Panel key="chat" id="chat" panelRef={chatPanel} defaultSize={widths.chat} minSize={size("--chat-least")} maxSize={size("--chat-most")} groupResizeBehavior="preserve-pixel-size"><div className="side right">{chatting}{sliced && <div className="code-slot" ref={setCodeHost} />}</div></Panel> : null}
              </Group>
            ) : (
              <div className="over">{designSidebar}{chatting}</div>
            )}
            {version && !adjust && !small ? <button type="button" className="card pill left" onClick={() => setFolded({ ...folded, adjust: false })}><Icon name="adjust" /> {printing ? "Print" : "Adjust"}</button> : null}
            {chat || small ? null : <button type="button" className="card pill right" onClick={() => setFolded({ ...folded, chat: false })}>{now.working || activity?.busy ? <span className="dots" aria-hidden="true"><i /><i /><i /></span> : <Icon name="talk" />} Chat</button>}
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
    {health && !health.hosted ? <LocalSignIn health={health} onDone={signedIn} /> : null}
    {part && health ? <Settings health={health} section={part} onSection={setPart} ai={health.hosted ? <IncludedAI health={health} does={maker.ai} onChanged={() => void maker.refresh()} /> : <YourAI health={health} does={maker.ai} onChanged={() => void maker.refresh()} onLooksUp={(on) => api.looksUp(on).then(maker.refresh)} />} printer={<MyPrinter printer={health.printer ?? null} onChoose={maker.printer} />} onChanged={() => void maker.refresh()} onFolder={folder} onClose={() => setPart(null)} /> : null}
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
