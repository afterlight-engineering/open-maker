import type { Filament } from "./api/types";
import { painted } from "./state";

const one = (name: string, more: Partial<Filament> = {}): Filament => ({ id: name, maker: "Numakers", line: "PLA+", name, hexes: ["#888888"], finish: "", material: "PLA+", ...more });

describe("a colour chosen on the page", () => {
  const lamp = { filament: one("Teal"), dressed: { Lithophane: one("Pure White", { locked: "Light comes through white only." }), "Lamp base": one("Silver"), "Left side": one("Silver"), "Right side": one("Olive", { by_hand: true }) } };

  it("for the other parts is on all that the program coloured, but not on what is locked or what somebody chose, as the server keeps it", () => {
    expect(painted(lamp, one("Red"), undefined, true)).toEqual({ filament: one("Red"), dressed: { Lithophane: lamp.dressed.Lithophane, "Right side": lamp.dressed["Right side"] } });
  });

  it("for all of it leaves only what is locked, and for a part is that part's, chosen by hand", () => {
    expect(painted(lamp, one("Red"))).toEqual({ filament: one("Red"), dressed: { Lithophane: lamp.dressed.Lithophane } });
    expect(painted({ filament: one("Teal"), dressed: { Base: one("Silver") } }, one("Red"))).toEqual({ filament: one("Red"), dressed: undefined });
    expect(painted(lamp, one("Red"), "Lamp base").dressed!["Lamp base"]).toEqual({ ...one("Red"), by_hand: true });
  });
});
