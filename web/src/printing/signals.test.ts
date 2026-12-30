import { ask } from "../api/client";

it("stops reading superseded layer data", async () => {
  const controller = new AbortController();
  const get = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json({ ok: true, data: {} }));
  try {
    await ask("/api/printing?preview=job", undefined, controller.signal);
    controller.abort();
    expect(get.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
  } finally {
    get.mockRestore();
  }
});
