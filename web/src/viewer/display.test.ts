import { DISPLAYS, drawn } from "./display";

describe("ways to draw a design", () => {
  it("offers the four that a CAD program has, with solid and its edges first", () => {
    expect(DISPLAYS.map(([, says]) => says)).toEqual(["Solid with edges", "Solid", "Wireframe", "X-ray"]);
  });

  it("draws the edges only where they are asked for, and shows the hidden ones through an X-ray", () => {
    expect(drawn("edges")).toEqual({ surface: {}, edges: { depthTest: true } });
    expect(drawn("solid").edges).toBeNull();
    expect(drawn("wire").surface).toEqual({ wireframe: true });
    const xray = drawn("xray");
    expect(xray.surface).toMatchObject({ transparent: true, depthWrite: false });
    expect(xray.surface.opacity).toBeLessThan(0.5);
    expect(xray.edges).toMatchObject({ depthTest: false });
  });
});
