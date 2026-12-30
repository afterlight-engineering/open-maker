import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { Health } from "../api/types";
import { canSignIn, shutsSignIn, useSignIn } from "../lib/signIn";
import { creditsOf } from "../lib/credits";
import { useEscape } from "../lib/keyboard";
import { useMe } from "../lib/me";
import { APP_PRICING } from "../shell/places";
import { said } from "../state";
import { CreditActions } from "./Credits";
import { Icon, OpenMaker } from "./Icon";
import { inCredits } from "./PickIncluded";
import "./sign-in.css";

const Google = () => (
  <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
  </svg>
);

const EACH = 1000;
const external = { target: "_blank", rel: "noopener noreferrer" };

/** What goes where, said before anything goes. Settings says the same under "What leaves this computer". */
export const GOES = "It works on our server. What you write, the files and pictures you add, the design you’re working on with its chat, and what your AI should always know go there, and on to the maker of the model that answers. All your other designs stay on this computer.";

const SKIPPED = "open-maker.skipped-welcome";

/** Decide once, on the first local health response. A refresh or signing out mustn't interrupt a design. */
export function LocalSignIn({ health, onDone }: { health: Health; onDone: () => Promise<unknown> }) {
  const manual = useSignIn();
  const [welcome, setWelcome] = useState(() => {
    if (!canSignIn(health)) return false;
    try { return !sessionStorage.getItem(SKIPPED); } catch { return true; }
  });
  const close = () => {
    if (welcome) {
      try { sessionStorage.setItem(SKIPPED, "1"); } catch { /* Still dismissed in this window. */ }
      setWelcome(false);
    }
    shutsSignIn();
  };
  return welcome || manual ? <SignIn welcome={welcome} onDone={onDone} onClose={close} /> : null;
}

interface SignInProps {
  welcome?: boolean;
  onDone: () => Promise<unknown>;
  onClose: () => void;
}

