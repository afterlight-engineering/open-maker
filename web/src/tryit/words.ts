import type { Point } from "./mass";
import { easiest, sides, type Answer, type Body, type Flat, type Thing } from "./tip";
import { roughly } from "./weight";

/**
 * What the sums say, in words that anybody understands: when it tips or slides, and what would help.
 * They never say how much a piece carries, whether it breaks, or that it is safe: nobody has tried a printed one on purpose yet.
 */

const SIDES = ["to the right", "to the back right", "to the back", "to the back left", "to the left", "to the front left", "to the front", "to the front right"];
/** As one sees the design from the front: 0 is to the right, a quarter turn is to the back. */
const whereTo = ([x, y]: Flat): string => SIDES[(Math.round(Math.atan2(y, x) / (Math.PI / 4)) + 8) % 8]!;

const where = (high: number, top: number) => (high > 0.75 * top ? "push the top" : high > 0.35 * top ? "push it half-way up" : "push it low down");

/** One push: where, which way, and what comes of it. */
export interface Push {
  answer: Answer;
  at: Point;
  towards: number;
  /** It goes over as easily to other sides, so no side is named. */
  any?: boolean;
}

/** In one sentence what a push does. */
export function result({ answer: { alone, slides, lifts, over, side }, at, towards, any }: Push, { grams, top }: Body, things: readonly Pick<Thing, "says">[]): string {
  const on = things.map((one) => one.says).join(" and ");
  const it = on ? `With ${on}, it` : "It";
  if (alone) return `${it} falls over by itself, ${whereTo(side.out)}, because its weight lies beyond its foot.`;
  if (over < 0.02 * grams) return `${it} tips or rolls away with hardly any push.`;
  const way = any ? "" : ` ${whereTo([Math.cos(towards), Math.sin(towards)])}`;
  const when = `when you ${where(at[2], top)} with about`;
  if (slides < lifts) return `${it} slides away before it tips, ${when} ${roughly(slides)} g.`;
  if (over > 1.15 * lifts) return `${it} leans${way} ${when} ${roughly(lifts)} g, and ${over < slides ? `tips with about ${roughly(over)} g` : "comes back"}.`;
  return `${it} tips${way} ${when} ${roughly(over)} g.`;
}

export interface Help {
  /** What would help, in a sentence. */
  says: string;
  /** The same as a wish, for the AI. */
  wish: string;
}

/** A foot that is a little wider makes it harder to tip, and as much as it is wider. Nothing, where it slides away first. */
export function helps({ answer: { alone, slides, over, side } }: Push, body: Body, things: readonly Pick<Thing, "says">[]): Help | null {
  const { inside, out } = side;
  if (!alone && (over >= slides || over < 0.02 * body.grams)) return null;
  const across = sides(body.foot, body.centre).filter((one) => one.out[0] * out[0] + one.out[1] * out[1] < -0.95).sort((a, b) => a.inside - b.inside)[0];
  const even = !alone && across !== undefined && Math.abs(across.inside - inside) < 0.15 * inside; // then it needs it on both sides
  const gain = even ? 2 * inside : inside;
  const most = gain <= 30 ? 2 : 1.5; // a foot twice as wide as a wide one is another design
  const times = Math.min(most, (1.05 * slides) / over);
  const more = nice(alone ? Math.max(5, 0.15 * body.centre[2]) - inside : gain * (times - 1));
  const wider = easiest(body).any ? ["wider", "wider, the same all around"] : Math.abs(out[0]) > Math.abs(out[1]) ? ["wider", "wider, half of it on the left and half on the right"] : ["deeper", "deeper, half of it at the front and half at the back"];
  const [foot, exactly] = (even ? wider : Array(2).fill(`longer ${whereTo(out)}`)).map((how) => `${more} mm ${how}`);
  const does = alone ? "keep it standing" : times < most ? "make it slide before it tips" : `take about ${most === 2 ? "twice" : "1.5 times"} as much`;
  const on = things.length ? ` with ${things.map((one) => one.says).join(" and ")}` : "";
  return { says: `A foot ${foot} would ${does}.`, wish: `Make its foot ${exactly}, so that it doesn’t tip over so easily${on}. Leave everything else as it is.` };
}

/** Up, in steps that somebody would say. */
const nice = (mm: number) => (mm > 12 ? Math.ceil(mm / 5) * 5 : Math.max(1, Math.ceil(mm)));
