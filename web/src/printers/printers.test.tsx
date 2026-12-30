import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Trouble } from "../api/client";
import type { ListedPrinter, Printer } from "../api/types";
import { Checks } from "../components/Checks";
import { useMaker } from "../state";
import { DesignPrinter, MyPrinter } from "./MyPrinter";

const a1: Printer = { name: "Bambu Lab A1", size: [256, 256, 256], kind: "filament" };
const mini: Printer = { name: "Bambu Lab A1 mini", size: [180, 180, 180], kind: "filament" };
const saturn: Printer = { name: "Elegoo Saturn 4 Ultra 12K", size: [218.88, 122.88, 220], kind: "resin" };
const printers: ListedPrinter[] = [
  { ...a1, from: "https://bambulab.com/a1" },
  { ...mini, from: "https://bambulab.com/a1-mini" },
  { name: "Prusa MK4S", size: [250, 210, 220], kind: "filament", from: "https://prusa3d.com/mk4s" },
  { ...saturn, from: "https://global.elegoo.com/products/saturn-4-ultra-12k-10inch-monochrome-lcd-resin-3d-printer" },
];

const onChoose = vi.fn();
let asked: string[];
let slicers: object;
beforeEach(() => {
  onChoose.mockReset().mockResolvedValue(undefined);
  asked = [];
  slicers = { found: [], looked: ["Bambu Studio", "OrcaSlicer"] };
  vi.stubGlobal("fetch", vi.fn((path: string) => {
    asked.push(path);
    return Promise.resolve(new Response(JSON.stringify({ ok: true, data: path === "/api/printer/slicers" ? slicers : { printers } })));
  }));
});
afterEach(() => vi.unstubAllGlobals());

const field = () => screen.getByRole("button", { name: "My printer" });
const choosePrinter = async (button: HTMLElement, name: string) => {
  await userEvent.click(button);
  await userEvent.click(await screen.findByRole("button", { name }));
  expect(button).toHaveAttribute("aria-expanded", "false");
};

