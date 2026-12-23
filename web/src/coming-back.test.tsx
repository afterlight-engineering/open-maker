import { act, renderHook, waitFor } from "@testing-library/react";
import type { Design, Version, WholeDesign } from "./api/types";
import { useMaker } from "./state";

const design = (id: string, versions: number): Design => ({ id, title: id, made_at: "", shown: versions, versions: Array.from({ length: versions }, (_, at) => ({ number: at + 1, why: "", made_at: "" })) });
const version = (id: string, number: number): Version => ({ design: id, number, size_mm: [1, 1, 1], sizes: {}, schema: {}, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } });
const whole = (id: string, versions: number, more: Partial<WholeDesign> = {}): WholeDesign => ({ design: design(id, versions), version: versions ? version(id, versions) : null, talk: [], busy: false, permission: null, ...more });

it("shows the newest version to whoever comes back while it is being drawn", async () => {
  let stream!: ReadableStreamDefaultController<Uint8Array>;
  const tell = (kind: string, data: object) => stream.enqueue(new TextEncoder().encode(`event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`));
  const answer = (data: object) => new Response(JSON.stringify({ ok: true, data }));
  let stand = whole("stand", 1, { busy: true, talk: [{ who: "you", text: "Taller" }, { who: "ai", text: "" }] });
  let slowly: ((answer: Response) => void) | null = null;
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path === "/api/say") return new Response(new ReadableStream<Uint8Array>({ start: (to) => void (stream = to) }));
    if (path === "/api/designs/tray") return answer(whole("tray", 1));
    if (path !== "/api/designs/stand") return answer({ ais: [], update: {} });
    if (slowly) return answer(stand);
    return new Promise<Response>((done) => (slowly = done)); // the first answer takes a while: a shape is large
  }));

  const { result } = renderHook(useMaker);
  await act(() => result.current.open("tray"));
  act(() => result.current.begin());
  act(() => void result.current.send("A phone stand", null, []));
  await waitFor(() => expect(stream).toBeDefined());
  await act(async () => tell("begun", { design: design("stand", 1) }));
  await act(() => result.current.open("tray")); // they leave

  act(() => void result.current.open("stand")); // and come back, and the server says how far it is
  await waitFor(() => expect(slowly).not.toBeNull());
  const asItWas = answer(stand);
  await act(async () => tell("version", { design: design("stand", 2), version: version("stand", 2) })); // at this very moment it is finished
  stand = whole("stand", 2, { talk: [{ who: "you", text: "Taller" }, { who: "ai", text: "Here it is.", versions: [2] }] });
  await act(async () => slowly!(asItWas));
  await act(async () => {
    tell("over", { design: design("stand", 2), seconds: 1, next: [] });
    stream.close();
  });

  await waitFor(() => expect(result.current.now.version?.number).toBe(2), { timeout: 3000 });
  await waitFor(() => expect(result.current.now.working).toBe(false), { timeout: 3000 });
  expect(result.current.now.talk.at(-1)?.text).toBe("Here it is.");
  vi.unstubAllGlobals();
});
