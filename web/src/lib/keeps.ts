const NAMES = ["look", "theme", "themes", "theme-draft", "theme-first"].map((name) => `open-maker.${name}`);
let timer = 0;

/**
 * On a server the look and the theme are kept there as well, so that they are on at once wherever somebody signs in (`public/first.js` puts
 * them on). `data-keeps` in `index.html` says where. Without it nothing leaves this browser.
 */
export function keepThere() {
  const address = document.documentElement.dataset.keeps;
  if (!address) return;
  window.clearTimeout(timer);
  timer = window.setTimeout(() => {
    const kept: Record<string, string> = {};
    for (const name of NAMES) {
      const value = window.localStorage.getItem(name);
      if (value !== null) kept[name] = value;
    }
    void fetch(address, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(kept), keepalive: true }).catch(() => undefined);
  }, 400);
}
