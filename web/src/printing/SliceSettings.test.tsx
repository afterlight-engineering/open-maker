import { useState } from "react";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SliceSettings, standard, type Preset, type ProcessOption } from "./SliceSettings";

const options: ProcessOption[] = [
  { key: "fuzzy_skin", label: "Fuzzy skin", group: "Surface", choices: { none: "Off", external: "Outer contour" } },
  { key: "fuzzy_skin_thickness", label: "Thickness", group: "Surface", min: 0.01, max: 1, step: 0.01, unit: "mm" },
  { key: "outer_wall_speed", label: "Outer wall speed", group: "Speed", min: 5, max: 500, step: 1, unit: "mm/s" },
];
const manual = standard[2]!;
const suggestion: Preset = {
  name: "Textured grip", use: "strong", reason: "A rough surface improves grip.",
  settings: { ...manual.settings, overrides: { fuzzy_skin: "external" } },
};

it("offers preset choices without guessing values for a slicer that controls its own settings", () => {
  render(<SliceSettings selected={manual} process={manual.settings} suggestions={[]} options={options} editable={false}
    choose={vi.fn()} change={vi.fn()}>{null}</SliceSettings>);
  expect(screen.getByRole("button", { name: manual.name, pressed: true })).toBeVisible();
  expect(screen.queryByRole("slider")).toBeNull();
  expect(screen.queryByText("More settings")).toBeNull();
});

it.each([99, 100])("respects the active slicer's infill limit of %i", (max) => {
  const infill = { key: "sparse_infill_density", label: "Infill", group: "Walls", min: 0, max, step: 1, unit: "%" };
  render(<SliceSettings selected={manual} process={manual.settings} suggestions={[]} options={[infill]} editable
    choose={vi.fn()} change={vi.fn()}>{null}</SliceSettings>);
  expect(screen.getByRole("slider", { name: "Infill, slider" })).toHaveAttribute("max", String(max));
});

it("lets someone type a decimal or a three-digit speed and return to the profile default", async () => {
  const user = userEvent.setup();
  const change = vi.fn();
  function Editor() {
    const [process, update] = useState(manual.settings);
    return <SliceSettings selected={manual} process={process} suggestions={[]} options={options} editable
      choose={vi.fn()} change={(next) => { update(next); change(next); }}>{null}</SliceSettings>;
  }
  render(<Editor />);
  await user.click(screen.getByText("More settings"));
  const thickness = screen.getByRole("spinbutton", { name: /Thickness/ });
  const speed = screen.getByRole("spinbutton", { name: /Outer wall speed/ });
  await user.type(thickness, "0.12");
  await user.type(speed, "120");
  expect(thickness).toHaveValue(0.12);
  expect(speed).toHaveValue(120);
  expect(change).toHaveBeenLastCalledWith({ ...manual.settings, overrides: { fuzzy_skin_thickness: 0.12, outer_wall_speed: 120 } });
  await user.clear(speed);
  expect(change).toHaveBeenLastCalledWith({ ...manual.settings, overrides: { fuzzy_skin_thickness: 0.12 } });
});

it("keeps invalid drafts out of the slice and reveals the field if the group was closed", async () => {
  const user = userEvent.setup();
  const submit = vi.fn();
  render(<form onSubmit={(event) => { event.preventDefault(); submit(); }}>
    <SliceSettings selected={manual} process={manual.settings} suggestions={[]} options={options} editable
      choose={vi.fn()} change={vi.fn()}>{null}</SliceSettings>
    <button type="submit">Slice</button>
  </form>);
  const more = screen.getByText("More settings");
  await user.click(more);
  const speed = screen.getByRole("spinbutton", { name: /Outer wall speed/ });
  await user.type(speed, "3{Enter}");
  expect(screen.getByRole("alert")).toBeVisible();
  await user.click(more);
  await user.click(screen.getByRole("button", { name: "Slice" }));
  expect(submit).not.toHaveBeenCalled();
  expect(speed).toBeVisible();
  await user.type(speed, "0{Enter}");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(submit).not.toHaveBeenCalled();
});

it("keeps a manual selection visible alongside late recommendations without duplicating settings", async () => {
  const user = userEvent.setup();
  const props = { editable: true, suggestions: [suggestion], options, choose: vi.fn(), change: vi.fn() };
  const display = (selected: Preset) => <SliceSettings {...props} selected={selected} process={selected.settings}>{null}</SliceSettings>;
  const { rerender } = render(display(manual));
  expect(screen.getByRole("button", { name: manual.name, pressed: true })).toBeVisible();
  await user.click(screen.getByRole("button", { name: suggestion.name }));
  expect(props.choose).toHaveBeenCalledWith(suggestion);
  rerender(display(suggestion));
  expect(screen.getByRole("button", { name: "Fuzzy skin" })).toHaveTextContent("Outer contour");
  await user.click(screen.getByText("More settings"));
  expect(within(screen.getByRole("group", { name: "Surface" })).queryByRole("button", { name: "Fuzzy skin" })).toBeNull();
});

it("brings a recommended numeric setting into the same sliders as walls and infill", () => {
  const change = vi.fn();
  const preset = { ...suggestion, settings: { ...manual.settings, overrides: { outer_wall_speed: 52 } } };
  render(<SliceSettings selected={preset} suggestions={[preset]} process={preset.settings} options={options} editable
    choose={vi.fn()} change={change}>{null}</SliceSettings>);
  expect(screen.getByRole("slider", { name: "Outer wall speed, slider" })).toHaveValue("52");
  expect(screen.queryByRole("spinbutton", { name: "Outer wall speed" })).toBeNull();
});

it("shows the inherited value without submitting it and restores it after clearing", async () => {
  const user = userEvent.setup();
  const change = vi.fn();
  function Editor() {
    const [process, update] = useState(manual.settings);
    return <SliceSettings selected={manual} process={process} suggestions={[]} options={[{ ...options[2]!, inherited: 180 }]} editable
      choose={vi.fn()} change={(next) => { update(next); change(next); }}>{null}</SliceSettings>;
  }
  render(<Editor />);
  await user.click(screen.getByText("More settings"));
  const speed = screen.getByRole("spinbutton", { name: "Outer wall speed" });
  expect(speed).toHaveValue(180);
  expect(change).not.toHaveBeenCalled();
  await user.clear(speed);
  await user.type(speed, "120");
  await user.tab();
  expect(speed).toHaveValue(120);
  await user.clear(speed);
  await user.tab();
  expect(speed).toHaveValue(180);
  expect(change).toHaveBeenLastCalledWith({ ...manual.settings, overrides: {} });
});