describe("the printer in the fit check", () => {
  const designField = () => screen.getByRole("button", { name: "Printer for this design" });
  const showPicker = () => userEvent.click(screen.getByRole("button", { name: "Change printer for this design" }));

  it("shows the workshop printer and only sets or clears an override for the open design", async () => {
    const label = "Elegoo Saturn 4 Ultra 12K, 218.88 × 122.88 × 220 mm, resin";
    const { rerender } = render(<DesignPrinter printer={a1} design="tray-1" onChoose={onChoose} />);
    expect(screen.getByText("Workshop printer: Bambu Lab A1, 256 × 256 × 256 mm")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Printer for this design" })).toBeNull();
    expect(asked).toEqual([]);

    await showPicker();
    await choosePrinter(designField(), label);
    expect(onChoose).toHaveBeenCalledExactlyOnceWith({ name: saturn.name }, "tray-1");

    rerender(<DesignPrinter printer={a1} design="tray-1" own={saturn} onChoose={onChoose} />);
    expect(screen.getByText("Printer for this design: " + label)).toBeVisible();
    await choosePrinter(designField(), "Use workshop default");
    expect(onChoose).toHaveBeenLastCalledWith({ none: true }, "tray-1");

    rerender(<DesignPrinter printer={a1} design="tray-1" onChoose={onChoose} />);
    expect(screen.getByText("Workshop printer: Bambu Lab A1, 256 × 256 × 256 mm")).toBeVisible();
    expect(designField()).toHaveTextContent("Use workshop default");
  });

  it("lets a design keep the exact workshop printer when its dimensions differ from the catalogue", async () => {
    const workshop = { ...a1, size: [256, 256, 250] };
    render(<DesignPrinter printer={workshop} design="tray-1" onChoose={onChoose} />);
    await showPicker();
    await choosePrinter(designField(), "Bambu Lab A1, 256 × 256 × 250 mm");
    expect(onChoose).toHaveBeenCalledExactlyOnceWith(workshop, "tray-1");
  });
});

describe("the workshop list of printers", () => {
  it("says what counts until one is chosen, and chooses one for all designs", async () => {
    render(<MyPrinter printer={null} onChoose={onChoose} />);
    expect(field()).toHaveTextContent("Choose my printer");
    await choosePrinter(field(), "Prusa MK4S, 250 × 210 × 220 mm");
    expect(onChoose).toHaveBeenCalledExactlyOnceWith({ name: "Prusa MK4S" });
  });

  it("shows one that isn’t on it, or that has another size there", async () => {
    const { rerender } = render(<MyPrinter printer={{ name: "", size: [310, 300, 405], kind: "filament" }} onChoose={onChoose} />);
    await userEvent.click(field());
    await screen.findByRole("button", { name: "Prusa MK4S, 250 × 210 × 220 mm" });
    expect(screen.getByRole("button", { name: "My own, 310 × 300 × 405 mm", pressed: true })).toBeVisible();
    await userEvent.keyboard("{Escape}");
    expect(field()).toHaveFocus();
    expect(field()).toHaveTextContent("My own, 310 × 300 × 405 mm");
    rerender(<MyPrinter printer={{ ...a1, size: [256, 256, 250] }} onChoose={onChoose} />);
    expect(field()).toHaveTextContent("Bambu Lab A1, 256 × 256 × 250 mm");
  });

  it("uses the preferred native catalogue and saves its verified model for the workshop", async () => {
    const native = { name: "Desk Mini", size: [172, 172, 180], kind: "filament", slicer: "Bambu Studio" };
    localStorage.setItem("open-maker.default-slicer", JSON.stringify(native.slicer));
    vi.stubGlobal("fetch", vi.fn(async (path: string) => {
      asked.push(path);
      return Response.json({ ok: true, data: { printers: [{ ...native, maker: "Desk", cover: true }] } });
    }));
    try {
      render(<MyPrinter printer={null} onChoose={onChoose} />);
      await choosePrinter(field(), "Desk Mini, 172 × 172 × 180 mm");
      expect(asked).toEqual(["/api/printers?slicer=Bambu%20Studio"]);
      expect(onChoose).toHaveBeenCalledExactlyOnceWith(native);
    } finally {
      localStorage.removeItem("open-maker.default-slicer");
    }
  });

  it("filters a long printer list by model", async () => {
    const more = Array.from({ length: 8 }, (_, index) => ({ ...printers[0], name: `Printer ${index}` }));
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true, data: { printers: [...printers, ...more] } }))));
    render(<MyPrinter printer={null} onChoose={onChoose} />);
    await userEvent.click(field());
    await userEvent.type(await screen.findByRole("searchbox", { name: "Search printers" }), "prusa");
    expect(screen.queryByRole("button", { name: /Bambu Lab A1/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Prusa MK4S, 250 × 210 × 220 mm" }));
    expect(onChoose).toHaveBeenCalledExactlyOnceWith({ name: "Prusa MK4S" });
  });

  it("says what went wrong", async () => {
    onChoose.mockRejectedValueOnce(new Trouble("Open Maker does not answer."));
    render(<MyPrinter printer={null} onChoose={onChoose} />);
    await choosePrinter(field(), "Bambu Lab A1, 256 × 256 × 256 mm");
    expect(await screen.findByRole("alert")).toHaveTextContent("Open Maker does not answer.");
  });
});

