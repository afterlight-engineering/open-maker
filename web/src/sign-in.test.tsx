import { act, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AboutAI, Health, SigningIn } from "./api/types";
import { PickAI } from "./components/PickAI";
import { LocalSignIn, SignIn } from "./components/SignIn";
import { WhyNot } from "./components/WhyNot";
import { YourAI } from "./components/YourAI";
import { askAgain, asksAt, forgetMe, useMe } from "./lib/me";
import { opensSignIn, shutsSignIn, useSignIn } from "./lib/signIn";
import { useMaker } from "./state";
import { AccountRow } from "./shell/Account";

const ours: AboutAI = { id: "open-maker", name: "Open Maker", chosen: true, included: true, state: "signed_out", says: "Sign in to use it." };
const claude: AboutAI = { id: "claude-code", name: "Claude Code", chosen: true, tried: true, state: "ready", says: "", models: [] };
const does = { look: vi.fn(() => Promise.resolve()), change: vi.fn(() => Promise.resolve()), test: vi.fn(() => Promise.resolve()) };
const health = { ais: [ours], account: { out: "https://open-maker.app/account", me: "/api/me" } } as unknown as Health;
const me = { name: "Anaya Rao", called: "Anaya", plan: "Maker", again: "26 January", sells: true, credits: [{ name: "Monthly plan", left: 1340, of: 1440, until: 1, free: false }] };

// jsdom has the element, but no modal implementation. The desktop flow also runs in Chromium.
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
}

