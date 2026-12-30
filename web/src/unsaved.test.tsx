import { act, render, renderHook, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { api, Trouble } from "./api/client";
import type { Change, Design, Version, WholeDesign } from "./api/types";
import { forget, useBent, useChanges } from "./live/live";
import { useMaker } from "./state";

/** A server with one tray, which keeps what one changes. `asked` is all that it was asked, in its order. */
function server() {
  const asked: string[] = [];
  const versions: Version[] = [];
  let unsaved: Record<string, Change> = {};
  const add = (sizes: Record<string, number>) => {
    const part = { name: "Arm", triangles: 0, size_mm: [1, 1, 1], lies_on: "bottom", opens: null, bends: { label: "Arm", round: [[0, 0, 0], [0, 1, 0]], from: -90, to: 90, at: 0 } };
    versions.push({ design: "tray", number: versions.length + 1, size_mm: [1, 1, 1], sizes, schema: { wide: { value: 40, min: 20, max: 80, step: 1, label: "Width" } }, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [], parts: [part] } });
    return versions.at(-1)!;
  };
  const design = (): Design => ({ id: "tray", title: "Tray", made_at: "", shown: versions.length, versions: versions.map(({ number }) => ({ number, why: "", made_at: "" })), ...(Object.keys(unsaved).length ? { unsaved } : {}) });
  const say = { refuses: false, slow: null as Promise<void> | null };
  add({ wide: 40 });
  vi.stubGlobal("fetch", vi.fn(async (path: string, more?: { body: string }) => {
    const given = more ? (JSON.parse(more.body) as Change & { number: number; shown?: number; code?: string }) : null;
    const answer = (data: object) => new Response(JSON.stringify({ ok: true, data }));
    const whole = (): WholeDesign => ({ design: design(), version: versions.at(-1)!, talk: [], busy: false, permission: null });
    if (path === "/api/unsaved") {
      await say.slow;
      asked.push(`keep ${JSON.stringify(given!.sizes)}`);
      unsaved = { [given!.number]: { sizes: given!.sizes, bent: given!.bent } };
      return answer({});
    }
    if (path === "/api/resize") {
      asked.push(`save ${JSON.stringify({ ...given!.sizes, ...given!.bent })} of ${given!.number}`);
      if (say.refuses) return new Response(JSON.stringify({ ok: false, error: { message: "The hole is wider than the tray." } }));
      unsaved = {};
      return answer({ version: add({ ...versions[given!.number - 1]!.sizes, ...given!.sizes }), design: design() });
    }
    if (path === "/api/program") {
      asked.push("draw the code");
      return answer({ version: add({ wide: 40 }), design: design() });
    }
    if (path === "/api/size-lock") {
      asked.push(`lock ${more!.body}`);
      return answer({ design: { ...design(), locked: ["wide"] } });
    }
    if (path === "/api/check") {
      asked.push(`measure ${given!.number}`);
      return answer({ rows: [] });
    }
    if (path === "/api/say") {
      asked.push(`say it about ${given!.shown}`);
      return new Response(`event: begun\ndata: ${JSON.stringify({ design: design() })}\n\nevent: over\ndata: ${JSON.stringify({ design: design(), seconds: 1, next: [] })}\n\n`);
    }
    if (path === "/api/designs/tray") {
      asked.push("open");
      return answer(whole());
    }
    return answer({ ais: [], update: {}, mesh: null });
  }));
  return { asked, say };
}

async function page() {
  const { result } = renderHook(() => {
    const maker = useMaker();
    return { maker, changes: useChanges(maker.now.version), ...useBent(maker.now.version) };
  });
  await act(() => result.current.maker.open("tray"));
  return result;
}
const { letGo } = await import("./live/live");
const bend = (result: Awaited<ReturnType<typeof page>>, to: number) => act(async () => {
  result.current.bend("Arm", to);
  letGo();
});

