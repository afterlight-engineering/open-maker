# Slice a saved design locally

Open Maker can ask an installed OrcaSlicer or Bambu Studio to produce a sliced 3MF containing G-code. The model 3MF remains a separate editable export. Slicing requires no pairing, camera or printer on the network. These routes are unavailable on the hosted service.

## Save a printer setup

In **Print**, choose **Add printer**. Give it a name and pick the model, nozzle, material, build plate and filament profile. Leave **Slicer** on **Use default** to follow the default in Print, or choose a specific slicer for this printer. Switching slicers keeps compatible choices and flags anything you need to replace. You can save several setups for the same model. Prepare starts with the first matching saved setup. It remembers your choice of a named profile or **Custom** on this device. A different printer selected for a design takes precedence. Editing a setting in Prepare only affects this slice. Open the saved printer in Print to update or delete it.

Profiles stay in this browser or desktop app. They describe the setup you intend to use and cannot detect the spool on a physical printer. If a saved profile is unavailable, choose another setup or edit it in Print. If a slicer is missing, press **Install OrcaSlicer** or **Install Bambu Studio** in **Print** or **Prepare**. Open Maker downloads it, compares its checksum and starts it once. It needs no administrator and never touches a slicer that you installed yourself. **Settings**, **Programs** updates or removes it. If you install one yourself, open it once and select **Refresh slicers** in Print, or open the **Slicer** menu in Prepare. You can also use **Open Plugins** in Prepare to enable a slicer, or download the model 3MF to slice elsewhere.

If you have no printer or saved setup, choose a printer in **Prepare** before slicing. The estimated 256 × 256 × 256 mm build volume does not count as a passed fit check.

## From Adjust to a saved file

1. Save the design in **Adjust**, then choose **Print**. **Prepare** shows print checks for the chosen printer. Open the printer picture to search installed models by manufacturer. Select the slicer, material, build plate and filament profile. If the slicer has no compatible profile, Prepare keeps your saved printer until you choose another one. Adjust saves the design colour. Prepare compares it with the selected filament profile. Changing the print colour leaves the design alone.
2. In **Prepare**, select an object to highlight it. Shift-click, Ctrl-click or ⌘-click more parts to change the selection. Use the buttons at the bottom or right-click a selected part for **Duplicate**, **Centre on plate**, **Move to new plate** and **Delete copy**. Delete or Backspace removes a selected copy. One instance of every original part stays in the layout. Drag an object on the bed to move it. Drag empty space to orbit the camera. Press Escape to cancel a drag. In the toolbar below the viewer, choose **Add plate** to create an empty bed. Right-click an object and choose **Duplicate on plate 2**, or select it and press Ctrl+C or ⌘C. Without an empty bed, the copy goes on the same plate if it fits. **Arrange** centres and spaces the objects on each plate separately. You can also drag an object onto the new bed if another object remains on the original bed. Open **Position** to enter exact X and Y coordinates, move between beds or reset the arrangement. Only occupied plates are sliced.
3. Choose **Slice** to use the current settings, or **Slice settings** to review and edit them first. For Open Maker, Codex or Claude Code, the button names the AI that will check your settings. For example, **Slice with Codex** shares the measurements and print setup with your signed-in Codex account, then runs the local slicer. Choose **Slice without AI** to skip that check, or open **Slice settings** to edit locally. You can also request a check in Adjust. When using an API key, opening settings or slicing can request a recommendation. Chat shows the measurements and explains the choice. Manual settings take precedence. For multiple plates, choose a plate or **Slice all**. The slicer runs one plate at a time. When only some plates need a brim, Open Maker applies it automatically to those plates. Changing **Brim** applies your choice to every plate. Choose **Use automatic brims** to restore the individual settings. If a plate fails, Open Maker identifies it and discards the incomplete batch.
4. In **Preview**, switch plates to review estimates and warnings. Choose an unsliced plate to slice it with the same settings. Each finished plate remembers its layer. Scrub the timeline to inspect a layer. Choose a thumbnail in the plate panel to switch plates. On a phone, swipe through the plate strip above the timeline. Tap the controls beside the layer count to open the inspection tools. Open **G-code** to see its numbered moves in a separate panel. Drag the wide timeline to see each layer’s last moves immediately. Pause to load the complete layer. The slider under the code steps through moves within that layer and highlights the matching line. Use the arrows to step one command at a time. **Toolpaths** controls colour and layer isolation. Expand **Visible features** for individual filters. For example, hide outer walls to see infill or show **Travel** to see moves without extrusion. These filters leave the file unchanged. The viewer reads the completed file. Large previews sample the overview and fetch the selected layer in detail.
5. Open Maker saves the latest successful native slice in the numbered version folder as `sliced.gcode.3mf` or `sliced.gcode`. A batch saves one combined 3MF. Download a copy before slicing that version again if you need both results. **G-code** saves just the instructions for this plate. For a batch, **All plates** saves a single print-only `.gcode.3mf` with all the reviewed toolpaths and plate previews. The second button saves the active plate. The text links save its raw `.gcode` or a ZIP of separate G-code files for every plate. Use the model download to edit geometry. On a phone, open **Download** and look under **Printer files**. All downloads use the reviewed files. Downloading never runs the slicer again or contacts a printer.

