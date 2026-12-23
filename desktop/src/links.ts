/** Where a link goes: Open Maker's own pages stay in the window, the web opens in the person's own browser, and anything else goes nowhere. */
export function whereTo(link: string, home: string | null): "here" | "browser" | "nowhere" {
  const url = URL.parse(link);
  if (!url) return "nowhere";
  if (home && url.origin === new URL(home).origin) return "here";
  return url.protocol === "https:" || url.protocol === "mailto:" ? "browser" : "nowhere";
}