let now: SigningIn;
const asked: string[] = [];
beforeEach(() => {
  vi.clearAllMocks();
  asked.length = 0;
  now = { signed_in: false, waits: true, trouble: "", lasts: true };
  vi.stubGlobal("fetch", vi.fn(async (path: string, how?: RequestInit) => {
    asked.push(`${how?.body ? "POST" : "GET"} ${path} ${typeof how?.body === "string" ? how.body : ""}`.trim());
    const data = path === "/api/me" ? me : path === "/api/sign-in" && how?.body === '{"do":"google"}' ? { ...now, address: "https://open-maker.app/-/app/sign-in?x", opened: true } : now;
    return new Response(JSON.stringify({ ok: true, data }));
  }));
});
afterEach(() => {
  act(() => { shutsSignIn(); asksAt(undefined); });
  forgetMe();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function Open() {
  return <output>{useSignIn() ? "open" : "shut"}</output>;
}
const isOpen = () => document.querySelector("output")?.textContent === "open";

describe("the first window on this computer", () => {
  const local = { ...health, account: undefined };
  afterEach(() => sessionStorage.clear());

  it("opens with Get started and allows skipping through to the workspace", async () => {
    const gate = <LocalSignIn health={local} onDone={vi.fn()} />;
    const { unmount } = render(gate);
    expect(screen.getByRole("dialog", { name: "Welcome to Open Maker" })).toBeVisible();
    expect(screen.getByRole("dialog")).toHaveTextContent("free credits in your first month");
    await userEvent.click(screen.getByText("Get started"));
    expect(screen.getByLabelText("Email address")).toHaveFocus();
    await userEvent.click(screen.getByText("Skip for now"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(asked).toEqual([]);
    unmount();
    render(gate);
    expect(screen.queryByRole("dialog")).toBeNull();
    act(opensSignIn);
    expect(screen.getByRole("dialog", { name: "Sign in to Open Maker" })).toBeVisible();
  });

  it("skips directly without starting authentication and stays closed after refresh", async () => {
    const { rerender } = render(<LocalSignIn health={local} onDone={vi.fn()} />);
    await userEvent.click(screen.getByText("Skip for now"));
    rerender(<LocalSignIn health={{ ...local }} onDone={vi.fn()} />);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(asked).toEqual([]);
  });

  it("leaves signed-in sessions, hosted users and installations without Open Maker alone", () => {
    for (const current of [health, { ...local, hosted: true }, { ...local, ais: [claude] }]) {
      const { unmount, rerender } = render(<LocalSignIn health={current} onDone={vi.fn()} />);
      expect(screen.queryByRole("dialog")).toBeNull();
      rerender(<LocalSignIn health={local} onDone={vi.fn()} />);
      expect(screen.queryByRole("dialog")).toBeNull();
      unmount();
    }
  });
});

describe("signing in to Open Maker", () => {
  it("checks a code in the same screen, retries a typo and never opens a browser", async () => {
    const onDone = vi.fn(() => Promise.resolve());
    const onClose = vi.fn();
    render(<SignIn onDone={onDone} onClose={onClose} />);
    const email = screen.getByLabelText("Email address");
    expect(email).toHaveFocus();
    expect(screen.getByRole("dialog")).toHaveTextContent("Your first month includes free credits.");
    const art = screen.getByRole("dialog").querySelector("aside");
    expect(art?.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(art?.querySelector("img")).toBeNull();
    expect(art).toHaveTextContent("Afterlight Engineering");
    expect(art?.querySelectorAll("path").length).toBeGreaterThan(4);
    await userEvent.type(email, "anaya@example.com{Enter}");
    const code = await screen.findByLabelText("Verification code");
    expect(code).toHaveFocus();
    expect(screen.getByText(/Enter the eight-digit code/)).toBeVisible();
    expect(asked).toEqual(['POST /api/sign-in {"do":"email","email":"anaya@example.com"}']);
    now = { ...now, trouble: "That code is incorrect." };
    await userEvent.type(code, "0000 0001{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("incorrect");
    expect(onDone).not.toHaveBeenCalled();
    now = { ...now, trouble: "", signed_in: true, waits: false };
    await userEvent.clear(code);
    await userEvent.type(code, "0012 3456{Enter}");
    expect(asked.at(-1)).toContain('"code":"00123456"');
    await userEvent.click(await screen.findByText("Start designing"));
    expect(onDone).toHaveBeenCalledOnce();
    expect(onClose).toHaveBeenCalledOnce();
  });

  it("can resend a code or change the email before signing in", async () => {
    render(<SignIn onDone={vi.fn()} onClose={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Email address"), "anaya@example.com{Enter}");
    await userEvent.click(await screen.findByText("Resend code"));
    expect(await screen.findByRole("status")).toHaveTextContent("new code");
    await userEvent.click(screen.getByText("Change email"));
    expect(asked.at(-1)).toContain('"do":"stop"');
    expect(screen.getByLabelText("Email address")).toHaveValue("anaya@example.com");
  });

  it("offers Google directly above email and waits for browser approval", async () => {
    render(<SignIn onDone={vi.fn()} onClose={vi.fn()} />);
    const google = screen.getByRole("button", { name: "Continue with Google" });
    expect(google.compareDocumentPosition(screen.getByLabelText("Email address")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await userEvent.click(google);
    expect(asked[0]).toBe('POST /api/sign-in {"do":"google"}');
    expect(await screen.findByRole("dialog", { name: "Go on in your browser" })).toBeVisible();
  });

  it("links to privacy and waits for Google to finish in the browser", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const onDone = vi.fn(() => { act(() => asksAt("/api/me")); return Promise.resolve(); });
    render(<SignIn onDone={onDone} onClose={vi.fn()} />);
    expect(screen.getByRole("link", { name: "Privacy" })).toHaveAttribute("href", "https://open-maker.app/privacy");
    expect(screen.queryByText("What does Open Maker receive?")).toBeNull();
    expect(screen.queryByText(/Continue in browser|email you a code|eight-digit code/)).toBeNull();
    expect(asked).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));
    expect(await screen.findByRole("dialog", { name: "Go on in your browser" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Open the page again" })).toHaveAttribute("href", "https://open-maker.app/-/app/sign-in?x");
    await act(() => vi.advanceTimersByTimeAsync(1100));
    expect(onDone).not.toHaveBeenCalled();
    now = { ...now, signed_in: true, waits: false };
    await act(() => vi.advanceTimersByTimeAsync(1100));
    expect(await screen.findByRole("button", { name: "Start designing" })).toBeVisible();
    expect(screen.queryByRole("link", { name: /Buy credits|Upgrade/ })).toBeNull();
    expect(await screen.findByRole("dialog", { name: "You’re signed in" })).toHaveTextContent("Hello Anaya. Your credits work here and on the web.Maker plan 1,340 credits · Renews 26 January");
    expect(onDone).toHaveBeenCalledOnce();
  });

  it("says why it didn't work, and can be tried again", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<SignIn onDone={vi.fn()} onClose={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));
    now = { ...now, waits: false, trouble: "Open Maker could not be reached. Are you online? Then please try again." };
    await act(() => vi.advanceTimersByTimeAsync(1100));
    expect(await screen.findByRole("alert")).toHaveTextContent("Are you online?");
    expect(screen.getByRole("button", { name: "Continue with Google" })).toBeEnabled();
  });

  it("ends it when somebody goes away in the middle", async () => {
    const onClose = vi.fn();
    render(<SignIn onDone={vi.fn()} onClose={onClose} />);
    await userEvent.click(screen.getByRole("button", { name: "Continue with Google" }));
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledOnce();
    expect(asked.at(-1)).toBe('POST /api/sign-in {"do":"stop"}');
  });

  it("shows Open Maker first with and without other providers", async () => {
    const { rerender } = render(<><Open /><PickAI ais={[{ ...ours, chosen: false }, claude]} does={does} onSettings={vi.fn()} /></>);
    await userEvent.click(screen.getByRole("button", { name: "Your AI" }));
    const rows = () => within(screen.getByRole("group", { name: "Your AI" })).getAllByRole("button").map((one) => one.querySelector("b")?.textContent);
    expect(rows()).toEqual(["Open Maker", "Claude Code", "Add another AI"]);
    rerender(<><Open /><PickAI ais={[{ ...ours, state: "ready", chosen: false }, claude]} does={does} onSettings={vi.fn()} /></>);
    expect(rows()).toEqual(["Open Maker", "Claude Code", "Add another AI"]);
    expect(within(screen.getByRole("group", { name: "Your AI" })).getByRole("button", { pressed: true })).toHaveTextContent("Claude Code");
    rerender(<><Open /><PickAI ais={[ours]} does={does} onSettings={vi.fn()} /></>);
    expect(rows()).toEqual(["Open Maker", "Use your own AI"]);
    await userEvent.click(within(screen.getByRole("group", { name: "Your AI" })).getByText("Open Maker"));
    expect(isOpen()).toBe(true);
  });

  it("shows Open Maker first in settings even when another AI is in use", () => {
    render(<YourAI health={{ ...health, ais: [claude, { ...ours, chosen: false }] }} does={does} onChanged={vi.fn()} onLooksUp={vi.fn()} />);
    expect(screen.getByRole("region", { name: "In use" }).previousElementSibling).toHaveTextContent("Open MakerWorks at once. Free to start.Sign in");
    expect(screen.getByRole("region", { name: "In use" })).toHaveTextContent("Claude Code");
  });

  it("says what helps when nobody is signed in, and when the credits are used up", async () => {
    const onSettings = vi.fn();
    const { rerender } = render(<><Open /><WhyNot health={health} does={does} onSettings={onSettings} /></>);
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(isOpen()).toBe(true);
    act(() => asksAt("/api/me"));
    rerender(<WhyNot health={{ ...health, ais: [{ ...ours, state: "ready" }], left: { share: 0 } } as Health} does={does} onSettings={onSettings} />);
    const upgrade = await screen.findByRole("link", { name: "Upgrade plan" });
    expect(upgrade).toHaveClass("strong");
    const buy = screen.getByRole("link", { name: "Buy credits" });
    expect(screen.getAllByRole("link")).toEqual([upgrade, buy]);
    for (const link of [upgrade, buy]) {
      expect(link).toHaveAttribute("href", "https://open-maker.app/pricing");
      expect(link).toHaveAttribute("target", "_blank");
    }
    await userEvent.click(screen.getByRole("button", { name: "Use your own AI" }));
    expect(onSettings).toHaveBeenCalledOnce();
  });
});

it("in the app the row at the end leads to our website, and signing out keeps the window", async () => {
  const onSignedOut = vi.fn();
  act(() => asksAt("/api/me"));
  render(<AccountRow health={health} onSettings={vi.fn()} onGone={vi.fn()} onSignedOut={onSignedOut} />);
  expect(await screen.findByText("Anaya")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Your account" }));
  expect(screen.getByRole("link", { name: "Account" })).toHaveAttribute("href", "https://open-maker.app/account");
  expect(screen.queryByRole("link", { name: "Buy credits" })).toBeNull();
  expect(screen.getByRole("link", { name: "Upgrade" })).toHaveAttribute("href", "https://open-maker.app/pricing");
  expect(screen.queryByText("Get the app")).toBeNull();
  for (const one of screen.getAllByRole("link")) expect(one).toHaveAttribute("target", "_blank");
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await waitFor(() => expect(onSignedOut).toHaveBeenCalledOnce());
  expect(asked).toContain("POST /api/sign-out {}");
});

it("forgets who was signed in as soon as nobody is", async () => {
  const Who = () => <p>{useMe()?.called ?? "nobody"}</p>;
  render(<Who />);
  expect(screen.getByText("nobody")).toBeInTheDocument();
  act(() => asksAt("/api/me"));
  expect(await screen.findByText("Anaya")).toBeInTheDocument();
  act(() => asksAt(undefined));
  expect(screen.getByText("nobody")).toBeInTheDocument();
});

it("retries a missing profile after reconnecting and clears it when the sign-in changes", async () => {
  const Who = () => <p>{useMe()?.called ?? "nobody"}</p>;
  render(<Who />);
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ ok: true, data: null }));
  await act(async () => asksAt("/api/me", "first"));
  expect(screen.getByText("nobody")).toBeVisible();
  act(askAgain);
  expect(await screen.findByText("Anaya")).toBeVisible();
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ ok: true, data: null }));
  await act(async () => asksAt("/api/me", "second"));
  expect(screen.getByText("nobody")).toBeVisible();
});

it("drops Open Maker credit warnings when choosing a personal provider and checks again on return", async () => {
  const ready = { ...ours, state: "ready" as const };
  let chosen = ready.id;
  let credits = 0;
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    if (path === "/api/ai") chosen = (JSON.parse(String(init?.body)) as { id: string }).id;
    const ais = [ready, claude].map((ai) => ({ ...ai, chosen: ai.id === chosen }));
    const left = chosen === ready.id ? { share: credits } : undefined;
    const data = path === "/api/health" ? { ...health, ais, left, update: {} } : { ais, designs: [], roots: [] };
    return Response.json({ ok: true, data });
  }));
  const { result } = renderHook(() => useMaker());
  await waitFor(() => expect(result.current.now.health?.left?.share).toBe(0));
  await act(async () => result.current.ai.change({ id: claude.id }));
  expect(result.current.now.health?.left).toBeUndefined();
  credits = 0.5;
  await act(async () => result.current.ai.change({ id: ready.id }));
  await waitFor(() => expect(result.current.now.health?.left?.share).toBe(0.5));
});
