import { act, fireEvent, render, screen, within } from "@testing-library/react";
import type { Mesh, Size } from "../api/types";
import { SMALL } from "../lib/small";
import { forget } from "../live/live";
import { App } from "./App";
import { nearest, type Trial } from "./client";
import { readShape, stl } from "./shape";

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

const asked: string[] = [];
let online = true;
beforeEach(() => {
  forget();
  asked.length = 0;
  online = true;
  window.location.hash = "";
  vi.stubGlobal("fetch", (address: string) => {
    asked.push(address);
    if (!online) return Promise.reject(new TypeError("offline"));
    return Promise.resolve(new Response(address.endsWith(".json") ? JSON.stringify({ designs: [CASTLE] }) : PACKED));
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
    const { vertices, indices } = await readShape(new Response(PACKED));
    expect(vertices.map((one) => Math.round(one * 1000) / 1000 + 0)).toEqual([-1, 0, 0, 9, 0, 0, -1, 300, 0, 0, 0, 7.5]);
    expect(indices).toEqual([0, 1, 2, 1, 0, 3]);
  });

  it("becomes an STL", async () => {
    const file = new DataView(stl(await readShape(new Response(PACKED))));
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

  it("goes back when its shape doesn't come, and says so", async () => {
    await opened();
    online = false;
    fireEvent.change(hill(), { target: { value: "10" } });
    await act(async () => void fireEvent.blur(hill()));
    expect(await screen.findByText(/This didn’t come/, undefined, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByText("50 × 40 × 20 mm")).toBeInTheDocument();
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
  it("stay in the box, go nowhere, and a card says what they need", async () => {
    render(<App />);
    await screen.findByRole("button", { name: "Castle, for LED only" });
    const before = asked.length;
    const box = screen.getByRole("textbox", { name: "Your message" });
    fireEvent.change(box, { target: { value: "A box for my keys" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(screen.getByText(/^Your own ideas need an AI\./)).toBeInTheDocument();
    expect(box).toHaveValue("A box for my keys");
    expect(screen.getByRole("link", { name: "Get the free app" })).toHaveAttribute("href", "/open-maker");
    expect(screen.getByRole("link", { name: "Tell me when it’s in the browser" })).toHaveAttribute("href", "/open-maker#web-version");
    expect(asked.length).toBe(before);
  });
});
