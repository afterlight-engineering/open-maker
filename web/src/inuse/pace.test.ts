import { expect, test } from "vitest";
import { Pace } from "./pace";

const [WHOLE, LEAST] = [4_000_000, 650_000];
/** A card on which a picture takes so long for each point, on a screen that shows so many a second. */
function runs(perPoint: number, often: number, seconds = 20) {
  const pace = new Pace(5_000_000);
  let points = WHOLE;
  for (let at = 0; at < seconds;) {
    const takes = Math.ceil((points * perPoint * often) - 1e-9) / often || 1 / often;
    if (pace.after(takes, points, LEAST)) points = Math.min(WHOLE, pace.most);
    at += takes;
  }
  return points;
}

test("a strong card keeps every point", () => {
  expect(runs(2e-9, 60)).toBe(WHOLE);
  expect(runs(2e-9, 120)).toBe(WHOLE);
});

test("a weak card gets fewer, but never so few that the picture is blurred", () => {
  const points = runs(20e-9, 60);
  expect(points).toBeLessThan(WHOLE / 2);
  expect(points).toBeGreaterThanOrEqual(LEAST);
  expect(runs(2e-7, 60)).toBe(LEAST);
});

test("where the browser itself draws only thirty a second, the picture stays sharp", () => {
  expect(runs(2e-9, 30)).toBe(WHOLE);
});

test("one slow picture is no reason", () => {
  const pace = new Pace(5_000_000);
  expect(pace.after(0.1, WHOLE, LEAST)).toBe(false);
  for (let one = 0; one < 600; one += 1) expect(pace.after(one % 40 ? 1 / 60 : 0.1, WHOLE, LEAST)).toBe(false);
});