afterEach(() => {
  vi.restoreAllMocks();
  act(() => forget());
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

it("locks a size on the shown design without saving a version or losing the hand edit", async () => {
  const { asked } = server();
  const result = await page();
  await bend(result, 30);
  asked.length = 0;
  await act(async () => { await result.current.maker.lock("wide", true); });
  expect(asked).toEqual(['lock {"design":"tray","number":1,"name":"wide","locked":true}']);
  expect(result.current.maker.now.design?.locked).toEqual(["wide"]);
  expect(result.current.maker.now.version?.number).toBe(1);
  expect(result.current.changes.unsaved).toBe(true);
});

it("reverts a refused lock and holds back a message sent while it was pending", async () => {
  const { asked } = server();
  const result = await page();
  let refuse!: (error: Error) => void;
  vi.spyOn(api, "sizeLock").mockImplementation(() => new Promise((_resolve, reject) => { refuse = reject; }));
  await act(async () => { void result.current.maker.lock("wide", true); });
  expect(result.current.maker.now.design?.locked).toEqual(["wide"]);
  let sent!: Promise<boolean>;
  await act(async () => { sent = result.current.maker.send("Make it taller", null, []); });
  await act(async () => refuse(new Trouble("This version changed.")));
  expect(await sent).toBe(false);
  expect(asked).not.toContain("say it about 1");
  expect(result.current.maker.now.design?.locked).toBeUndefined();
  expect(result.current.maker.now.trouble).toBe("This version changed.");
});

it("ignores a lock reply to an older view of the same design", async () => {
  server();
  const result = await page();
  const design = result.current.maker.now.design!;
  let finish!: () => void;
  vi.spyOn(api, "sizeLock").mockImplementation(() => new Promise((resolve) => { finish = () => resolve({ design: { ...design, locked: ["wide"] } }); }));
  await act(async () => { void result.current.maker.lock("wide", true); });
  await act(() => result.current.maker.open("tray"));
  await act(async () => finish());
  expect(result.current.maker.now.design?.locked).toBeUndefined();
});

it("saves what was changed before anybody else gets the design: the AI, the look at printing and the code", async () => {
  const { asked } = server();
  const result = await page();
  await bend(result, 30);
  asked.length = 0;
  await act(async () => void (await result.current.maker.send("Wider", null, [])));
  expect(asked).toEqual(['save {"Arm":30} of 1', "say it about 2"]);
  await bend(result, 45);
  asked.length = 0;
  await act(() => result.current.maker.check());
  expect(asked).toEqual(['save {"Arm":45} of 2', "measure 3"]);
  await bend(result, 60);
  asked.length = 0;
  await act(async () => void (await result.current.maker.program("other code")));
  expect(asked).toEqual(['save {"Arm":60} of 3', "draw the code"]);
});

it("makes no version when nothing was changed, and one when two ask at the same time", async () => {
  const { asked } = server();
  const result = await page();
  asked.length = 0;
  expect((await result.current.maker.save())?.number).toBe(1);
  expect(asked).toEqual([]);
  await bend(result, 30);
  asked.length = 0;
  let both: (Version | null)[] = [];
  await act(async () => void (both = await Promise.all([result.current.maker.save(), result.current.maker.save()])));
  expect([asked, both.map((one) => one?.number)]).toEqual([['save {"Arm":30} of 1'], [2, 2]]);
  expect(result.current.changes).toMatchObject({ unsaved: false, undo: undefined });
});

it("measures the version that has just come, and not the one before", async () => {
  const { asked } = server();
  let maker!: ReturnType<typeof useMaker>;
  const Measures = ({ number }: { number: number }) => {
    useEffect(() => void maker.check(), [number]); // like the list of what was measured, which lies deeper in the page
    return null;
  };
  const Page = () => {
    maker = useMaker();
    return maker.now.version ? <Measures number={maker.now.version.number} /> : null;
  };
  render(<Page />);
  await act(() => maker.open("tray"));
  await act(async () => void (await maker.program("other code")));
  expect(asked.filter((one) => one.startsWith("measure"))).toEqual(["measure 1", "measure 2"]);
});

it("measures what is saved when another printer is chosen, and makes no version", async () => {
  const { asked } = server();
  const result = await page();
  await act(() => result.current.maker.check());
  await bend(result, 30);
  asked.length = 0;
  await act(() => result.current.maker.printer({ name: "Bambu Lab A1 mini" }));
  expect(asked).toEqual(["measure 1"]);
  expect(result.current.maker.now.checks).toEqual({ design: "tray", number: 1, rows: [] }); // while it is null, the open list asks for it, and that saves
  expect(result.current.changes.unsaved).toBe(true);
});

it("sends nothing when it can't be saved, says why, and keeps the change", async () => {
  const { asked, say } = server();
  const result = await page();
  await bend(result, 30);
  asked.length = 0;
  say.refuses = true;
  let sent = true;
  await act(async () => void (sent = await result.current.maker.send("Wider", null, [])));
  expect(sent).toBe(false);
  expect(asked).toEqual(['save {"Arm":30} of 1']);
  expect(result.current.maker.now).toMatchObject({ talk: [], working: false, settling: false, trouble: "The hole is wider than the tray." });
  expect(result.current.changes.unsaved).toBe(true);
  await act(async () => void (sent = await result.current.maker.program("other code")));
  expect([sent, asked.at(-1)]).toEqual([false, 'save {"Arm":30} of 1']);
});

it("finds what was left unsaved when the design is opened again, however slowly it was written down", async () => {
  const { asked, say } = server();
  const result = await page();
  let write!: () => void;
  say.slow = new Promise((then) => (write = then));
  await bend(result, 30);
  act(() => result.current.maker.begin()); // they leave at once
  act(() => void result.current.maker.open("tray")); // and come back
  act(() => forget()); // as after the page was loaded again
  asked.length = 0;
  await act(async () => write());
  await waitFor(() => expect(result.current.changes.unsaved).toBe(true));
  expect(asked).toEqual(["keep {}", "open"]);
  expect(result.current.bent).toEqual({ Arm: 30 });
  await act(async () => result.current.changes.undo!());
  expect(result.current.bent).toEqual({});
});
