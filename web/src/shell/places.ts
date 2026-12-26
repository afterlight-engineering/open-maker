/** What stands beside the list. "make" is the start page, or a design with its chat. */
export type Place = "make" | "designs" | "plugins" | "community";

/** The parts of the settings, as they stand in their own list: what one does every day, what belongs to this window, and what there is to know. */
export const PARTS = [
  [["ai", "Your AI"], ["workshop", "My workshop"]],
  [["designs", "Folder"], ["look", "Themes"], ["notices", "Notifications"], ["keyboard", "Keyboard"]],
  [["updates", "Updates"], ["leaves", "What leaves this computer"], ["about", "About"]],
] as const;
export type Section = (typeof PARTS)[number][number][0];

/** Our website. It opens in the browser, everything else opens in this window. */
export const SHOP = "https://afterlight.engineering";
export const CODE = "https://github.com/afterlight-engineering/open-maker";
/** Where one gets a new app by hand. */
export const NEWEST = `${CODE}/releases/latest`;
export const ON_X = "https://x.com/openmakerapp";

/** So many pieces the start page shows, where they fit. */
export const ON_START = 8;

/** The wall of the community: eight places, each with its colour. */
export const WALL = ["#f4e3e3", "#e4e6e3", "#f1ddd6", "#f1e8c6", "#f3e6cf", "#d9e4e2", "#dcdccb", "#e6e2d6"] as const;
