import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, say, Trouble, type Heard, type Message } from "./api/client";
import type { Card } from "./bring/api";
import type { Where } from "./explorer/where";
import { bring, onTrouble, saved, toSave, written } from "./live/live";
import type { AboutAI, AreaSelection, CheckRow, Design, Filament, Health, Permission, Said, Version, WholeDesign } from "./api/types";

/** Everything the page knows. The server has the truth: after each step it says what there is now. */
export interface Now {
  health: Health | null;
  design: Design | null;
  version: Version | null;
  talk: Said[];
  /** An AI is working, on this design. */
  working: boolean;
  /** A program or an example is being drawn. */
  drawing: boolean;
  /** What was changed by hand becomes a version. The design on the screen has it already. */
  settling: boolean;
  checks: { design: string; number: number; rows: CheckRow[] } | null;
  permission: Permission | null;
  trouble: string | null;
  /** How many scenes the AI has made since the page was opened. */
  scenes?: number;
}

const NOTHING: Now = { health: null, design: null, version: null, talk: [], working: false, drawing: false, settling: false, checks: null, permission: null, trouble: null, scenes: 0 };
const OPENED = "open-maker.design";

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
    case "scene":
      return { ...now, design: event.design, scenes: (now.scenes ?? 0) + 1 };
    case "over":
      return { ...saying({ seconds: event.seconds, next: event.next }), design: event.design };
    case "text":
      return saying({ text: answer.text + event.piece });
    case "line": {
      const lines = (answer.lines ?? []).filter((line) => line.status !== "now");
      return saying({ lines: [...lines, { says: event.says, status: event.status }] });
    }
    case "version":
      return { ...saying({ versions: [...(answer.versions ?? []), event.version.number] }), design: event.design, version: event.version, checks: null };
    case "checked":
      return { ...now, checks: now.design && { design: now.design.id, number: event.number, rows: event.rows } };
    case "questions":
      return saying({ questions: event.questions });
    case "trouble":
      return saying({ trouble: event.message });
    case "permission":
      return { ...now, permission: { id: event.id, wants: event.wants, options: event.options } };
    case "permission_over":
      return now.permission?.id === event.id ? { ...now, permission: null } : now;
  }
}

let title: string | null = null; // of the one that is open

