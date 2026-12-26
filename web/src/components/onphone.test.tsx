import { fireEvent, render, screen } from "@testing-library/react";
import type { Version } from "../api/types";
import { OnPhone } from "./OnPhone";

const VERSION = { design: "tray-1", number: 2 } as Version;
const SHOWN = { address: "http://192.168.1.5:5000/word/", code: "data:image/svg+xml,code", number: 2, minutes: 30 };

function heard(answers: Record<string, { ok: boolean; data?: object; error?: { message: string } }[]>) {
  const asked: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, sent?: RequestInit) => {
    asked.push([path, JSON.parse(String(sent?.body ?? "null"))]);
    return Response.json(answers[path]?.shift() ?? { ok: true, data: {} });
  }));
  return asked;
}

afterEach(() => vi.unstubAllGlobals());

it("shows the code and the link of the version on the screen as soon as it opens, copies the link, and Stop closes it", async () => {
  const asked = heard({ "/api/phone": [{ ok: true, data: SHOWN }] });
  const onSave = vi.fn(async () => VERSION);
  const writeText = vi.fn(async () => undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  const { unmount } = render(<OnPhone version={VERSION} onSave={onSave} />);
  expect(asked).toEqual([]); // nothing opens before the card does
  fireEvent.click(screen.getByRole("button", { name: "View in AR" }));
  expect(await screen.findByRole("img", { name: `A code for ${SHOWN.address}` })).toHaveAttribute("src", SHOWN.code);
  expect(screen.getByText("192.168.1.5:5000/word/")).toBeVisible();
  expect(onSave).toHaveBeenCalledOnce();
  expect(asked).toEqual([["/api/phone", { design: "tray-1", number: 2 }]]);
  fireEvent.click(screen.getByRole("button", { name: "Copy link" }));
  expect(await screen.findByRole("button", { name: "Copied" })).toBeVisible();
  expect(writeText).toHaveBeenCalledWith(SHOWN.address);
  fireEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(asked.at(-1)).toEqual(["/api/phone/stop", {}]);
  expect(screen.queryByRole("img")).toBeNull();
  unmount();
  expect(asked).toHaveLength(2); // it was stopped already
});

it("says what is wrong, tries again, and another design closes the door", async () => {
  const asked = heard({ "/api/phone": [{ ok: false, error: { message: "This computer isn't on a Wi-Fi or local network." } }, { ok: true, data: SHOWN }] });
  const { unmount } = render(<OnPhone version={VERSION} onSave={async () => VERSION} />);
  fireEvent.click(screen.getByRole("button", { name: "View in AR" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("This computer isn't on a Wi-Fi or local network.");
  fireEvent.click(screen.getByRole("button", { name: "Show the code again" }));
  await screen.findByRole("img", { name: `A code for ${SHOWN.address}` });
  unmount();
  expect(asked.at(-1)).toEqual(["/api/phone/stop", {}]);
});
