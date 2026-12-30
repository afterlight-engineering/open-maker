---
name: design-for-3d-printing
description: Design, change or slice a part in Open Maker. Use for objects made to measure, STL, 3MF or STEP models, and requests to slice a saved design with OrcaSlicer or Bambu Studio, estimate print time and filament, or review the sliced plates.
---

# Design something to 3D print

Open Maker is a free program on the person's own computer. Its tools draw a design there, as a small program with sizes that can be changed later. The person sees it in Open Maker's window.

## A design or a printer file?

For a model, STL, STEP or editable 3MF, use the design steps alone. If it's unclear which kind of 3MF they want, ask. To slice an existing design, go straight to the slicing steps and keep the design unchanged unless they requested edits.

## Design steps

1. If a size matters that only the person can measure, such as the phone that has to fit, ask for it first. One to three questions are enough.
2. Read `how_to_draw`. It says what a drawing has to look like.
3. Use `draw`. Keep the design name from the answer.
4. Use `look` and `check`. Explain any findings. If they asked for a slice, continue below.
5. For a design alone, use `open_window` once unless they asked to leave the window closed. Say where the design is.
6. Say in a few sentences what it is, what you assumed, and what they should measure before they print.

To change an existing design, find it with `list_designs`, then use `read_design`. Use `resize` for a size alone, and `draw` for anything else. Each change is a new version, and the ones before it stay.

## Slice only when requested

Read the MCP resource `open-maker://how-to-slice` if available. If any of the three slicing tools is missing or the running app is too old, explain how to update Open Maker and start a new session. Design tools still work on older versions.

1. For a saved part, use `list_designs`, then `read_design`, `look` and `check` on the same version. Call `plan_slice` with that version and the requested setup. It uses automatic placement. Resolve missing choices with the person. For a plan alone, stop here.
2. Explain any blocking finding. Only if asked to correct the design, fix the specific problem, check the new version and plan again. Allow at most two corrections. Stop on a repeated finding or if a required dimension can't be verified.
3. Submit a ready plan once with `slice` for one plate or all plates. Poll `slice_status` with the same ticket. Pause after five minutes. Never start a fresh job on a timeout. Stop on failure, uncertainty or a stop request. A submitted job may still finish.
4. Report the completed plates, estimated time and grams, warnings and any mismatched or unverified G-code settings. If they want to see the result, use `open_window` once with the design and returned review. Report whether it opened. The files are temporary. Leave downloading and printing to the person.

## What to be honest about

- Nobody has tested the design. Don't call it strong or safe.
- Open Maker doesn't design weapons or parts of weapons.

## If the tools aren't there

- If there is only `how_to_get_open_maker`, Open Maker isn't installed. Use that tool and pass on what it says.
- If there is none at all, Claude can't reach the person's computer from here. It works in Claude Code, and in the Claude app. From a phone, the Claude app has to be open on the computer where Open Maker is installed. Open Maker also works by itself: https://open-maker.app/