function remember(design: Pick<Design, "id" | "title"> | null) {
  title = design?.title ?? null;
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

/**
 * A design in a colour as the server keeps it (`Designs.paint`). For all of it: what is locked keeps its own, and with ``keep`` so does
 * what somebody chose for a part. What the program gave its parts was only until somebody chose. For a part: chosen by hand.
 */
export function painted(design: Pick<Design, "filament" | "dressed">, filament: Filament, part?: string, keep = false): Pick<Design, "filament" | "dressed"> {
  if (part !== undefined) return { filament: design.filament, dressed: { ...design.dressed, [part]: { ...filament, by_hand: true } } };
  const left = Object.fromEntries(Object.entries(design.dressed ?? {}).filter(([, one]) => one.locked || (keep && one.by_hand)));
  return { filament, dressed: Object.keys(left).length ? left : undefined };
}

export function useMaker() {
  const [now, setNow] = useState<Now>(NOTHING);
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
    change({ design: whole.design, version: whole.version, talk: whole.talk, working: whole.busy, drawing: false, checks: null, permission: whole.permission, trouble: null });
  }, [change]);

  const setAIs = useCallback((ais: AboutAI[]) => setNow((before) => (before.health ? { ...before, health: { ...before.health, ais } } : before)), []);

  const refresh = useCallback(async () => {
    try {
      change({ health: await api.health(), trouble: null });
    } catch (error) {
      change({ trouble: said(error) });
    }
  }, [change]);

  /** After a message its AI may be known better: it worked, or it isn't signed in any more. */
  const refreshQuietly = useCallback(async () => {
    const health = await api.health().catch(() => null);
    if (health) change({ health });
  }, [change]);

  /** One after the other, so that the last colour somebody pressed is the one that is kept. */
  const painting = useRef(Promise.resolve());
  /** It is seen at once and kept with the design. When it can't be kept, it goes back to what it was. */
  const paint = useCallback((design: Design, filament: Filament, part?: string, keep = false) => {
    const put = ({ filament, dressed }: Pick<Design, "filament" | "dressed">) => setNow((before) => (before.design?.id === design.id ? { ...before, design: { ...before.design, filament, dressed } } : before));
    put(painted(design, filament, part, keep));
    painting.current = painting.current.then(() => api.paint(design.id, filament, part, keep)).then(() => undefined, (error) => { put(design); change({ trouble: said(error) }); });
  }, [change]);

  const drawn = useCallback(async (work: () => Promise<{ design: Design; version: Version }>, how: "drawing" | "settling" = "drawing") => {
    change({ [how]: true, trouble: null });
    try {
      await written();
      const { design, version } = await work();
      bring(version, design.unsaved?.[version.number]);
      if (open.current === design.id) change({ design, version, checks: null });
      return version;
    } catch (error) {
      change({ trouble: said(error) });
      return null;
    } finally {
      change({ [how]: false });
    }
  }, [change]);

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

  useEffect(() => {
    let here = true;
    void (async () => {
      await refresh();
      void api.aiLook().then(({ ais }) => here && setAIs(ais), () => undefined); // who is signed in, before anybody writes
      const last = remembered();
      if (!last) return;
      const whole = await api.open(last).catch(() => null);
      if (here && whole && open.current === null) opened(whole);
    })();
    return () => {
      here = false;
    };
  }, [opened, refresh, setAIs]);

  // An AI at work whose words go to nobody: the page was loaded again meanwhile. So it asks how far it is.
  const working = now.working ? (now.design?.id ?? null) : null;
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(async () => {
      if (hearing.current.has(working)) return;
      try {
        const whole = await api.open(working);
        if (open.current !== working || hearing.current.has(working)) return;
        setNow((before) => ({ ...before, design: whole.design, version: before.version?.number === whole.version?.number ? before.version : whole.version, talk: whole.talk, working: whole.busy, permission: whole.permission }));
      } catch (error) {
        if (open.current === working) change({ working: false, trouble: said(error) });
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [change, working]);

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
      if (health && health.version !== running) window.location.reload();
      else if (health) change({ health });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [change, coming, running]);

  // Without internet at the first start our designs are missing. The server tries again, and this looks whether they came.
  const missing = now.health?.examples_state === "missing";
  useEffect(() => {
    if (!missing) return;
    const timer = window.setInterval(() => void refreshQuietly(), 20_000);
    return () => window.clearInterval(timer);
  }, [missing, refreshQuietly]);

  /** Says whether it was sent: when it was not, the words stay where they were typed. `into`: the folder for a new design. */
  const send = async (message: string, spot: AreaSelection | null, files: Card[], into: Where | null = null): Promise<boolean> => {
    const { design, version, talk } = now;
    const body: Message = { message };
    if (design) body.design = design.id;
    else Object.assign(body, into);
    if (version) body.shown = version.number;
    if (spot) body.spot = { min: spot.min, max: spot.max, facing: spot.facing, ...(spot.what ? { what: spot.what.detail } : {}) };
    const along = files.filter(({ id }) => id);
    if (along.length) body.files = along.map(({ id }) => id);
    setNow((before) => ({ ...before, talk: [...before.talk, { who: "you", text: message, files: along }, { who: "ai", text: "" }], working: true, trouble: null }));
    let mine = design?.id ?? null;
    let begun = false;
    let goesOn = false;
    if (mine) hearing.current.add(mine);
    const meant = version ? await save() : null; // whoever writes about it means what is on the screen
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
          hearing.current.add(mine);
        }
        if (mine === open.current && (mine === null || hearing.current.has(mine))) setNow((before) => heard(before, event));
      });
    } catch (error) {
      // Only the connection broke off: the AI goes on, and so does the page.
      const whole = begun && mine ? await api.open(mine).catch(() => null) : null;
      if (mine === open.current) {
        if (whole) opened(whole);
        else if (begun) setNow((before) => heard(before, { kind: "trouble", message: said(error) }));
        else change({ talk, trouble: said(error) });
      }
      goesOn = whole?.busy ?? false;
    } finally {
      const all = mine === null || hearing.current.delete(mine);
      if (mine === open.current && all && !goesOn) change({ working: false, permission: null });
    }
    void refreshQuietly();
    return begun;
  };

  return {
    now,
    refresh,
    send,
    ai: {
      look: () => api.aiLook().then(({ ais }) => setAIs(ais)),
      change: (what: Parameters<typeof api.ai>[0]) => api.ai(what).then(({ ais }) => setAIs(ais)),
      test: (id: string) => api.aiTest(id).then(({ ais }) => setAIs(ais)),
    },
    clear: () => change({ trouble: null }),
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
    /** Another window went on with this design. */
    catchUp: (whole: WholeDesign) => open.current === whole.design.id && opened(whole),
    example: (name: string, into: Where | null = null) => start(() => api.example(name, into)),
    line: (name: string, into: Where | null = null) => start(() => api.line(name, into)),
    show: (number: number) => now.design && drawn(() => api.show(now.design!.id, number)),
    save,
    program: async (code: string) => (now.design && (await save()) ? (await drawn(() => api.program(now.design!.id, code))) !== null : false),
    /** All of it, or only one part. */
    paint: (filament: Filament, part?: string, keep?: boolean) => now.design && paint(now.design, filament, part, keep),
    check: async () => {
      const version = await save();
      if (!version) return;
      try {
        const { rows } = await api.check(version.design, version.number);
        if (open.current === version.design) change({ checks: { design: version.design, number: version.number, rows } });
      } catch (error) {
        change({ trouble: said(error) });
      }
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
    stop: () => now.design && void api.stop(now.design.id).catch(() => undefined),
    answer: (option: string | null) => {
      if (now.design && now.permission) void api.permission(now.design.id, now.permission.id, option).catch(() => undefined);
      change({ permission: null });
    },
  };
}

export const said = (error: unknown) => (error instanceof Trouble ? error.message : "Something went wrong on the page. Reload it.");

export type Maker = ReturnType<typeof useMaker>;
