import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Lamp } from "./Lamp";
import { Title } from "./Title";

describe("the two friends of the start page", () => {
  it("are out of the way of screen readers, and clean up after themselves", () => {
    const { container, unmount } = render(<div><Title>What should we make?</Title><div><textarea /><Lamp /></div></div>);
    expect(screen.getByRole("heading", { level: 1, name: "What should we make?" })).toBeVisible();
    expect(container.querySelector(".lamp")).toHaveAttribute("aria-hidden", "true");
    expect(container.querySelector(".gantry")).toHaveAttribute("aria-hidden", "true");
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    expect(() => unmount()).not.toThrow();
  });
});
