import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Version } from "../api/types";
import { useInUse } from "./useInUse";

vi.mock("./Scene", () => { throw new Error("404"); });

it("says that the page is older than Open Maker, instead of breaking", async () => {
  const Page = () => {
    const { button, scene } = useInUse("The dragon", { design: "dragon-1" } as Version, { hexes: ["#2f8f6f"], finish: "" }, { left: 0, right: 0, top: 0, bottom: 0 }, async () => true);
    return <>{button}{scene}</>;
  };
  render(<Page />);
  await userEvent.click(screen.getByRole("button", { name: "In use" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Open Maker was updated while this page was open.");
  expect(screen.getByRole("button", { name: "Load the page again" })).toBeVisible();
});
