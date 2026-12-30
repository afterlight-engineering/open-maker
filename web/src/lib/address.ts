/**
 * On a server each design has an address of its own, such as `/build/key-tray`. Then one can save it, go back and forth, and load the page again. Whoever gives the
 * page writes into its first line where it stands (`data-page`). In the app there is one window and no address, and it comes up with the design of the last time.
 */
const page = () => document.documentElement.dataset.page ?? "";

export const hasAddresses = () => page() !== "";

/** The design that stands in the address now. */
export function inTheAddress(): string | null {
  const [below, at] = [`${page()}/`, window.location.pathname];
  return hasAddresses() && at.startsWith(below) ? at.slice(below.length).replace(/\/$/, "") || null : null;
}

/** `instead`: the address was of no use, so nobody should come back to it. */
export function goesTo(design: string | null, instead = false) {
  if (!hasAddresses() || (inTheAddress() === design && !instead)) return;
  window.history[instead ? "replaceState" : "pushState"](null, "", design ? `${page()}/${design}` : page());
}
