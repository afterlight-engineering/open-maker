/** What stands beside the list. "make" is the start page, or a design with its chat. */
export type Place = "make" | "designs" | "print" | "plugins" | "community";

/** The parts of the settings, as they stand in their own list: what one does every day, what belongs to this window, and what there is to know. */
export const PARTS = [
  [["ai", "Your AI"], ["workshop", "My workshop"], ["programs", "Programs"]],
  [["designs", "Folder"], ["look", "Themes"], ["notices", "Notifications"], ["keyboard", "Keyboard"]],
  [["updates", "Updates"], ["leaves", "What leaves this computer"], ["about", "About"]],
] as const;
export type Section = (typeof PARTS)[number][number][0];
/** On a server there is no folder to look into, nothing to install, and nothing to bring up to date. And two parts have another name there. */
const NOT_THERE: Section[] = ["designs", "programs", "updates"];
const THERE: Partial<Record<Section, string>> = { ai: "Usage", leaves: "Storage" };
export const partsOf = (hosted: boolean): (readonly [Section, string])[][] =>
  PARTS.map((group) => group.filter(([id]) => !hosted || !NOT_THERE.includes(id)).map(([id, name]) => [id, (hosted && THERE[id]) || name] as const)).filter((group) => group.length);

/** Our website. It opens in the browser, everything else opens in this window. */
export const SHOP = "https://afterlight.engineering";
export const CODE = "https://github.com/afterlight-engineering/open-maker";
/** Where one gets a new app by hand. */
export const NEWEST = `${CODE}/releases/latest`;
/** What Open Maker is, and the app for one's own computer. Not "/": whoever is signed in there has their own Open Maker at that one. */
export const OUR_APP = "https://open-maker.app/home";
/** Where one buys credits, on the website, and where one writes to us. */
export const PRICING = "/pricing";
export const APP_PRICING = new URL(PRICING, OUR_APP).href;
/** The same page from here: beside the window on a server, and from the app on our website. */
export const onWebsite = (account: { out: string } | undefined, page: string) => (account?.out.startsWith("http") ? new URL(page, account.out).href : page);
export const CONTACT = "mailto:hello@afterlight.engineering";
export const ON_X = "https://x.com/openmakerapp";

/** So many pieces the start page shows, where they fit. */
export const ON_START = 8;

/** The wall of the community: eight places, each with its colour. */
export const WALL = ["#f4e3e3", "#e4e6e3", "#f1ddd6", "#f1e8c6", "#f3e6cf", "#d9e4e2", "#dcdccb", "#e6e2d6"] as const;
