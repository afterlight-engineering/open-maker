import { pictureOf } from "./picture";

const later = (ms: number) => vi.advanceTimersByTimeAsync(ms);
beforeEach(() => void vi.useFakeTimers());
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/** What a design looks like is asked for here, and drawn on this computer. Nothing can be drawn in these tests, so only the asking is looked at. */
function server(says: (path: string, time: number) => number | null) {
  const asked: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    asked.push(path.split("/")[3]!);
    const status = says(path, asked.filter((one) => path.includes(one)).length);
    if (status === null) throw new Error("nobody");
    return new Response(null, { status });
  }));
  return asked;
}

it("a design that the server can't show now is asked for again, and holds up no other", async () => {
  const asked = server((path, time) => (path.includes("hook") ? [503, null, 429, 404][time - 1]! : 404));
  const done: string[] = [];
  for (const one of ["hook", "tray"]) void pictureOf(one, 1, "").then(() => done.push(one));
  await later(0);
  expect([asked, done]).toEqual([["hook", "tray"], ["tray"]]);
  await later(1000);
  await later(3000);
  expect(done).toEqual(["tray"]);
  await later(8000);
  expect([asked, done]).toEqual([["hook", "tray", "hook", "hook", "hook"], ["tray", "hook"]]);
});

it("and when it never can, that is an answer, too", async () => {
  const asked = server(() => 500);
  const done = vi.fn();
  void pictureOf("cup", 1, "").then(done);
  await later(11_999);
  expect(done).not.toHaveBeenCalled();
  await later(1);
  expect(done).toHaveBeenCalledExactlyOnceWith("");
  expect(asked).toHaveLength(4);
});
