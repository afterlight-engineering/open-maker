import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import old from "../../try/old.js?raw";
import type { Mesh, Size } from "../api/types";
import { SMALL } from "../lib/small";
import { forget } from "../live/live";
import { App } from "./App";
import { nearest, type Trial } from "./client";
import { readShape, stl } from "./shape";
import css from "./try.css?raw";

vi.mock("../api/client", () => import("./client")); // as vite.try.config.js does it
vi.mock("../viewer/Stage", () => ({ Stage: ({ seen }: { seen: { mesh: Mesh } | null }) => <p>{seen ? `${seen.mesh.indices.length / 3} triangles` : "It comes"}</p> }));

/** What tests/test_try_out.py knows as well: two triangles. */
const PACKED = Uint8Array.from(atob("eNpjYGjYzwAFXNcXW7MAaSYQZ8H8CQwM9g5A1g6QEDMDAz8/IwODtjaQxw1RDwD+ewaQ"), (letter) => letter.charCodeAt(0));
const size = (label: string, value: number, min: number, max: number, step: number): Size => ({ label, value, min, max, step });
/** Without the one at 30 and 2. */
const CASTLE: Trial = {
  name: "castle", title: "Castle, for LED only", colour: "Red", pictures: { day: "day.webp", night: "night.webp", shade: "shade.webp" },
  sizes: { hill: size("Hill height", 20, 10, 40, 10), towers: size("Towers", 2, 1, 2, 1) },
  shapes: Object.fromEntries(["10 1", "10 2", "20 1", "20 2", "30 1", "40 1", "40 2"].map((at) => [at, { file: `castle-${at.replace(" ", "-")}.bin`, size_mm: [50, 40, Number(at.split(" ")[0])] }])),
};

/** Another one, whose files nobody has fetched before. */
const BOAT: Trial = { ...CASTLE, name: "boat", title: "Boat", shapes: { "20 2": { file: "boat.bin", size_mm: [50, 40, 20] } } };

const asked: string[] = [];
let online = true;
let gone = false;
beforeEach(() => {
  forget();
  asked.length = 0;
  online = true;
  gone = false;
  window.location.hash = "";
  vi.stubGlobal("fetch", (address: string) => {
    asked.push(address);
    if (!online) return Promise.reject(new TypeError("offline"));
    if (gone) return Promise.resolve(new Response("", { status: 404 }));
    return Promise.resolve(new Response(address.endsWith(".json") ? JSON.stringify({ designs: [CASTLE, BOAT] }) : PACKED));
  });
});
afterEach(() => vi.unstubAllGlobals());

const opened = async () => {
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Castle, for LED only" }));
  await screen.findByText("2 triangles");
};
const hill = () => screen.getByLabelText<HTMLInputElement>("Hill height, slider");

describe("a shape in a file", () => {
  it("is read as it was packed", async () => {
    const { vertices, indices } = await readShape(PACKED.buffer);
    expect(vertices.map((one) => Math.round(one * 1000) / 1000 + 0)).toEqual([-1, 0, 0, 9, 0, 0, -1, 300, 0, 0, 0, 7.5]);
    expect(indices).toEqual([0, 1, 2, 1, 0, 3]);
  });

  it("becomes an STL", async () => {
    const file = new DataView(stl(await readShape(PACKED.buffer)));
    expect([file.byteLength, file.getUint32(80, true)]).toEqual([84 + 2 * 50, 2]);
    expect([12, 16, 20].map((at) => file.getFloat32(84 + 50 + at, true))).toEqual([9, 0, 0]); // the second triangle begins there
  });
});

describe("a slider", () => {
  it("stops only where a shape was drawn, and steps over what is missing", () => {
    expect(nearest(CASTLE, { hill: 20, towers: 1 }, "hill", 30)).toBe(30);
    expect(nearest(CASTLE, { hill: 20, towers: 2 }, "hill", 30)).toBe(40);
    expect(nearest(CASTLE, { hill: 40, towers: 2 }, "hill", 30)).toBe(20);
    expect(nearest(CASTLE, { hill: 30, towers: 1 }, "towers", 2)).toBe(1);
  });

  it("brings the shape of its number, and Reset the first one", async () => {
    await opened();
    fireEvent.change(hill(), { target: { value: "30" } }); // it isn't there with these towers
    await act(async () => void fireEvent.blur(hill()));
    expect(await screen.findByText("50 × 40 × 40 mm")).toBeInTheDocument();
    expect(asked).toContain("/shapes/castle-40-2.bin");
    fireEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(screen.getByText("50 × 40 × 20 mm")).toBeInTheDocument();
    const towers = screen.getByLabelText<HTMLInputElement>("Towers, slider");
    fireEvent.change(towers, { target: { value: "1" } });
    await act(async () => void fireEvent.blur(towers));
    fireEvent.change(hill(), { target: { value: "30" } }); // now it is there
    await act(async () => void fireEvent.blur(hill()));
    expect(await screen.findByText("50 × 40 × 30 mm")).toBeInTheDocument();
    expect(asked.filter((one) => !/^\/(designs\.json|shapes\/castle-\d+-\d\.bin)$/.test(one))).toEqual([]);
  });

  it("goes back when its shape isn't there any more, and says so", async () => {
    await opened();
    gone = true;
    fireEvent.change(hill(), { target: { value: "10" } });
    await act(async () => void fireEvent.blur(hill()));
    expect(await screen.findByText(/^This isn’t here any more/)).toBeInTheDocument();
    expect(screen.getByText("50 × 40 × 20 mm")).toBeInTheDocument();
  });
});

