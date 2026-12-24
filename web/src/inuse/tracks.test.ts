import { follow, rounds } from "./tracks";

it("goes from one value to the next, rests between two that are alike and never goes further", () => {
  const at = follow([[1, 0], [3, 1], [5, 1], [6, 0]], 8);
  expect([0, 1, 3, 4, 5, 6, 8].map(at)).toEqual([0, 0, 1, 1, 1, 0, 0]);
  const all = Array.from({ length: 200 }, (_, one) => at(one / 25));
  expect(Math.min(...all)).toBe(0);
  expect(Math.max(...all)).toBeLessThanOrEqual(1);
  expect(follow(0.4, 8)(3)).toBe(0.4);
});

it("goes over its end without a jolt when it loops", () => {
  const at = follow([[0, 0], [4, 90], [10, 360]], 10, true);
  const speed = (second: number) => (at(second + 0.001) - at(second - 0.001)) / 0.002;
  expect(at(10) - at(0)).toBe(360);
  expect(Math.abs(speed(0.002) - speed(9.998))).toBeLessThan(0.2);
  expect(speed(0.002)).toBeGreaterThan(10);
});

it("counts the rounds, whole ones when it loops", () => {
  expect(rounds(2, 5)(2.5)).toBeCloseTo(5, 6);
  const at = rounds([[0, 1.3], [4, 0.1], [8, 1.3]], 8, true);
  expect(at(8) % 1).toBeCloseTo(0, 9);
  expect(at(0)).toBe(0);
});
