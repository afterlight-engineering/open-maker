/**
 * What a room is, said as plain data: where a design is used, and what belongs in it or on it. For now it follows from the name
 * alone. It is written so that an AI can say it, too: only words from these lists count, and whatever else comes is left out.
 */

export const PLACES = { desk: "Desk" } as const;
export type Place = keyof typeof PLACES;

/** What a design may be used with. */
export const USES = ["phone", "pens", "toothbrush", "plant", "light", "rings", "keys", "marbles", "cable", "key ring"] as const;
export type Use = (typeof USES)[number];

export interface Scene {
  place: Place;
  uses: Use[];
}

/** Words in a name, and what they say. The first ones are the surest. */
const SAYS: [RegExp, Use][] = [
  [/tooth ?brush/i, "toothbrush"],
  [/\b(cable|cord|wire|charger)s?\b.*\b(clip|holder|clamp|guide|tidy)|\b(desk|table) (clip|clamp)/i, "cable"],
  [/\b(phone|mobile|smartphone|handset)\b/i, "phone"],
  [/\b(pen|pencil|marker|brush|stationery)s?\b|\bdesk (tidy|caddy|organi[sz]er)|\borgani[sz]er\b/i, "pens"],
  [/\b(planter|plant|flower ?pot|succulent|herb)s?\b/i, "plant"],
  [/\b(lantern|tea ?light|candle|lampshade|night ?light|diya)s?\b/i, "light"],
  [/\bmarbles?\b/i, "marbles"],
  [/\b(ring|jewel(le)?ry|earring|trinket)s?\b.*\b(dish|tray|bowl|holder|box)|\btrinkets?\b/i, "rings"],
  [/\b(name ?tag|bag ?tag|luggage tag|key ?(ring|chain|tag|fob)|charm)s?\b/i, "key ring"],
  [/\b(tray|dish|bowl|catch-?all|valet|keys?)\b/i, "keys"],
];
/** At most so many, so that a name with many words does not fill it up. */
const MOST = 2;

/** Our own rule: from what a design is called. */
export function sceneFor(title: string): Scene {
  const uses = SAYS.filter(([words]) => words.test(title)).map(([, use]) => use);
  const surest = uses.includes("keys") && uses.length > 1 ? uses.filter((one) => one !== "keys") : uses;
  return { place: "desk", uses: surest.slice(0, MOST) };
}
