import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, say, Trouble, type Heard, type Message } from "./api/client";
import type { Card } from "./bring/api";
import type { Where } from "./explorer/where";
import { newBed } from "./parts/about";
import { bring, isUnsaved, onTrouble, saved, toSave, written } from "./live/live";
import type { AboutAI, AreaSelection, CheckRow, Design, Filament, Health, Permission, PrinterWanted, Said, Version, WholeDesign } from "./api/types";
import { goesTo, hasAddresses, inTheAddress } from "./lib/address";
import { BEFORE, keepUnsent, wordsAtFirst } from "./lib/first";
import { isAhead, isHosted } from "./lib/hosted";
import { creditSession } from "./lib/signIn";
import { cannotVerify, localEdit } from "./lib/verified";
import { giveBack } from "./lib/typed";

/** Everything the page knows. The server has the truth: after each step it says what there is now. */
export interface Now {
  health: Health | null;
  design: Design | null;
  version: Version | null;
  talk: Said[];
  /** An AI is working, on this design. */
  working: boolean;
  /** It is one from outside, such as Claude in its own window. */
  visitor?: boolean | undefined;
  /** A program or an example is being drawn. */
  drawing: boolean;
  /** What was changed by hand becomes a version. The design on the screen has it already. */
  settling: boolean;
  /** `old`: another printer was chosen since, and it is being measured again. */
  checks: { design: string; number: number; rows: CheckRow[]; old?: boolean } | null;
  permission: Permission | null;
  trouble: string | null;
  /** How many scenes the AI has made since the page was opened. */
  scenes?: number;
  /** A printer selected in chat should open Prepare, even from Adjust. */
  printerChanges?: number;
  setupChanges?: number;
  ignoreSetup?: boolean;
  pendingSetup?: Extract<Heard, { kind: "prepare" }>[];
  /** Something is there that somebody typed before they signed in (`typed` gives it). */
  typed?: boolean;
  /** The first words stand there already, and are only on their way to be sent. */
  expects?: boolean;
}

const NOTHING: Now = { health: null, design: null, version: null, talk: [], working: false, drawing: false, settling: false, checks: null, permission: null, trouble: null, scenes: 0 };
const OPENED = "open-maker.design";

/** On a server the page is there before its Open Maker. So it begins with what it knows by itself, and nothing jumps when the answers come. */
function atFirst(): Now {
  if (!isAhead()) return NOTHING;
  const first = wordsAtFirst();
  const { account } = document.documentElement.dataset;
  const health = { ...BEFORE, ...(account ? { account: { out: account } } : {}) }; // one can always sign out
  if (first) return { ...NOTHING, health, talk: [{ who: "you", text: first.words }, { who: "ai", text: "" }], working: true, expects: true };
  return { ...NOTHING, health, drawing: wanted() !== null };
}

/** One more thing the AI said or did, put into the talk. */
export function heard(now: Now, event: Heard): Now {
  const last = now.talk.at(-1);
  const answer: Said = last?.who === "ai" ? last : { who: "ai", text: "" };
  const before = last?.who === "ai" ? now.talk.slice(0, -1) : now.talk;
  const saying = (more: Partial<Said>): Now => ({ ...now, talk: [...before, { ...answer, ...more }] });
  switch (event.kind) {
    case "begun":
    case "filament":
      return { ...now, design: event.design };
    case "prepare":
      if (now.ignoreSetup || event.design !== now.design?.id || event.number !== now.version?.number) return now;
      return { ...now, setupChanges: (now.setupChanges ?? 0) + 1, pendingSetup: [...(now.pendingSetup ?? []), event] };
    case "printer": {
      if (event.design !== now.design?.id || !now.health) return now;
      const own_printers = { ...now.health.own_printers, [event.design]: event.printer };
      return { ...now, health: { ...now.health, own_printers }, checks: null, pendingSetup: [], printerChanges: (now.printerChanges ?? 0) + 1 };
    }
    case "scene":
      return { ...now, design: event.design, scenes: (now.scenes ?? 0) + 1 };
    case "over":
      return { ...saying({ seconds: event.seconds, next: event.next }), design: event.design };
    case "text":
      return saying({ text: answer.text + event.piece });
    case "model":
      return saying({ model: event.name });
    case "note":
      return saying({ note: event.says });
    case "credits":
      return saying({ credits: event.number });
    case "after":
      return saying({ after: event.says });
    case "line": {
      // One about the web comes twice: before it happens, and with what came back.
      const lines = (answer.lines ?? []).filter((line) => line.status !== "now" && !(event.links && line.says === event.says && line.asks === event.asks));
      return saying({ lines: [...lines, { says: event.says, status: event.status, ...(event.links ? { links: event.links } : {}), ...(event.asks ? { asks: event.asks } : {}) }] });
    }
    case "version":
      return { ...saying({ versions: [...(answer.versions ?? []), event.version.number] }), design: event.design, version: event.version, pendingSetup: [], checks: null };
    case "checked":
      return now.design && now.version?.number === event.number
        ? { ...now, checks: { design: now.design.id, number: event.number, rows: event.rows } } : now;
    case "questions":
      return saying({ questions: event.questions });
    case "trouble":
      return { ...saying({ trouble: event.message }), pendingSetup: [], ignoreSetup: true };
    case "permission":
      return { ...now, permission: { id: event.id, wants: event.wants, why: event.why, options: event.options } };
    case "permission_over":
      return now.permission?.id === event.id ? { ...now, permission: null } : now;
  }
}

