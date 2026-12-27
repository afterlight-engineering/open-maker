import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { useEffect, useState } from "react";
import type { Change, Design, Outside, Version, WholeDesign } from "../api/types";
import { forgetTyped, useTyped } from "../lib/typed";
import { bring, forget } from "../live/live";
import { useMaker } from "../state";
import { useOutside } from "./index";

const wish = { number: 5, design: "hook", title: "Hook", by: "Claude" };

/** Open Maker, which answers a question about news only when `tells` is called. */
function listens() {
  const answers: string[] = [];
  const asked: (number | undefined)[] = [];
  let give: ((news: Outside) => void) | null = null;
  vi.stubGlobal("fetch", vi.fn((_path: string, how: RequestInit) => {
    const given = JSON.parse(how.body as string) as { after?: number; number?: number; went?: boolean };
    const answer = (data: object) => new Response(JSON.stringify({ ok: true, data }));
    if (given.went !== undefined) {
      answers.push(`${given.number}: ${given.went}`);
      return Promise.resolve(answer({}));
    }
    asked.push(given.after);
    return new Promise<Response>((done, stop) => {
      give = (news) => done(answer(news));
      how.signal!.addEventListener("abort", () => stop(new Error("gone")));
    });
  }));
  const tells = async (news: Partial<Outside>) => {
    await waitFor(() => expect(give).not.toBeNull());
    const now = give!;
    give = null;
    await act(async () => now({ at: 5, changed: [], wish: null, ...news }));
  };
  return { answers, asked, tells };
}

function Page({ open = null, middle = false, unsaved = false, words = "", onOpen, onChanged = () => undefined }: { open?: string | null; middle?: boolean; unsaved?: boolean; words?: string; onOpen: (design: string) => Promise<boolean>; onChanged?: (designs: string[]) => void }) {
  const [typed, setTyped] = useState(words);
  useTyped("box:start", typed, setTyped);
  return <>{useOutside({ open, middle, unsaved, onOpen, onChanged }).line}</>;
}

afterEach(() => {
  vi.unstubAllGlobals();
  forgetTyped();
  forget();
});

