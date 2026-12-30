import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { Card } from "./api";
import { Sent } from "./Sent";

const photo = (id: string, name: string, sides?: [number, number]): Card => ({ id, name, kind: "picture", says: "Picture", trouble: "", picture: true, ...(sides ? { sides } : {}) });
const desk = photo("p1", "desk.jpg", [1600, 1200]);
const plan: Card = { id: "f1", name: "plan.pdf", kind: "pdf", says: "PDF, one page", trouble: "", picture: false };
const large = () => screen.queryByRole("dialog");

describe("a picture above a sent message", () => {
  it("is the picture itself, with its place kept free, and everything else keeps its card", () => {
    render(<Sent files={[desk, plan]} design="tray-1" />);
    const picture = screen.getByRole("img", { name: "desk.jpg" });
    expect(picture).toHaveAttribute("src", "/api/designs/tray-1/files/p1/picture");
    expect(picture.parentElement!.style.getPropertyValue("--ratio")).toBe(String(1600 / 1200));
    expect(screen.queryByText("desk.jpg")).toBeNull();
    expect(screen.queryByText("Picture")).toBeNull();
    expect(screen.getByText("plan.pdf")).toBeVisible();
  });

  it("of an older talk finds its shape once it is there", () => {
    render(<Sent files={[photo("p2", "old.jpg")]} design="tray-1" />);
    const picture = screen.getByRole("img", { name: "old.jpg" });
    Object.defineProperties(picture, { naturalWidth: { value: 300 }, naturalHeight: { value: 900 } });
    fireEvent.load(picture);
    expect(screen.getByRole("img", { name: "old.jpg" }).parentElement!.style.getPropertyValue("--ratio")).toBe(String(300 / 900));
  });

  it("opens large, and Escape, a press beside it and the cross close it", async () => {
    render(<Sent files={[desk]} design="tray-1" />);
    const small = screen.getByRole("button", { name: "desk.jpg" });
    for (const close of [() => userEvent.keyboard("{Escape}"), () => userEvent.click(large()!), () => userEvent.click(screen.getByRole("button", { name: "Close" }))]) {
      await userEvent.click(small);
      expect(large()).toHaveAccessibleName("desk.jpg");
      expect(large()).toHaveFocus();
      await userEvent.click(screen.getAllByRole("img", { name: "desk.jpg" }).at(-1)!); // on the picture itself nothing happens
      expect(large()).toBeVisible();
      await close();
      expect(large()).toBeNull();
      expect(small).toHaveFocus();
    }
    expect(screen.queryByRole("button", { name: "The next one" })).toBeNull();
  });

  it("goes on to the next one with the arrow keys, which the design behind it doesn't hear", async () => {
    const behind = vi.fn();
    window.addEventListener("keydown", behind);
    render(<Sent files={[desk, plan, photo("p3", "side.jpg", [900, 1600])]} design={null} />);
    await userEvent.click(screen.getByRole("button", { name: "desk.jpg" }));
    behind.mockClear();
    await userEvent.keyboard("{ArrowRight}");
    expect(large()).toHaveAccessibleName("side.jpg");
    expect(large()).toHaveTextContent("2 of 2");
    await userEvent.keyboard("{ArrowRight}");
    expect(large()).toHaveAccessibleName("desk.jpg");
    await userEvent.keyboard("{ArrowLeft}");
    expect(large()).toHaveAccessibleName("side.jpg");
    expect(behind).not.toHaveBeenCalled();
    window.removeEventListener("keydown", behind);
  });

  it.each([5, {}, [0, 3], ["wide", 2], [4]])("shows it also when a talk from elsewhere says %j about its shape", (sides) => {
    render(<Sent files={[{ ...desk, sides: sides as unknown as [number, number] }]} design="tray-1" />);
    expect(screen.getByRole("img", { name: "desk.jpg" }).parentElement!.style.getPropertyValue("--ratio")).toBe(String(4 / 3));
  });

  it.each([null, 5, "x"])("shows nothing when the files of a talk are %j", (files) => {
    const { container } = render(<Sent files={files as unknown as Card[]} design="tray-1" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("keeps the keyboard in the large one", async () => {
    render(<><Sent files={[desk, photo("p3", "side.jpg")]} design={null} /><button type="button">Send</button></>);
    await userEvent.click(screen.getByRole("button", { name: "desk.jpg" }));
    for (const name of ["The one before", "The next one", "Close", "The one before"]) {
      await userEvent.tab();
      expect(screen.getByRole("button", { name })).toHaveFocus();
    }
    await userEvent.tab({ shift: true });
    expect(screen.getByRole("button", { name: "Close" })).toHaveFocus();
  });

  it("says so when it is gone, and looks again once it lies with its design", () => {
    const { rerender } = render(<Sent files={[desk]} design={null} />);
    vi.useFakeTimers();
    for (const after of [1000, 3000, 8000, 0]) { // it is asked for again by itself
      expect(screen.queryByText(/isn’t there any more/)).toBeNull();
      fireEvent.error(screen.getByRole("img"));
      act(() => void vi.advanceTimersByTime(after));
    }
    vi.useRealTimers();
    expect(screen.getByText("The picture desk.jpg isn’t there any more.")).toBeVisible();
    rerender(<Sent files={[desk]} design="tray-1" />); // a new design has got its name
    expect(screen.getByRole("img", { name: "desk.jpg" })).toBeVisible();
  });
});