let title: string | null = null; // of the one that is open

function remember(design: Pick<Design, "id" | "title"> | null) {
  title = design?.title ?? null;
  goesTo(design?.id ?? null);
  try {
    if (design) window.localStorage.setItem(OPENED, design.id);
    else window.localStorage.removeItem(OPENED);
  } catch {
    // Then it opens empty next time.
  }
}

/** For a page that has stopped: next time it comes up without this design, which may be the reason. Its title is the answer. */
export function forget(): string | null {
  const was = title;
  remember(null);
  return was;
}

function remembered(): string | null {
  try {
    return window.localStorage.getItem(OPENED);
  } catch {
    return null;
  }
}

/** With which design the page begins: the one in its address, or where designs have none, the one of the last time. */
const wanted = () => (hasAddresses() ? inTheAddress() : remembered());

export function useMaker() {
  const [now, setNow] = useState<Now>(atFirst);
  const change = useCallback((more: Partial<Now>) => setNow((before) => ({ ...before, ...more })), []);
  /** Which design is open: an answer about another one comes too late. */
  const open = useRef<string | null>(null);

  /** Goes up whenever somebody opens another one or begins anew. Whatever was asked for before that comes too late as well. */
  const turn = useRef(0);

  /** The designs whose AI this page hears word by word. Whoever leaves one and comes back has missed a part: then the page asks how far it is instead, until it is over. */
  const hearing = useRef(new Set<string>());

  /** As it is on the page now, for what goes on after a wait. Before every other effect: some of them ask about the version that has just come. */
  const latest = useRef(now);
  useLayoutEffect(() => {
    latest.current = now;
  });

  const opened = useCallback((whole: WholeDesign) => {
    if (whole.version) bring(whole.version, whole.design.unsaved?.[whole.version.number]);
    open.current = whole.design.id;
    remember(whole.design);
    const has = { pendingSetup: [], design: whole.design, version: whole.version, talk: whole.talk, working: whole.busy, visitor: whole.visitor, drawing: false, checks: null, permission: whole.permission, trouble: null };
    latest.current = { ...latest.current, ...has }; // for whoever goes on in this very moment
    change(has);
  }, [change]);

  const setAIs = useCallback((ais: AboutAI[]) => setNow((before) => {
    if (!before.health) return before;
    const switchedAway = before.health.ais.some((ai) => ai.chosen && ai.included)
      && !ais.some((ai) => ai.chosen && ai.included && ai.state !== "signed_out");
    return { ...before, health: { ...before.health, ais, left: switchedAway ? undefined : before.health.left } };
  }), []);

  const refresh = useCallback(async () => {
    try {
      const health = await api.health();
      change({ health, trouble: null });
      return health;
    } catch (error) {
      change({ trouble: said(error) });
      return null;
    }
  }, [change]);

  /** After a message its AI may be known better: it worked, or it isn't signed in any more. */
  const refreshQuietly = useCallback(async () => {
    const health = await api.health().catch(() => null);
    if (health) change({ health });
    return health;
  }, [change]);

  /** One after the other, so that the last colour somebody pressed is the one that is kept. */
  const painting = useRef(Promise.resolve());
  /** It is seen at once and kept with the design. When it can't be kept, it goes back to what it was. */
  const paint = useCallback((design: Design, filament: Filament, part?: string, keepParts = false) => {
    const put = ({ filament, dressed }: Pick<Design, "filament" | "dressed">) => setNow((before) => (before.design?.id === design.id ? { ...before, design: { ...before.design, filament, dressed } } : before));
    put(part === undefined ? { filament, dressed: keepParts ? design.dressed : undefined } : { filament: design.filament, dressed: { ...design.dressed, [part]: filament } });
    painting.current = painting.current.then(() => api.paint(design.id, filament, part, keepParts)).then(() => undefined, (error) => { put(design); change({ trouble: said(error) }); });
  }, [change]);

  /** A lock belongs to the design. Only update the lock list, and only while the same version is still in view. */
  const locking = useRef<{ version: Version; done: Promise<boolean> } | null>(null);
  const [pendingLock, setPendingLock] = useState(false);
  const lock = (name: string, locked: boolean) => {
    const { design, version } = now;
    if (!design || !version?.ours || version !== latest.current.version || now.working || now.drawing || now.settling || locking.current) return;
    const put = (names: string[] | undefined, trouble: string | null = null) => setNow((before) => before.version === version && before.design?.id === design.id
      ? { ...before, design: { ...before.design, locked: names }, trouble } : before);
    const names = design.locked ?? [];
    put(locked ? [...names, name] : names.filter((one) => one !== name));
    setPendingLock(true);
    const done = written().then(() => api.sizeLock(design.id, version.number, name, locked)).then(
      (reply) => { put(reply.design.locked); return true; },
      (error: unknown) => { put(design.locked, said(error)); return false; },
    ).finally(() => {
      locking.current = null;
      setPendingLock(false);
    });
    locking.current = { version, done };
    return done;
  };

  const drawn = useCallback(async (work: () => Promise<{ design: Design; version: Version }>, how: "drawing" | "settling" = "drawing") => {
    change({ [how]: true, trouble: null });
    try {
      if (locking.current && locking.current.version === latest.current.version) await locking.current.done;
      await written();
      const { design, version } = await work();
      bring(version, design.unsaved?.[version.number]);
      if (open.current === design.id) change({ design, version, pendingSetup: [], checks: null });
      return version;
    } catch (error) {
      change({ trouble: said(error) });
      return null;
    } finally {
      change({ [how]: false });
    }
  }, [change]);

  const printersChosen = useRef(0);
  const saving = useRef<{ design: string; made: Promise<Version | null> } | null>(null);
  /**
   * What was changed by hand becomes a version, and here is the one to go on with: the same as before when nothing was changed, and
   * none when it could not be drawn. Whatever needs the design as it is on the screen asks this first.
   */
  const save = useCallback((): Promise<Version | null> => {
    const { version } = latest.current;
    const wants = version && toSave(version);
    if (version && saving.current?.design === version.design) return saving.current.made; // one of another design is not meant
    if (!wants) return Promise.resolve(version);
    const mine = { design: version.design, made: drawn(async () => {
      const made = await api.resize(version.design, version.number, wants);
      saved(version, made.version);
      return made;
    }, "settling").finally(() => void (saving.current === mine && (saving.current = null))) };
    saving.current = mine;
    return mine.made;
  }, [drawn]);

  /** Whether this version will print, as it is saved. */
  const measure = async (version: Version) => {
    try {
      for (;;) {
        const before = printersChosen.current;
        const { rows } = await api.check(version.design, version.number);
        if (open.current !== version.design) return true;
        if (before !== printersChosen.current) continue;
        setNow((current) => current.version?.design === version.design && current.version.number === version.number
          ? { ...current, checks: { design: version.design, number: version.number, rows } } : current);
        return true;
      }
    } catch (error) {
      setNow((current) => current.version?.design === version.design && current.version.number === version.number
        ? { ...current, checks: null, trouble: said(error) } : current);
      return false;
    }
  };

  useEffect(() => onTrouble((error) => change({ trouble: said(error) })), [change]);

  const start = useCallback(async (work: () => Promise<WholeDesign>) => {
    const mine = ++turn.current;
    change({ drawing: true, trouble: null });
    try {
      await written();
      const whole = await work();
      if (mine !== turn.current) return null; // they pressed another one meanwhile, and that one counts
      opened(whole);
      return whole.design;
    } catch (error) {
      if (mine === turn.current) change({ drawing: false, trouble: said(error) });
      return null;
    }
  }, [change, opened]);

  /** What somebody typed before they signed in: the question for it, and the words until they are sent. */
  const asked = useRef<Promise<string> | null>(null);
  const typed = useRef("");
  /** The design of the last time, while it is being opened. Who writes something meanwhile means this one. */
  const opening = useRef<Promise<void> | null>(null);
  /** Ends a message that no AI has heard yet. */
  const leaves = useRef<AbortController | null>(null);

  useEffect(() => {
    let here = true;
    void (async () => {
      const first = isAhead() ? wordsAtFirst() : null;
      const last = first ? null : wanted();
      const mine = turn.current;
      if (first) { // whoever stands in front keeps the words, and needs nobody else for the answer
        const words = first.ask ? await (asked.current ??= api.typed("/-/typed")) : first.words;
        delete document.documentElement.dataset.typed;
        if (!here) return;
        if (words) {
          keepUnsent(words);
          typed.current = words;
          change({ typed: true });
        } else change({ talk: [], working: false, expects: false }); // another tab was quicker
      }
      const opens = async (one: string) => {
        const whole = await api.open(one).catch(() => null);
        if (open.current !== null || mine !== turn.current) return;
        if (whole) return opened(whole);
        goesTo(null, true); // it's gone, or it never was theirs
        change({ drawing: false });
      };
      if (last && isAhead()) opening.current ??= opens(last).finally(() => void (opening.current = null));
      const health = await refresh();
      void api.aiLook().then(({ ais }) => { if (here) { setAIs(ais); if (ais.some((one) => one.chosen && one.included)) void refreshQuietly(); } }, () => undefined); // who is signed in, before anybody writes, and on a server what is left
      if (health?.typed && !isAhead()) { // or it stands in the first line already
        const words = await (asked.current ??= api.typed(health.typed));
        if (!here) return;
        if (words) { // it's for a new design, whichever was open last
          typed.current = words;
          return change({ typed: true });
        }
      }
      if (last && here && !isAhead()) await opens(last);
    })();
    return () => {
      here = false;
    };
  }, [change, opened, refresh, refreshQuietly, setAIs]);

  /** How far this design is, when somebody else works on it: an AI whose words go to nobody here, or an agent outside. A version with something unsaved on it stays on the screen. */
  const follow = useCallback(async (design: string) => {
    if (open.current !== design || hearing.current.has(design)) return;
    const whole = await api.open(design);
    if (open.current !== design || hearing.current.has(design)) return;
    setNow((before) => {
      const stays = before.version && (before.version.number === whole.version?.number || isUnsaved(before.version));
      return { ...before, design: whole.design, version: stays ? before.version : whole.version, talk: whole.talk, working: whole.busy, visitor: whole.visitor, permission: whole.permission };
    });
  }, []);

  // An AI at work whose words go to nobody: the page was loaded again meanwhile. So it asks how far it is.
  const working = now.working ? (now.design?.id ?? null) : null;
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(() => void follow(working).catch((error: unknown) => open.current === working && change({ working: false, trouble: said(error) })), 1000);
    return () => window.clearInterval(timer);
  }, [change, follow, working]);

  // Whoever leaves the page open for days hears of a new version, too. Open Maker itself knows when six hours are over.
  const looks = Boolean(now.health?.update.possible && now.health.update.on);
  useEffect(() => {
    if (!looks) return;
    const timer = window.setInterval(async () => {
      const update = await api.look(false).catch(() => null);
      if (update) setNow((before) => (before.health ? { ...before, health: { ...before.health, update } } : before));
    }, 10 * 60_000);
    return () => window.clearInterval(timer);
  }, [looks]);

  // While our designs are fetched, a new version is looked for or put in place, an AI is tested or a plugin is fetched: how far it is. And when the new version answers, its own page.
  const running = now.health?.version;
  const coming = now.health?.update.looking || now.health?.update.state === "working" || now.health?.update.state === "relaunching" || now.health?.examples_state === "coming" || (now.health?.ais.some((ai) => ai.state === "testing") ?? false) || (now.health?.plugins_busy ?? false);
  useEffect(() => {
    if (!coming) return;
    const timer = window.setInterval(async () => {
      const health = await api.health().catch(() => null); // it is silent for a moment while it starts again
      if (health && running && health.version !== running) window.location.reload();
      else if (health) change({ health });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [change, coming, running]);

  // Without internet at the first start our designs are missing. The server tries again, and this looks whether they came.
  const missing = now.health?.examples_state === "missing" && !now.health.hosted;
  useEffect(() => {
    if (!missing) return;
    const timer = window.setInterval(() => void refreshQuietly(), 20_000);
    return () => window.clearInterval(timer);
  }, [missing, refreshQuietly]);

  /** Says whether it was sent: when it was not, the words stay where they were typed. `into`: the folder for a new design. */
  const send = async (message: string, spot: AreaSelection | null, files: Card[], into: Where | null = null): Promise<boolean> => {
    // A message sent immediately after a lock must never get ahead of it. Keep the words if the lock failed.
    const pending = locking.current;
    if (pending && pending.version === latest.current.version && (!await pending.done || latest.current.version !== pending.version)) return false;
    const local = localEdit(message);
    if (local) {
      const { health, design, version, working, settling, drawing } = latest.current;
      const issue = cannotVerify(health, !!design && !!version && version.design === design.id, !!spot || !!files.length);
      if (issue || working || settling || drawing || opening.current || !version?.ours || design?.unsaved?.[version.number] || isUnsaved(version)) {
        change({ trouble: issue || "Finish your changes and open a saved local version first." });
        return false;
      }
    }
    if (opening.current) { // its words stand there at once, and go to the design as soon as that is open
      setNow((before) => ({ ...before, talk: [{ who: "you", text: message }, { who: "ai", text: "" }], working: true }));
      await opening.current;
      if (!latest.current.design) { // it is gone, so this becomes a new one
        latest.current = { ...latest.current, talk: [] };
        change({ talk: [], working: false });
      }
    }
    const now = latest.current;
    if (!local && now.health?.left?.share === 0) { // used up, as far as the page knows. It may have begun anew meanwhile
      await api.refreshCredits().catch(() => null);
      const checked = await refreshQuietly();
      if (!checked || checked.left?.share === 0) return false;
    }
    const { design, version } = now;
    const talk = now.expects ? [] : now.talk;
    const body: Message = local ? { message, verifiedEdit: true } : { message, session: creditSession(now.health) };
    if (design) body.design = design.id;
    else Object.assign(body, into);
    if (version) body.shown = version.number;
    if (spot) body.spot = { min: spot.min, max: spot.max, facing: spot.facing, ...(spot.what ? { what: spot.what.detail } : {}) };
    const along = files.filter(({ id }) => id);
    if (along.length) body.files = along.map(({ id }) => id);
    setNow((before) => ({ ...before, pendingSetup: [], ignoreSetup: false, talk: [...(before.expects ? [] : before.talk), { who: "you", text: message, files: along }, { who: "ai", text: "", ...(local && { ai: "local" }) }], working: true, expects: false, visitor: false, trouble: null }));
    if (isHosted() && !design) keepUnsent(message);
    leaves.current = new AbortController();
    let mine = design?.id ?? null;
    let begun = false;
    let made = false;
    let goesOn = false;
    if (mine) hearing.current.add(mine);
    const meant = local ? version : version ? await save() : null; // whoever writes about it means what is on the screen
    if (version && !meant) {
      if (mine) hearing.current.delete(mine);
      if (mine === open.current) change({ talk, working: false });
      return false;
    }
    if (meant && meant.design === mine) body.shown = meant.number;
    try {
      await say(body, (event) => {
        if (event.kind === "begun") {
          if (mine === null && open.current === null) {
            open.current = event.design.id;
            remember(event.design);
          }
          mine = event.design.id;
          begun = true;
          keepUnsent(null);
          hearing.current.add(mine);
        }
        made ||= event.kind === "version";
        if (mine === open.current && (mine === null || hearing.current.has(mine))) {
          if (event.kind === "printer" && event.design === mine) {
            newBed();
            printersChosen.current += 1;
          }
          setNow((before) => heard(before, event));
        }
      }, leaves.current.signal);
    } catch (error) {
      // Only the connection broke off: the AI goes on, and so does the page.
      const whole = begun && mine ? await api.open(mine).catch(() => null) : null;
      if (mine === open.current) {
        if (whole) opened(whole);
        else if (begun) setNow((before) => heard(before, { kind: "trouble", message: said(error) }));
        else change({ talk, trouble: leaves.current?.signal.aborted ? null : said(error) });
      }
      goesOn = whole?.busy ?? false;
    } finally {
      if (!begun) keepUnsent(null); // its words go back into the box
      const all = mine === null || hearing.current.delete(mine);
      if (mine === open.current && all && !goesOn) change({ working: false, permission: null });
    }
    // The credits ended with this message, or somebody is signed out, and nothing came of it: then its words are there to be sent again.
    if (!local) void refreshQuietly().then((health) => void ((health?.left?.share === 0 || health?.ais.some((one) => one.chosen && one.included && one.state === "signed_out")) && begun && !made && mine && giveBack(`box:${mine}`, message)));
    return begun;
  };

  const request = now.pendingSetup?.[0];
  return {
    now,
    chatSetup: request && {
      request,
      working: now.working,
      done: (failed: boolean) => setNow((current) => current.pendingSetup?.[0] === request
        ? { ...current, ignoreSetup: failed, pendingSetup: failed ? [] : current.pendingSetup.slice(1) } : current),
    },
    lock,
    locking: pendingLock,
    refresh,
    send,
    ai: {
      look: async () => {
        const { ais } = await api.aiLook();
        setAIs(ais);
        if (ais.some((ai) => ai.chosen && ai.included)) await refreshQuietly();
      },
      change: async (what: Parameters<typeof api.ai>[0]) => {
        const previous = latest.current.health?.ais.find((ai) => ai.chosen);
        const { ais } = await api.ai(what);
        setAIs(ais);
        if (!previous?.included && ais.some((ai) => ai.chosen && ai.included)) {
          await api.refreshCredits().catch(() => null);
          await refreshQuietly();
        }
      },
      test: (id: string) => api.aiTest(id).then(({ ais }) => setAIs(ais)),
    },
    clear: () => change({ trouble: null }),
    /** What somebody typed before they signed in. Once: it costs them something. */
    typed: () => {
      const words = typed.current;
      typed.current = "";
      return words;
    },
    tell: (trouble: string) => change({ trouble }),
    begin: () => {
      turn.current += 1;
      open.current = null;
      remember(null);
      change({ design: null, version: null, talk: [], working: false, drawing: false, checks: null, permission: null, trouble: null });
    },
    open: (design: string) => {
      hearing.current.delete(design);
      return start(() => api.open(design));
    },
    follow,
    /** Another window went on with this design. */
    catchUp: (whole: WholeDesign) => open.current === whole.design.id && opened(whole),
    example: (name: string, into: Where | null = null) => start(() => api.example(name, into)),
    show: (number: number) => now.design && drawn(() => api.show(now.design!.id, number)),
    save,
    program: async (code: string) => (now.design && (await save()) ? (await drawn(() => api.program(now.design!.id, code))) !== null : false),
    /** All of it, or only one part. */
    paint: (filament: Filament, part?: string, keepParts = false) => now.design && paint(now.design, filament, part, keepParts),
    /** For all designs, or for this one alone. What was measured against another one is measured again. Nothing is saved for that: somebody chose a printer, and no sizes. */
    printer: async (wanted: PrinterWanted, id?: string) => {
      const printers = await api.choosePrinter(wanted, id);
      newBed();
      printersChosen.current += 1;
      setNow((before) => ({ ...before, checks: before.checks && { ...before.checks, old: true }, health: before.health && { ...before.health, ...printers } }));
      const { version, checks } = latest.current;
      if (version && checks) await measure(version);
    },
    check: async () => {
      const version = await save();
      return version ? measure(version) : false;
    },
    rename: async (title: string) => {
      const design = now.design?.id;
      if (!design) return;
      try {
        const renamed = await api.rename(design, title);
        if (open.current === design) change(renamed); // else the next message would go to this one, and not to the one on the screen
      } catch (error) {
        change({ trouble: said(error) });
      }
    },
    stop: () => {
      // The response can still contain tool events while Stop is on its way.
      change({ pendingSetup: [], ignoreSetup: true });
      if (now.design) void api.stop(now.design.id).catch(() => undefined);
      else leaves.current?.abort();
    },
    answer: (option: string | null) => {
      if (now.design && now.permission) void api.permission(now.design.id, now.permission.id, option).catch(() => undefined);
      change({ permission: null });
    },
  };
}

export const said = (error: unknown) => (error instanceof Trouble ? error.message : "Something went wrong on the page. Reload it.");

export type Maker = ReturnType<typeof useMaker>;