Refreshing the tab keeps you in Adjust, Prepare, slice settings or Preview for that version. Returning to Adjust leaves the saved file available through Preview. If you reload this tab while the slicer is running, Open Maker follows the existing job. It checks the design version, settings and plate layout again before showing the download. Following a running job requires session storage and the same running server. The same browser can reopen the most recently saved review for each design after a server restart. The browser keeps the panel selections. The local server reuses the last plate layout and slice checks while the model, placement, printer, slicer and settings match. It still checks the files on disk. It can reuse the last encoded overview up to 32 MiB when the sliced bytes match. On a Mac, looking up the same slicer again reuses its signature check until the app’s files change. Running the slicer always requires a fresh check. Changed profiles, changed model data and externally edited files require a fresh review.

Open Maker keeps individual plate copies in its settings folder only for the most recent successful slice of each design. Saving a slice for another version clears those copies. The printable file stays in its version folder. To review those plates again, slice that version again. A slice of a single plate needs no copy, so you can still reopen it. At startup, Open Maker clears old copies, and those of designs that are in none of your folders any more. If it can’t read all of your folders, it leaves the copies of designs it didn’t find. When such a design comes back with its folder, you can slice it again as before. Designs in **Deleted** keep their latest review until you remove them permanently.

In chat, ask “slice it” for the selected plate or “slice all plates”. The `prepare` tool requests the local slice using the current settings after checks. This does not invoke a separate AI review or send anything to a printer.

Return to **Prepare** to edit the settings. If nothing changed, **Download sliced file** reopens the reviewed result. A changed design, printer or slice setting requires another slice.

In local chat, ask “Use the X2D in OrcaSlicer and keep these dimensions.” The AI can look up the installed profile and select it for this design. Prepare opens with the selected printer and checks the same design again. The workshop default stays the same. You still choose when to slice and download.

## Slicing from a connected agent