describe("the printer in the settings", () => {
  it("leads to the page that its size is from", async () => {
    render(<MyPrinter printer={mini} onChoose={onChoose} />);
    expect(screen.getByText(/your AI hears which one it is and how large it prints/)).toBeVisible();
    expect(await screen.findByRole("link", { name: "Its maker’s page" })).toHaveAttribute("href", "https://bambulab.com/a1-mini");
  });

  it("reads the current personal slicer selection only after a press", async () => {
    slicers = { found: [{ slicer: "Bambu Studio", ...mini }, { slicer: "OrcaSlicer", name: "", size: [310, 300, 405], kind: "filament" }], looked: [] };
    render(<MyPrinter printer={null} onChoose={onChoose} />);
    expect(asked).toEqual(["/api/printers?slicer=OrcaSlicer"]);
    await userEvent.click(screen.getByRole("button", { name: "From my slicer" }));
    expect(await screen.findByText("Bambu Studio is set to Bambu Lab A1 mini, 180 × 180 × 180 mm.")).toBeVisible();
    expect(screen.getByText(/Only its name and its size were read there. Your AI gets both/)).toBeVisible();
    await userEvent.click(screen.getAllByRole("button", { name: "Take it" })[1]!);
    expect(onChoose).toHaveBeenCalledExactlyOnceWith({ name: "", size: [310, 300, 405], kind: "filament" });
    await waitFor(() => expect(screen.queryByText(/is set to/)).toBeNull());
  });

  it("says so when no slicer is there", async () => {
    render(<MyPrinter printer={null} onChoose={onChoose} />);
    await userEvent.click(screen.getByRole("button", { name: "From my slicer" }));
    expect(await screen.findByText(/No printer was found in Bambu Studio or OrcaSlicer/)).toBeVisible();
  });

  it("can be given by its three sizes, with a comma too, and says when they can’t be right", async () => {
    onChoose.mockRejectedValueOnce(new Trouble("Give three sizes in millimetres."));
    render(<MyPrinter printer={null} onChoose={onChoose} />);
    await userEvent.click(screen.getByRole("button", { name: "By its size" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Wide" }), "300");
    await userEvent.type(screen.getByRole("textbox", { name: "Deep" }), "300,5");
    expect(screen.getByRole("button", { name: "Use it" })).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox", { name: "High" }), "400{Enter}");
    expect(onChoose).toHaveBeenCalledExactlyOnceWith({ size: [300, 300.5, 400] });
    expect(await screen.findByRole("alert")).toHaveTextContent("Give three sizes in millimetres.");
    await userEvent.click(screen.getByRole("button", { name: "Use it" }));
    await waitFor(() => expect(screen.queryByRole("textbox", { name: "Wide" })).toBeNull());
  });
});

it("never shows what was measured against the printer before", async () => {
  const measured: ((rows: object[]) => void)[] = [];
  const answer = (data: object) => new Response(JSON.stringify({ ok: true, data }));
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path === "/api/check") return answer({ rows: await new Promise<object[]>((done) => measured.push(done)) });
    if (path === "/api/printer") return answer({ printer: mini, own_printers: {} });
    if (path === "/api/designs/tray-1") return answer({ design: { id: "tray-1", title: "Tray", versions: [] }, version: { design: "tray-1", number: 1, sizes: {}, parts: [], mesh: { vertices: [], indices: [] } }, talk: [], busy: false, permission: null });
    return answer({ ais: [], update: {} });
  }));
  const { result } = renderHook(useMaker);
  await act(() => result.current.open("tray-1"));
  let checking: Promise<unknown> | undefined;
  await act(async () => void (checking = result.current.check()));
  await act(() => result.current.printer({ name: mini.name }));
  expect(result.current.now.health?.printer).toEqual(mini);
  await act(async () => measured[0]!([{ id: "fits", says: "in the one before" }]));
  expect(result.current.now.checks).toBeNull();
  await act(async () => { measured[1]!([{ id: "fits", says: "in this one" }]); await checking; });
  expect(result.current.now.checks).toEqual({ design: "tray-1", number: 1, rows: [{ id: "fits", says: "in this one" }] });
  // Then another one again. What stands there stays, marked as old: with nothing there, the open list would ask for it and save first.
  await act(async () => void (checking = result.current.printer({ name: mini.name })));
  expect(result.current.now.checks).toMatchObject({ old: true, rows: [{ says: "in this one" }] });
  await act(async () => { measured[2]!([]); await checking; });
  expect(result.current.now.checks).toEqual({ design: "tray-1", number: 1, rows: [] });
  window.localStorage.clear();
});

it("shows that what stands there is about the printer before, until it is measured again", () => {
  const checks = (old?: boolean) => <Checks asked={1} rows={[{ id: "fits", label: "Fits the build volume", status: "good", says: "" }]} old={old} moving={false} busy={false} onCheck={vi.fn()} onAgain={vi.fn()} onFix={vi.fn()} />;
  const { container, rerender } = render(checks(true));
  expect(container.firstChild).toHaveAttribute("data-old");
  rerender(checks());
  expect(container.firstChild).not.toHaveAttribute("data-old");
});

it("saves the enclosure together with a custom build volume", async () => {
  render(<MyPrinter printer={null} onChoose={onChoose} />);
  await userEvent.click(screen.getByRole("button", { name: "By its size" }));
  await userEvent.type(screen.getByRole("textbox", { name: "Wide" }), "320");
  await userEvent.type(screen.getByRole("textbox", { name: "Deep" }), "300");
  await userEvent.type(screen.getByRole("textbox", { name: "High" }), "340");
  await userEvent.click(screen.getByRole("checkbox", { name: "Enclosed printer" }));
  await userEvent.click(screen.getByRole("button", { name: "Use it" }));
  expect(onChoose).toHaveBeenCalledExactlyOnceWith({ size: [320, 300, 340], enclosed: true });
});