describe("when the connection is lost", () => {
  const back = () => {
    online = true;
    window.dispatchEvent(new Event("online"));
  };
  const LATE = /^This hasn’t come yet/;

  it("a size says so, and comes by itself when it is back", async () => {
    await opened();
    online = false;
    const save = screen.getByRole("button", { name: "Download STL" });
    fireEvent.change(hill(), { target: { value: "10" } });
    await act(async () => void fireEvent.blur(hill()));
    expect(await screen.findByText(LATE, undefined, { timeout: 3000 })).toBeInTheDocument();
    expect(save).toBeDisabled(); // what one sees isn't the shape yet
    back();
    await waitFor(() => expect(save).toBeEnabled());
    expect(screen.getByText("50 × 40 × 10 mm")).toBeInTheDocument();
    expect(screen.queryByText(LATE)).toBeNull();
  });

  it("a design comes by itself, too, also when it broke off in the middle", async () => {
    render(<App />);
    const shelf = await screen.findByRole("button", { name: "Boat" });
    const whole = window.fetch;
    let broken = 0;
    vi.stubGlobal("fetch", (address: string) => (broken++ < 2 ? Promise.resolve(new Response(new ReadableStream({ start: (half) => half.error(new TypeError("network error")) }))) : whole(address)));
    fireEvent.click(shelf);
    expect(await screen.findByText(LATE, undefined, { timeout: 3000 })).toBeInTheDocument();
    back();
    expect(await screen.findByText("2 triangles")).toBeInTheDocument();
    expect(screen.queryByText(LATE)).toBeNull();
  });
});

describe("a browser that is too old", () => {
  const starts = () => {
    document.body.innerHTML = '<div id="root"></div>';
    new Function(old)();
    document.dispatchEvent(new Event("DOMContentLoaded"));
    return [document.body.textContent, "old" in document.documentElement.dataset];
  };
  afterEach(() => {
    document.body.innerHTML = "";
    delete document.documentElement.dataset.old;
  });

  it("gets one plain sentence, and every other one gets the window", () => {
    vi.stubGlobal("CSS", { supports: () => true });
    expect(starts()).toEqual(["", false]);
    vi.stubGlobal("DecompressionStream", undefined);
    expect(starts()).toEqual([expect.stringContaining("This browser is too old for Open Maker. Try a newer one, or get the free app."), true]);
  });
});

describe("on a phone", () => {
  it("the first button leads back to the shelf, for small.css hides the name of the app", async () => {
    const wide = window.matchMedia;
    vi.stubGlobal("matchMedia", (media: string) => ({ ...wide(media), matches: media === SMALL }));
    await opened();
    const [first] = within(screen.getByRole("banner")).getAllByRole("button");
    expect(first).toHaveAccessibleName("Back to our designs");
    fireEvent.click(first!);
    expect(await screen.findByRole("button", { name: "Castle, for LED only" })).toBeInTheDocument();
  });
});

describe("somebody's own words", () => {
  const box = () => screen.getByRole("textbox", { name: "Your message" });
  const card = () => screen.queryByText(/^Your own ideas need an AI\./);
  /** A finger or a mouse. A key that presses a button has no `detail`. */
  const tap = (it: Element) => fireEvent.click(it, { detail: 1 });
  const lantern = () => screen.getByRole("button", { name: "Castle, for LED only" });
  const sent = async () => {
    render(<App />);
    await screen.findByRole("button", { name: "Castle, for LED only" });
    fireEvent.change(box(), { target: { value: "A box for my keys" } });
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(card()).toBeInTheDocument();
  };

  it("stay in the box, go nowhere, and a card says what they need", async () => {
    await sent();
    expect(box()).toHaveValue("A box for my keys");
    expect(screen.getByRole("link", { name: "Get the free app" })).toHaveAttribute("href", "/open-maker");
    expect(screen.getByRole("link", { name: "Tell me when it’s in the browser" })).toHaveAttribute("href", "/open-maker#web-version");
    expect(asked.filter((one) => one !== "/designs.json")).toEqual([]);
  });

  it("the card stands between the box and the designs, and covers neither", async () => {
    await sent();
    const after = (one: Element, other: Element) => Boolean(one.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING);
    expect([after(box(), card()!), after(card()!, lantern())]).toEqual([true, true]);
    expect(css).toMatch(/\.own-ideas \{/);
    expect(css).not.toMatch(/\.(for-)?own-ideas \{[^}]*position:/);
  });

  it("the card has a cross", async () => {
    await sent();
    const cross = screen.getByRole("button", { name: "Close" });
    cross.focus();
    tap(cross);
    expect(card()).toBeNull();
    expect(box()).toHaveValue("A box for my keys");
    expect(screen.getByRole("button", { name: "Send" })).toHaveFocus();
  });

  it("a tap anywhere else closes the card, and presses nothing there", async () => {
    await sent();
    tap(card()!);
    expect(card()).toBeInTheDocument();
    tap(lantern());
    expect(card()).toBeNull();
    expect(window.location.hash).toBe("");
    tap(lantern());
    expect(window.location.hash).toBe("#castle");
  });

  it("the card goes when the box is emptied, and Escape closes it, too", async () => {
    await sent();
    fireEvent.change(box(), { target: { value: "A box" } });
    expect(card()).toBeInTheDocument();
    fireEvent.change(box(), { target: { value: "" } });
    expect(card()).toBeNull();
    fireEvent.change(box(), { target: { value: "A box" } });
    fireEvent.keyDown(box(), { key: "Enter" });
    fireEvent.keyDown(box(), { key: "Escape" });
    expect(card()).toBeNull();
  });
});
