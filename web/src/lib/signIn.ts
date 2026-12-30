import { useSyncExternalStore } from "react";
import type { Health } from "../api/types";

/** Only messages for the signed-in local provider belong to its current session. */
export const creditSession = (health: Health | null) => health?.ais.some((ai) => ai.chosen && ai.included) ? health.account?.session : undefined;

export const canSignIn = (health: Health | null) => !!health && !health.hosted && !health.account && health.ais?.some((one) => one.included);


/** The screen for signing in to Open Maker (`components/SignIn.tsx`). It opens from every place where our AI is named, so it isn't handed down through all of them. */
let open = false;
const hearing = new Set<() => void>();

function set(now: boolean) {
  open = now;
  for (const tell of hearing) tell();
}
export const opensSignIn = () => set(true);
export const shutsSignIn = () => set(false);

const listen = (tell: () => void) => (hearing.add(tell), () => void hearing.delete(tell));
export const useSignIn = () => useSyncExternalStore(listen, () => open);