describe("an agent outside has finished", () => {
  it("and the window goes to its design, once", async () => {
    const { answers, asked, tells } = listens();
    const onOpen = vi.fn(async () => true);
    render(<Page open="tray" onOpen={onOpen} />);
    await tells({ wish });
    await waitFor(() => expect(answers).toEqual(["5: true"]));
    expect(onOpen).toHaveBeenCalledExactlyOnceWith("hook");
    await tells({ at: 6, wish }); // something else happened, and the wish still stands there
    await waitFor(() => expect(asked).toEqual([undefined, 5, 6]));
    expect(onOpen).toHaveBeenCalledOnce();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it.each([["something is being drawn", { middle: true }], ["somebody is writing a message", { words: "Make it" }]])("but it stays where it is while %s, and says so with a button", async (_, more) => {
    const { answers, tells } = listens();
    const onOpen = vi.fn(async () => true);
    render(<Page open="tray" onOpen={onOpen} {...more} />);
    fireEvent.pointerDown(document.body);
    await tells({ wish });
    expect(await screen.findByRole("status")).toHaveTextContent("Claude made “Hook”.");
    expect(answers).toEqual(["5: false"]);
    expect(onOpen).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect(onOpen).toHaveBeenCalledExactlyOnceWith("hook");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("and it goes there all the same when nobody has touched it yet: the words are those of the last time", async () => {
    const { answers, tells } = listens();
    const onOpen = vi.fn(async () => true);
    render(<Page open="tray" middle words="Make it" onOpen={onOpen} />);
    await tells({ wish });
    await waitFor(() => expect(answers).toEqual(["5: true"]));
    expect(onOpen).toHaveBeenCalledExactlyOnceWith("hook");
  });

  it("and its design is on the screen already: nothing moves, also while somebody writes there", async () => {
    const { answers, tells } = listens();
    const onOpen = vi.fn(async () => true);
    const { rerender } = render(<Page open="hook" words="And now" middle onOpen={onOpen} />);
    await tells({ wish });
    await waitFor(() => expect(answers).toEqual(["5: true"]));
    rerender(<Page open="hook" unsaved onOpen={onOpen} />);
    await tells({ at: 9, wish: { ...wish, number: 9 } });
    expect(await screen.findByRole("status")).toHaveTextContent("Claude made “Hook”."); // what was moved by hand stays there
    expect(answers).toEqual(["5: true", "9: false"]);
    expect(onOpen).not.toHaveBeenCalled();
  });

  it("and it can't be opened: then nobody says that it was", async () => {
    const { answers, tells } = listens();
    render(<Page onOpen={async () => false} />);
    await tells({ wish });
    await waitFor(() => expect(answers).toEqual(["5: null"])); // and nobody hears that somebody is in the middle of something
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("and it stays while somebody types a new name, or dictates", async () => {
    const { answers, tells } = listens();
    const onOpen = vi.fn(async () => true);
    render(<><input aria-label="Name" defaultValue="Tray" /><Page open="tray" onOpen={onOpen} /></>);
    const name = screen.getByRole<HTMLInputElement>("textbox", { name: "Name" });
    act(() => name.focus());
    fireEvent.pointerDown(name);
    await tells({ wish: { ...wish, number: 4 } }); // it only stands in there
    await waitFor(() => expect(answers).toEqual(["4: true"]));
    fireEvent.input(name, { target: { value: "Tray for pe" } });
    await tells({ at: 6, wish });
    await waitFor(() => expect(answers).toEqual(["4: true", "5: false"]));
  });
});

it("asks again after a while when nobody answers, and a tab behind others doesn't ask", async () => {
  vi.useFakeTimers();
  const fetch = vi.fn(async () => Promise.reject(new Error("nobody")));
  vi.stubGlobal("fetch", fetch);
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  const { unmount } = render(<Page onOpen={async () => true} />);
  await act(() => vi.advanceTimersByTimeAsync(100));
  expect(fetch).toHaveBeenCalledTimes(1);
  hidden.mockReturnValue(true);
  await act(() => vi.advanceTimersByTimeAsync(20_000));
  expect(fetch).toHaveBeenCalledTimes(1);
  hidden.mockReturnValue(false);
  await act(async () => void document.dispatchEvent(new Event("visibilitychange")));
  expect(fetch).toHaveBeenCalledTimes(2);
  unmount();
  await act(() => vi.advanceTimersByTimeAsync(20_000));
  expect(fetch).toHaveBeenCalledTimes(2);
  hidden.mockRestore();
  vi.useRealTimers();
});

describe("the open design goes on by itself", () => {
  const version = (number: number, wide: number): Version => ({ design: "hook", number, size_mm: [1, 1, 1], sizes: { wide }, schema: { wide: { value: 26, min: 10, max: 60, step: 1, label: "Width" } }, notes: [], code: "", ours: true, why: "", made_at: "", mesh: { vertices: [], indices: [] } });
  const design = (versions: number): Design => ({ id: "hook", title: "Hook", made_at: "", shown: versions, versions: Array.from({ length: versions }, (_, at) => ({ number: at + 1, why: "", made_at: "" })) });
  const two: WholeDesign = { design: design(2), version: version(2, 26), talk: [], busy: false, permission: null };
  const three: WholeDesign = { ...two, design: design(3), version: version(3, 31), talk: [{ who: "you", text: "Make it 5 mm wider." }, { who: "ai", text: "Made by Claude", versions: [3] }], busy: true };

  async function opened(unsaved: Change | null) {
    let there = two;
    vi.stubGlobal("fetch", vi.fn(async (path: string) => new Response(JSON.stringify({ ok: true, data: path === "/api/designs/hook" ? there : { ais: [], update: {} } }))));
    const { result } = renderHook(() => {
      const maker = useMaker();
      const { open } = maker;
      useEffect(() => void open("hook"), []); // eslint-disable-line react-hooks/exhaustive-deps -- once
      return maker;
    });
    await waitFor(() => expect(result.current.now.version?.number).toBe(2));
    if (unsaved) act(() => bring(two.version!, unsaved));
    there = three;
    await act(() => result.current.follow("hook"));
    return result.current.now;
  }

  it("with its new version, and what was asked for in the chat", async () => {
    const now = await opened(null);
    expect([now.version?.number, now.version?.sizes["wide"], now.working]).toEqual([3, 31, true]);
    expect(now.talk.at(-1)?.versions).toEqual([3]);
  });

  it("but what somebody changed by hand and hasn't saved stays on the screen", async () => {
    const now = await opened({ sizes: { wide: 40 }, bent: {} });
    expect([now.version?.number, now.design?.versions.length]).toEqual([2, 3]);
    expect(now.talk.at(-1)?.versions).toEqual([3]);
  });
});
