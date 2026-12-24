import { render, screen } from "@testing-library/react";
import { useMaker } from "./state";
import page from "../index.html?raw";
import { Guard } from "./Guard";

const AGAIN = "Your designs are safe in their folder.";

it("a page that stops says so, and can be loaded again", () => {
  const quiet = vi.spyOn(console, "error").mockImplementation(() => undefined); // React tells the console as well
  const Falls = () => { throw new Error("no such thing"); };
  render(<Guard><p>The window</p><Falls /></Guard>);
  expect(screen.getByRole("alert")).toHaveTextContent(`Something went wrong on this page.${AGAIN}`);
  expect(screen.getByRole("link", { name: "Load it again" })).toHaveAttribute("href", "/");
  expect(screen.queryByText("The window")).toBeNull();
  quiet.mockRestore();
});

it("a design that stops the page is not opened again by itself, and the page says which one it was", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  vi.stubGlobal("fetch", vi.fn(async (path: string) => Response.json({ ok: true, data: path === "/api/designs/ball-1" ? { design: { id: "ball-1", title: "Ball", versions: [] }, version: null, talk: [], busy: false, permission: null } : { ais: [], update: {} } })));
  window.localStorage.setItem("open-maker.design", "ball-1");
  const Page = () => { if (useMaker().now.design) throw new Error("it can't be drawn"); return <p>My designs</p>; };
  const first = render(<Guard><Page /></Guard>);
  expect(await screen.findByRole("alert")).toHaveTextContent(`Something went wrong on this page while “Ball” was open.${AGAIN}`);
  first.unmount();
  render(<Guard><Page /></Guard>); // "Load it again"
  await new Promise((then) => window.setTimeout(then, 60));
  expect(screen.getByText("My designs")).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("a page that never comes says so after a while, without a script, and also to whoever wants nothing to move", () => {
  const { head, body } = new DOMParser().parseFromString(page, "text/html");
  const line = body.querySelector("#root .load .late")!;
  expect(line.textContent).toContain(AGAIN);
  expect(line.querySelector("a")!.getAttribute("href")).toBe("/");
  const css = head.querySelector("style")!.textContent;
  expect(css).toMatch(/\.load \.late \{[^}]*visibility: hidden; animation: late 0s 15s forwards;/);
  expect(css).toContain("@keyframes late { to { visibility: visible; } }");
  expect(css).toContain("{ .load svg * { animation: none !important; } }"); // the lamp stands still then, and the line comes all the same
});
