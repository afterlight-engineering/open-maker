import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import type { Message } from "./api/client";
import type { Design, Said, Version } from "./api/types";
import { Chat } from "./components/Chat";
import { BEFORE } from "./lib/first";
import { forgetTyped } from "./lib/typed";
import { forget } from "./live/live";
import { useMaker } from "./state";

const health = { ...BEFORE, verifiedEdits: true, hosted: false, ais: [] };
const design: Design = { id: "plate", title: "Plate", shown: 3, versions: [{ number: 3, why: "First", made_at: "" }], made_at: "" };
const version: Version = { design: design.id, number: 3, ours: true, why: "First", made_at: "", code: "", schema: { width: { value: 40, min: 20, max: 80, step: 1, label: "Width" } }, sizes: { width: 40 }, size_mm: [40, 30, 2], notes: [], mesh: { vertices: [], indices: [], parts: [] } };

function chat(talk: Said[] = []) {
  const onSend = vi.fn(async () => true);
  const props = {
    health, design, talk, shown: 3, ideas: [], working: false, spot: null, permission: null, onSend,
    does: { look: vi.fn(), change: vi.fn(), test: vi.fn() },
    waits: { ones: [], going: false, says: "", elsewhere: null, onChange: vi.fn(), onAway: vi.fn() },
    onSpot: vi.fn(), onSettings: vi.fn(), onAnswer: vi.fn(), onStop: vi.fn(), onShow: vi.fn(), onFold: vi.fn(),
  };
  const view = render(<Chat {...props} />);
  return { ...view, props, onSend };
}