An [external agent](connect.md#slice-a-saved-design) can prepare a saved design with the installed OrcaSlicer or Bambu Studio. It uses the chosen printer and the design's own override, if any. A named setup stored in your browser, changes in Prepare and copies you placed by hand stay in that window. The agent uses automatic placement and one filament profile for the requested plates. It cannot run a community slicer, ask another AI for advice or send a file to a printer through these tools.

The agent calls `plan_slice` to check the version, setup and plate layout. Planning generates no G-code. To run the job it calls `slice` with a plan and one plate or all plates, then reads `slice_status` with the ticket. A failed batch has no partial download. On success, `open_window` with the review opens **Preview** for the completed plates. Opening the review and switching between them use the existing files. To change the setup or slice another plate, open **Prepare**.

**Download agent results before closing Open Maker.** This review lives in memory and leaves the last saved print file untouched. It can expire as newer reviews arrive. Changing the design or printer can invalidate it. If it expires, request a new slice for the current version. The [agent guide](../open_maker/ai/how-to-slice.md) has an example.

## Where the settings come from

- [The saved printer](printers.md) supplies the model and build limits. A design override takes precedence over the workshop default. Supplying a different printer name in a slice request fails.
- `GET /api/printing` lists detected local engines in preference order, then [community slicers](slicer-plugins.md). With no explicit choice, Open Maker uses OrcaSlicer if installed, then Bambu Studio. A plugin always requires explicit selection and approval.
- Each native engine uses its own installed factory profiles. **Nozzle** lists diameters with a usable machine, process and filament profile for this model and bed size. Open Maker prefers 0.4 mm, otherwise the smallest supported diameter. Changing it refreshes filament choices, layer height limits and placement. The choice lasts for this design session. Custom dimensions alone cannot select a native machine.
- For machines with two equal nozzles and known rectangular reach, Open Maker plans single-filament prints within the area both nozzles can use. It keeps the physical bed origin and limits height to the lower of the two reaches. Mixed nozzle sizes and unknown reach remain unsupported.
- The selected engine supplies compatible filament profiles, plates and colour charts. With Filament colours enabled, a missing chart can come from the bundled SpoolmanDB catalogue for the same maker and product line. All temperatures and machine settings still come from the slicer.
- Prepare matches the design to a single shade using the same perceptual distance as [design generation](filaments.md). It previews a close match automatically. Choose **Use design colour** to keep the original hex. **Other brands** compares the current preview colour with compatible shades for this printer, nozzle, material and plate. It ranks the nearest shades from up to two other brands locally in OKLab, even when the colours differ. Selecting one changes the print profile and shade. The saved design remains unchanged. The adapter reports when it detects a different colour in the exported file.
- `POST /api/printing/open` with a slicer name returns its version and supported controls. Use only those keys and values for process overrides. The app calls `/api/printing/advice` for a review. The provider gets the goal, printer, nozzle, material types, eligible presets, limits and measurements including bed contact and steep overhangs. Design code, file paths and chat history stay local. The AI can choose a compatible preset and tune layer height, wall count and infill within the adapter and nozzle limits. Each plate gets its own support and brim checks. Manual choices take precedence. The app reuses the review for the same setup. If advice fails, retry or continue with manual settings.
- For native engines, an optional `layout` lists every part. You can add copies until the layout has 64 objects. Larger designs can move every original part. Each entry supplies `name`, one-based `plate` and centre coordinates `x` and `y` in millimetres from the bed origin. Repeat a part name for a copy. Include all original parts and omit empty plates. Open Maker checks the layout before slicing.

On macOS, Open Maker checks the publisher and signature of the app bundle before using it. Install a signed release of OrcaSlicer or Bambu Studio from its publisher. A modified app bundle, including one with extra output files inside, may fail verification. Keep exports outside the app. The Mac slicer runs with direct network access denied and writes limited to its temporary workspace and the null device.

### Checking the exported file

Open Maker reads the actual G-code in each native sliced 3MF. It compares layer height, wall count and infill in the embedded settings with the requested values. It counts layer markers, looks for extrusion on each layer and compares successive deposition heights, allowing a different first layer. A variable step or missing data can leave part of the check inconclusive. These checks do not measure wall count or infill from the paths and cannot predict a successful print.

**Slice with Open Maker**, **Slice with Codex** and **Slice with Claude Code** request advice before slicing and review the resulting summary afterwards. The local findings remain visible if the second request fails. **Slice without AI** keeps the checks local. To ask later, choose **Review G-code summary** in Layers.

For the final review, post the retained `job` or `batch` ID with `advice_provider` to `/api/printing/advice`. The server checks the saved revision and printer and uses only its retained results. One request covers all plates in a batch. The AI receives plate numbers, requested and exported process values, layer and extrusion measurements, issue codes, warning counts and a bed-temperature warning flag. File contents, paths, profile names and job IDs stay local.

### Optional AI advice

For Open Maker or a personal API key, send `advice_provider` as `open-maker` or `api-key` for both checks. The settings check can run in the background. The account and model must still match when the worker starts. Open Maker uses your signed-in account and credits for each check.

For Codex and Claude Code, use a foreground request while the worker is idle. The CLI can switch accounts without telling Open Maker. Before each request, check the signed-in account in the CLI.

1. Show the provider, what the check shares and any goal before the person chooses the named action. The named slice action covers the settings and final summary checks. Each sends a separate request with its own confirmation. The standalone review covers just the file summary. Loading Prepare, opening manual settings or changing a printer cannot give permission to send to a CLI.
2. Post the requested settings and goal to `/api/printing/advice` without `background`. Include `advice_provider` for the chosen CLI (`codex` or `claude-code`). The server rejects a different provider and returns HTTP 409 with `confirm_advice` for the matching CLI.
3. Only for that click and a matching `error.fields.provider`, repeat the same request once with `confirm_cli` from `error.fields.confirm_cli`. This token is bound to the request and expires after 60 seconds. Stop on another challenge. If a client has no prior confirmation, ask before sending. Open Maker cannot verify which account the CLI has signed in.

## Try a slice

Use the existing local session and a saved version with no outstanding edits. Replace the design ID below. The following example assumes an A1 and an installed OrcaSlicer.

```json
{
  "design": "your-design-id", "number": 1, "slicer": "OrcaSlicer",
  "material": "PLA", "use": "every_day", "plate": 1,
  "process": {"wall_loops": 3, "sparse_infill_density": 22},
  "background": true
}
```

1. Post the design, version and engine to `/api/printing/filaments`. Include the original hex `colour` for a per-profile match. Pass the same `nozzle` diameter in millimetres for profile discovery, plate layout, advice and slicing. Use an exact `filament_profile` name, `plate_type` and optional hex `colour` from that selection.
2. Post the settings to `/api/printing/plates` to see the nozzle, part names per plate and suggestions for supports and brim. For named parts, `arrangement` contains the bed dimensions and each part’s plate number, rotation (nine row-major entries) and box centre in millimetres from that plate’s origin. Use the same settings when slicing. Explicit booleans override the suggestions. A brim can change the number of plates.
3. Post to `/api/printing/slice`. Specify a plate number, or replace `"plate": 1` with `"all_plates": true` for a batch on either native engine. A single plate may omit its number. The presets are `looks`, `every_day` and `strong`. Process edits override the preset.
4. With `background` enabled, post the returned `{"ticket":"…"}` to `/api/printing/status`. States are `waiting`, `running`, `done` and `failed`. A completed slice includes a job ID, plate, settings, layers, estimated seconds and grams, and warnings. Native results also include the resolved profile and engine version. During a batch, `plate` and `plates` report the current number and total. A completed batch returns a `batch` ID, combined `.gcode.3mf` `filename` and ordered `files` with one slice result per plate. Use each file’s job ID for previews and individual downloads. Without background mode the call returns the result directly.
5. To compare support costs, post `{"job":"…"}` to `/api/check/supports`. This varies only supports. A design and version alone use the most recently reviewed setup for that plate when available. A null estimate means there is no measured comparison. It does not mean zero cost.

## How supports are chosen

Prepare checks the actual print orientation. It measures steep downward faces away from the bed, discounts faces resting on another solid and looks for flat bridges up to 10 mm between two walls. More than 15 mm² remaining suggests supports. Complex meshes with more than 24 distinct flat overhang heights get a conservative recommendation. The design check uses the same calculation. Needing supports alone is no reason to redesign a part. Check that the supports will be accessible for removal, especially near joints and inside cavities.

The AI sees the measurements. In **Slice settings → Supports**, **Automatic** enables support generation only on plates where it is recommended. **On** and **Off** override that choice for every plate. The slicer chooses the actual paths. Open Maker compares the exported support flag and counts layers with labelled support extrusion. Missing evidence or a mismatch appears in the G-code check. In **Preview**, turn on **Toolpaths → Colour by feature**. Expand **Visible features** and hide **Support** or **Support interface** to inspect the contact area. Visibility changes only the preview. Turn supports off in settings and slice again to change the file.

## Limits and verification

One worker handles at most eight outstanding requests. Open Maker keeps up to four reviews (single files or entire batches) in memory, up to 256 MiB in total. Each output may be up to 128 MiB. Temporary working files are removed when the job finishes. Tickets and file IDs have separate lifetimes. An expired file returns 404. Use the job ID from the slice result with the local session. There is no route to send a file to a printer.

| GET request | Returns |
| --- | --- |
| `/api/printers?slicer=OrcaSlicer` | Installed factory models for the named engine |
| `/api/printing?preview=JOB` | Layer heights and toolpaths, with a sampling stride for large previews |
| `/api/printing?thumbnail=JOB` | The selected slicer’s plate preview PNG if present |
| `/api/printing?preview=JOB&layer=2` | The second layer and its move commands as [last segment, source line, instruction], with one-based indices |
| `/api/printing/download?job=JOB` | The retained slicer output |
| `/api/printing/download?job=JOB&format=gcode` | Raw G-code or the single plate’s G-code from the archive |
| `/api/printing/download?batch=ID` | One sliced 3MF containing all plates |
| `/api/printing/download?batch=ID&format=gcode` | ZIP of the individual G-code files |

Preview and download recheck the saved version, design and printer. Open Maker checks each native 3MF for a single readable G-code file before making the batch available. Slicing the same plates again with unchanged settings can reuse the reviewed files. A missing preview does not change the retained output.

Native slicing supports rectangular beds with a zero origin, a single filament per plate and by-layer printing. The layout keeps print-in-place geometry together and places named parts in their print orientations. Unsupported layouts, mixed materials and reserved-area collisions need review in a slicer. Export a model 3MF in those cases.

The native adapter checks the exported settings, layer count, printable object count and object extrusion moves. It recognizes unique labels, Orca object IDs and Klipper object markers. It checks the G-code checksum when available. Native archives use stored or deflated entries and are limited to 2,048 entries and 512 MiB uncompressed. The G-code scan has a 60-second limit. This does not certify every toolpath or establish print safety. A community adapter remains responsible for its own G-code.

Run `uv run pytest tests/test_local_slicing.py tests/test_slicing_plates.py tests/test_slice_batch.py tests/test_manual_layout.py tests/test_native_slicing.py` for isolated checks. On a Mac with both applications installed, run `OPEN_MAKER_TEST_SLICERS=yes uv run pytest tests/test_installed_slicers.py` to verify two objects, their orientation and placement, process settings, support comparisons and G-code with both engines. These tests also use the Creality Ender-3 V2, Creality K1, Elegoo Neptune 4 and Bambu Lab P1S profiles. This uses temporary settings and never sends a job.
