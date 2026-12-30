import { render, screen, within } from "@testing-library/react";
import { Usage } from "./shell/Usage";
import { CreditsLeft } from "./components/Credits";
import { creditsOf, percent } from "./lib/credits";
import { forgetMe, type Me } from "./lib/me";

/** Whoever pays sees their own first, by how much of it is used. Free ones are never taken for bought ones. */
const at = (day: string) => Date.parse(`${day}T12:00:00Z`) / 1000;
const claude = { name: "Claude", left: 20, of: 50, until: at("2027-01-25"), free: true };
const others = { name: "Other models", left: 70, of: 70, until: at("2027-01-25"), free: true };
const month = { name: "Monthly plan", left: 93, of: 100, until: at("2027-01-26"), free: false };
const bought = { name: "Bought credits", left: 40, of: 50, until: null, free: false };
const who = (credits: Me["credits"], more: Partial<Me> = {}): Me => ({ address: null, plan: "Plus", again: "26 January", sells: true, credits: credits ?? [], ...more });
const says = (me: Me, large = false) => {
  document.documentElement.dataset.who = JSON.stringify(me);
  forgetMe();
  const { container, unmount } = render(<CreditsLeft left={undefined} large={large} />);
  const all = [...container.querySelectorAll("section")].map((one) => [one.getAttribute("aria-label"), [...one.querySelectorAll("h4, dt, dd")].map((word) => word.textContent).join(" | "), one.querySelectorAll("i").length]);
  const more = screen.queryByRole("link", { name: "Buy credits" });
  const href = more?.getAttribute("href");
  unmount();
  return { all, href };
};
afterEach(() => {
  delete document.documentElement.dataset.who;
  forgetMe();
});

it("says how much is used, and never 0 or 100 when that isn't quite true", () => {
  const used = (left: number) => percent({ name: "", left, of: 1000 });
  expect([used(1000), used(999), used(930), used(1), used(0)]).toEqual([0, 1, 7, 99, 100]);
});

it("has the plan first and the free ones below their own heading", () => {
  expect(says(who([claude, others, month]))).toEqual({
    all: [
      ["Plus plan", "Plus plan | 7% used | 93 credits leftRenews 26 January", 1],
      ["Free credits", "Free credits | 90 credits left | Until 25 January", 0],
    ],
    href: "/pricing",
  });
});

it("keeps apart what was bought, which never expires, and a plan that ends", () => {
  const { all } = says(who([month, bought, claude, others], { again: "" }));
  expect(all.map(([name]) => name)).toEqual(["Plus plan", "Bought credits", "Free credits"]);
  expect(all[0]![1]).toContain("Until 26 January");
  expect(all[1]![1]).toBe("Bought credits | 20% used | 40 credits leftNever expires");
});

it("says that something is used up, without an empty bar, and puts it at the end", () => {
  const { all } = says(who([{ ...month, left: 0 }, { ...claude, left: 0 }, others]));
  expect(all).toEqual([
    ["Free credits", "Free credits | 70 credits left | Until 25 January", 0],
    ["Plus plan", "Plus plan | Used up | Renews 26 January", 0],
  ]);
});

it("offers more even with a balance, only where one can buy", () => {
  expect(says(who([claude, others], { plan: "", again: "" })).href).toBe("/pricing");
  expect(says(who([claude, others], { plan: "", again: "", sells: false })).href).toBeUndefined();
  expect(says(who([claude], { plan: "", again: "" })).all).toEqual([["Free credits", "Free credits | 20 credits left | Until 25 January", 0]]);
});

it("has the exact numbers in the settings", () => {
  const { all } = says(who([claude, others, month]), true);
  expect(all[0]![1]).toBe("Plus plan | 7% used | 93 of 100 leftRenews 26 January");
  expect(all[1]![1]).toBe("Free credits | 90 credits left | Until 25 January");
});

it("offers just one upgrade in Usage and keeps the design open", () => {
  document.documentElement.dataset.who = JSON.stringify(who([month]));
  forgetMe();
  render(<Usage health={{ ais: [] }} />);
  expect(screen.getAllByRole("link").map((link) => link.textContent)).toEqual(["Upgrade plan", "Buy credits"]);
  expect(screen.getByRole("link", { name: "Upgrade plan" })).toHaveAttribute("target", "_blank");
});

it("offers no larger plan to whoever has the largest", () => {
  expect(says(who([month], { largest: true }), true).all[0]![1]).toBe("Plus plan | 7% used | 93 of 100 leftRenews 26 January");
});

it("knows from the models alone what is free, where nobody says who it is", () => {
  const all = creditsOf(null, { share: 1, pots: [{ name: "Claude", left: 1, of: 2 }, { name: "Any model", left: 3, of: 4 }] });
  expect(all.map(({ name, free, ends }) => [name, free, ends])).toEqual([["Your credits", false, ""], ["Free credits", true, ""]]);
  render(<CreditsLeft left={{ share: 1, pots: [{ name: "Claude", left: 1, of: 2 }] }} />);
  expect(within(screen.getByRole("region", { name: "Free credits" })).getByText("1 credit left")).toBeInTheDocument();
});