function Screen({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEscape(close);
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  useEffect(() => {
    const el = dialog.current!;
    (el.querySelector("input") ?? el.querySelector("h1"))?.focus();
  }, [title]);
  return (
    <dialog className="sign-in" ref={dialog} aria-label={title} onCancel={(event) => { event.preventDefault(); close(); }}>
      <div className="sign-in-body">
        <header><b><OpenMaker /> Open Maker</b><button type="button" aria-label="Close" onClick={close}><Icon name="close" /></button></header>
        <section>
          <h1 tabIndex={-1}>{title}</h1>
          {children}
        </section>
        <footer><a href={APP_PRICING} {...external}>Plans and credits</a><a href="https://open-maker.app/privacy" {...external}>Privacy</a><a href="https://open-maker.app/terms" {...external}>Terms</a></footer>
      </div>
      <aside>
        <svg aria-hidden="true" viewBox="-12.2 -12.2 24.4 24.4">
          <circle r="11.7" fill="none" stroke="#fff1c7" />
          <circle r="8.5" fill="none" stroke="#ffe9a8" strokeWidth="3" />
          <circle r="7" fill="#ffc21a" />
        </svg>
        <b>Afterlight <span>Engineering</span></b>
      </aside>
    </dialog>
  );
}

/** Email stays in this window. The browser can also approve this app using an existing session or Google. */
export function SignIn({ onDone, onClose, welcome = false }: SignInProps) {
  const [step, setStep] = useState<"welcome" | "email" | "code" | "browser" | "done">(welcome ? "welcome" : "email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [trouble, setTrouble] = useState("");
  const [address, setAddress] = useState("");
  const [lasts, setLasts] = useState(true);
  const [busy, setBusy] = useState(false);
  const [resent, setResent] = useState(false);
  const closed = useRef(false);
  const close = () => {
    closed.current = true;
    if (busy || step === "browser" || step === "code") void api.stopSigningIn().catch(() => undefined);
    onClose();
  };
  const request = async (kind: "email" | "code" | "browser" | "google") => {
    if (busy) return;
    setBusy(true);
    setTrouble("");
    setResent(false);
    try {
      const browser = kind === "browser" || kind === "google";
      const now = browser ? await api.signIn(kind === "google") : await api.signInByEmail(email.trim(), kind === "code" ? code : undefined);
      if (closed.current) return;
      if (now.trouble) {
        setTrouble(now.trouble);
      } else if (browser && now.address) {
        setAddress(now.address);
        setStep("browser");
      } else if (kind === "email" && now.waits) {
        setCode("");
        setResent(step === "code");
        setStep("code");
      } else if (now.signed_in) {
        setLasts(now.lasts);
        await onDone();
        setStep("done");
      } else {
        setTrouble("Sign-in stopped. Please try again.");
      }
    } catch (error) {
      setTrouble(said(error));
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    if (step !== "browser") return;
    let here = true;
    const timer = window.setInterval(() => void api.signingIn().then(async (now) => {
      if (!here || (now.waits && !now.signed_in)) return;
      window.clearInterval(timer);
      setTrouble(now.trouble);
      setLasts(now.lasts);
      if (now.signed_in) await onDone().catch(() => undefined);
      if (here) setStep(now.signed_in ? "done" : "email");
    }, () => undefined), EACH);
    return () => {
      here = false;
      window.clearInterval(timer);
    };
  }, [step, onDone]);

  if (step === "welcome") return (
    <Screen title="Welcome to Open Maker" close={close}>
      <p>Describe what you want to make and turn it into a 3D design. Sign in for free credits in your first month, or skip to use your own AI.</p>
      <button className="primary" type="button" onClick={() => setStep("email")}>Get started</button>
      <button className="plain" type="button" onClick={close}>Skip for now</button>
    </Screen>
  );

  const titles = { email: "Sign in to Open Maker", code: "Check your email", browser: "Go on in your browser", done: "You’re signed in" };
  return (
    <Screen title={titles[step]} close={close}>
      {step === "done" ? <Done lasts={lasts} onClose={close} /> : step === "browser" ? (
        <>
          <p>Finish signing in and choose <b>Open the app</b>. This window will update automatically.</p>
          <a className="primary" href={address} {...external}>Open the page again</a>
          <button className="plain" type="button" onClick={close}>Cancel</button>
        </>
      ) : (
        <>
          {step === "email" ? (
            <>
              <p>New accounts get <b>free credits</b> for the first 30 days.</p>
              <button className="alternate" type="button" onClick={() => void request("google")} disabled={busy}><Google /> Continue with Google</button>
              <div className="either">or</div>
            </>
          ) : <p>Enter the eight-digit code we sent to <b>{email}</b>. It expires in 10 minutes.</p>}
          <form onSubmit={(event) => { event.preventDefault(); void request(step); }}>
            {step === "email" ? (
              <label>Email address<input key="email" type="email" autoComplete="email" autoCapitalize="none" spellCheck={false} placeholder="you@example.com" required maxLength={200} readOnly={busy} value={email} onChange={(event) => setEmail(event.target.value)} /></label>
            ) : (
              <label>Verification code<input key="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{8}" placeholder="0000 0000" required readOnly={busy} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 8))} /></label>
            )}
            {trouble ? <p className="red" role="alert">{trouble}</p> : resent ? <p role="status">A new code is on its way.</p> : null}
            <button className="primary" type="submit" disabled={busy}>{busy ? "Please wait…" : step === "email" ? "Continue with email" : "Verify and sign in"}</button>
          </form>
          {step === "email" ? (
            <>
              <small>We’ll email you a code. No password needed.</small>
              <button className="browser" type="button" onClick={() => void request("browser")} disabled={busy}>Continue in browser <span aria-hidden="true">↗</span></button>
              {welcome ? <button className="plain" type="button" onClick={close}>Skip for now</button> : null}
              <details><summary>What does Open Maker receive?</summary><p>{GOES}</p></details>
            </>
          ) : (
            <div className="again">
              <button type="button" disabled={busy} onClick={() => void request("email")}>Resend code</button>
              <button type="button" disabled={busy} onClick={() => { void api.stopSigningIn().catch(() => undefined); setStep("email"); setCode(""); setResent(false); setTrouble(""); }}>Change email</button>
            </div>
          )}
        </>
      )}
    </Screen>
  );
}

function Done({ lasts, onClose }: { lasts: boolean; onClose: () => void }) {
  const me = useMe();
  const all = creditsOf(me, undefined).filter((one) => one.left > 0);
  const name = me?.called || me?.name;
  return (
    <>
      <p>{name ? `Hello ${name}. ` : ""}Your credits work here and on the web.</p>
      {all.length ? <ul>{all.map((one) => <li key={one.name}><b>{one.name}</b> <span>{inCredits(one.left)}{one.ends ? ` · ${one.ends}` : ""}</span></li>)}</ul> : null}
      {lasts ? null : <p className="hint">This sign-in lasts until you close the app.</p>}
      <button type="button" className="primary" onClick={onClose}>Start designing</button>
      <CreditActions href={APP_PRICING} />
    </>
  );
}
