import { render } from "@testing-library/react";
import { ContactShade } from "./ContactShade";
import { SHADE } from "../atwork/arrival";

vi.mock("@react-three/drei", () => ({
  ContactShadows: ({ visible, name, resolution, frames, smooth = true }: { visible: boolean; name: string; resolution: number; frames: number; smooth?: boolean }) =>
    <div hidden={!visible} data-name={name} data-resolution={resolution} data-frames={frames} data-smooth={smooth} />,
}));

it("keeps both shadow resolutions stable with one active pass during drags and after release", () => {
  const scene = (held: boolean) => <ContactShade held={held} frames={Infinity} />;
  const { container, rerender } = render(scene(false));
  const [still, moving] = Array.from(container.children);
  for (const held of [false, true, false, true, false]) {
    rerender(scene(held));
    expect(container.firstElementChild).toBe(still);
    expect(container.lastElementChild).toBe(moving);
    expect(still).toHaveAttribute("data-resolution", "512");
    expect(moving).toHaveAttribute("data-resolution", "160");
    expect(moving).toHaveAttribute("data-smooth", "false");
    const active = held ? moving : still;
    const inactive = held ? still : moving;
    expect(active).toHaveAttribute("data-name", SHADE);
    expect(active).toHaveAttribute("data-frames", "Infinity");
    expect(active).not.toHaveAttribute("hidden");
    expect(inactive).toHaveAttribute("hidden");
    expect(inactive).toHaveAttribute("data-frames", "0");
    expect(inactive).toHaveAttribute("data-name", "");
  }
});

it("pauses shadow rendering during a slow drag and restores the fine pass on release", () => {
  const scene = (held: boolean, slow: boolean) => <ContactShade held={held} slow={slow} frames={1} />;
  const { container, rerender } = render(scene(true, false));
  const [still, moving] = Array.from(container.children);
  rerender(scene(true, true));
  for (const pass of [still, moving]) {
    expect(pass).toHaveAttribute("hidden");
    expect(pass).toHaveAttribute("data-name", "");
    expect(pass).toHaveAttribute("data-frames", "0");
  }
  rerender(scene(false, true));
  expect(container.firstElementChild).toBe(still);
  expect(container.lastElementChild).toBe(moving);
  expect(still).not.toHaveAttribute("hidden");
  expect(still).toHaveAttribute("data-name", SHADE);
  expect(still).toHaveAttribute("data-frames", "1");
  expect(moving).toHaveAttribute("data-frames", "0");
});