afterEach(() => {
  act(() => forget());
  forgetTyped();
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

it("previews a local edit without any provider configured", async () => {
  const { onSend } = chat();
  const field = screen.getByLabelText("Your message");
  fireEvent.change(field, { target: { value: "preview Widen by 5 mm" } });
  fireEvent.click(screen.getByRole("button", { name: "Edit locally" }));
  expect(field).toHaveValue("/verify preview Widen by 5 mm");
  expect(screen.getByText(/without saving/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Send locally" }));
  await waitFor(() => expect(onSend).toHaveBeenCalledWith("/verify preview Widen by 5 mm"));
});

it("keeps a replacement draft local until regular chat is chosen", () => {
  const { onSend } = chat();
  fireEvent.click(screen.getByRole("button", { name: "Edit locally" }));
  const field = screen.getByLabelText("Your message");
  fireEvent.change(field, { target: { value: "Make it 62 mm wide" } });
  fireEvent.keyDown(field, { key: "Enter" });
  expect(onSend).toHaveBeenCalledWith("/verify Make it 62 mm wide");
});

it("never falls back to regular chat if the server capability disappears", () => {
  const { props, rerender, onSend } = chat();
  const field = screen.getByLabelText("Your message");
  fireEvent.change(field, { target: { value: "/verify Widen by 4mm" } });
  rerender(<Chat {...props} health={{ ...health, verifiedEdits: false }} />);
  expect(screen.getByRole("button", { name: "Send locally" })).toBeDisabled();
  fireEvent.keyDown(field, { key: "Enter" });
  expect(onSend).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Return to regular chat" }));
  expect(field).toHaveValue("Widen by 4mm");
  expect(screen.queryByText("Edit locally")).toBeNull();
});

it("keeps answers local and sends only the missing value", () => {
  const { onSend } = chat([{ who: "ai", ai: "local", text: "", questions: [{ question: "How tall?" }] }]);
  fireEvent.change(screen.getByLabelText(/How tall/), { target: { value: "60 mm" } });
  fireEvent.click(screen.getByRole("button", { name: "Answer locally" }));
  expect(onSend).toHaveBeenCalledWith("/verify 60 mm");
});

it.each(["unsaved", "attachment", "selection", "missing", "hosted", "enabled", "ordinary", "included", "empty"])("routes the intended version with %s context", async (mode) => {
  const posts: Message[] = [];
  const resized = vi.fn();
  const credits = vi.fn();
  const signedIn = mode === "included" || mode === "empty";
  const ais = signedIn ? [{ id: "ours", chosen: true, included: true }] : [];
  vi.stubGlobal("fetch", vi.fn((path: string, more?: RequestInit) => {
    const reply = (data: object) => Promise.resolve(new Response(JSON.stringify({ ok: true, data })));
    if (path === "/api/health") return reply({ ...health, ais, account: signedIn ? { session: "first" } : undefined, left: { share: mode === "empty" ? 0 : 1 }, verifiedEdits: mode !== "missing", hosted: mode === "hosted" });
    if (path === "/api/designs/plate") return reply({ design: mode === "unsaved" ? { ...design, unsaved: { 3: { sizes: { width: 60 }, bent: {} } } } : design, version, talk: [], busy: false, permission: null });
    if (path === "/api/resize") resized();
    if (path === "/api/say") {
      posts.push(JSON.parse(more?.body as string) as Message);
      return Promise.resolve(new Response(`event: begun\ndata: ${JSON.stringify({ design })}\n\nevent: over\ndata: ${JSON.stringify({ design, seconds: 1, next: [] })}\n\n`));
    }
    if (path === "/api/ai/look" && more?.body && JSON.parse(String(more.body)).credits) credits();
    return reply({ ais });
  }));
  const { result } = renderHook(useMaker);
  await waitFor(() => expect(result.current.now.health).toBeTruthy());
  await act(() => result.current.open("plate"));
  const message = mode === "ordinary" || mode === "included" ? "What next?" : "/verify preview Widen by 4 mm";
  await act(async () => {
    await result.current.send(message, mode === "selection" ? { version: 3, revision: "", facing: "front", min: [], max: [], image: "" } : null,
      mode === "attachment" ? [{ id: "a", name: "a", kind: "text", says: "", trouble: "", picture: false }] : []);
  });
  expect(resized).not.toHaveBeenCalled();
  expect(credits).not.toHaveBeenCalled();
  const sent = { design: "plate", shown: 3, message };
  if (mode === "enabled" || mode === "empty") expect(posts).toEqual([{ ...sent, verifiedEdit: true }]);
  else if (mode === "included") expect(posts).toEqual([{ ...sent, session: "first" }]);
  else expect(posts).toEqual(mode === "ordinary" ? [sent] : []);
});

const report = {
  format: 1, design: "plate", revision: 3, state: "current", parent: 1, source: "measured fit", corrected: true,
  sliders: [{ name: "width", proposed: 70, saved: 66 }],
  checks: [{ id: "3/0", metric: "size_x", roles: ["edit", "protected"], unit: "mm", value: 70, min: 70, max: 70 }],
  make: { state: "recorded", slicer: "Test", version: "1", total: 1, printer: "A1", material: "PLA",
    plates: [{ plate: 1, parts: [], seconds: 240, grams: 3.6, supports: true, warnings: 1, delta: { seconds: 120, grams: 0.4 } }] },
};
const response = (data: object) => new Response(JSON.stringify({ ok: true, data }));

it("reviews a verified save without sending a message and closes when adjustment starts", async () => {
  const fetch = vi.fn<(path: string, init: RequestInit) => Promise<Response>>().mockResolvedValue(response(report));
  vi.stubGlobal("fetch", fetch);
  const { props, rerender, onSend } = chat();
  rerender(<Chat {...props} reviewable />);
  fireEvent.click(screen.getByText("Review saved design"));
  expect(await screen.findByText(/Supports on minus off · 120 s · 0.4 g/)).toBeVisible();
  expect(screen.getByText(/Protected ·/)).toBeVisible();
  expect(screen.getByText(/proposed 70 mm · saved 66 mm/)).toBeVisible();
  expect(fetch.mock.calls.map(([path, init]) => [path, JSON.parse(init.body as string)])).toEqual([["/api/verified-review", { design: "plate", shown: 3 }]]);
  expect(onSend).not.toHaveBeenCalled();
  rerender(<Chat {...props} reviewable={false} />);
  expect(screen.queryByText(/Supports on minus/)).toBeNull();
});

it("discards late reviews on a version change and hides them in hosted mode", async () => {
  let finish!: () => void;
  vi.stubGlobal("fetch", () => new Promise<Response>((resolve) => { finish = () => resolve(response(report)); }));
  const { props, rerender } = chat();
  rerender(<Chat {...props} reviewable />);
  fireEvent.click(screen.getByText("Review saved design"));
  rerender(<Chat {...props} reviewable shown={4} />);
  await act(async () => finish());
  expect(screen.queryByText(/Supports on minus/)).toBeNull();
  expect(screen.getByText("Review saved design")).toBeEnabled();
  rerender(<Chat {...props} reviewable health={{ ...health, hosted: true }} />);
  expect(screen.queryByText("Review saved design")).toBeNull();
});

it("does not show a different design's report or turn missing amounts into zero", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(response({ ...report, design: "elsewhere" }))
    .mockResolvedValueOnce(response({ ...report, make: { state: "missing" } })));
  const { props, rerender } = chat();
  rerender(<Chat {...props} reviewable />);
  fireEvent.click(screen.getByText("Review saved design"));
  expect(await screen.findByText(/Couldn’t verify/)).toBeVisible();
  fireEvent.click(screen.getByText("Review saved design"));
  expect(await screen.findByText(/No matching slice/)).toBeVisible();
  expect(screen.queryByText(/0 g/)).toBeNull();
});
