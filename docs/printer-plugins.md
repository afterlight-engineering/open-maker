# Printer and slicer plugins

The [interfaces](../open_maker/printing/sockets.py) describe what Open Maker asks of printers and slicers. A slicer reports its name and version, finds settings for the selected printer and material, and returns a file with its time, layers, grams, time spent on supports, and warnings. A printer reports its state, loaded material, JPEG picture and available controls.

## Declare a print plugin

Place `open-maker.json` beside the plugin's usual manifest. Set `fills` to `printer` or `slicer`, `server` to the local server name in `.mcp.json`, and `calls` to the mapping from Open Maker operations to MCP tool names. A slicer declaration could look like this.

```json
{
  "fills": "slicer",
  "server": "local-slicer",
  "calls": {
    "here": "slicer_info",
    "settings": "find_settings",
    "slice": "slice_plate"
  }
}
```

A printer declares `state`, `loaded`, `can`, `send` and `start`. It may also declare `picture`, `pause`, `go_on`, `stop` and `light`. Its `can` result lists the controls to show. Open Maker sends the interface's named arguments and accepts MCP structured results or one JSON text result. In structured results, wrap lists, strings and nulls in an object with the key `value`. A slicer writes its result beside the supplied input and names that file in its answer. [MCP tool results](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)

Open Maker starts a plugin program locally with the person's rights after they allow its command and open Print. A print plugin's MCP programs are reserved for the desktop Print panel. Open Maker waits up to ten seconds per tool call. If the connection goes away, the panel reports `unseen`. Reopen Print to connect again. Open Maker never resends a command on its own.

## Desktop routes

All routes require the local Open Maker session. The hosted service refuses these routes. The table uses paths under `/api/printing`. Read results under `data` in the usual Open Maker response. An error has `ok: false` and an `error` with `code` and `message`.

| Method and path | What it takes and returns |
| --- | --- |
| `GET /api/printing` | Lists enabled printer and slicer plugins, permission status, and any open panel. |
| `POST /open` | Takes a `printer`, a `slicer`, or both by plugin name and returns a `panel` with `id`, `state`, `can`, `loaded` and the current `job`. Show only controls in `can`. An unseen printer has empty capability and filament lists. |
| `POST /slice` | For a plugin slicer, pass the `panel` ID, `design`, version `number`, `material`, `use`, `supports` and `brim`. For an installed slicer, pass the panel ID and the estimate request below, including `slicer`. Both return a `job` with an `id` and slice measurements. |
| `POST /send` | Takes the `panel` and `job` IDs and uploads the current sliced file. |
| `POST /confirm` | Takes the `panel` and `job` IDs plus `plate_empty: true`. Returns a one-use `word` for that upload. |
| `POST /start` | Takes the `panel` and `job` IDs and the `word`. The word expires after two minutes and is consumed before the command is sent. |
| `POST /pause`, `/go-on`, `/stop`, `/light` | Take the `panel` ID. The light also takes `on` as a boolean. |
| `POST /close` | Takes the `panel` ID and closes its plugin programs. |

If the start answer is lost, check the printer before confirming another start. Turning off a driver or revoking its permission closes the panel, ends the programs and discards the prepared job. Drivers inherit runtime variables such as PATH, home and temporary folders, plus the variables in their approved command. They still run with the person's rights.

## What the installed slicer needs

Call `POST /api/slicing/slicers` with `{}`. Each entry in `slicers` has a `name`, `installed` flag and installation `link`. The `appimage` flag says whether a Linux AppImage may be selected. Only pass the absolute path of a slicer the person chose and trusts. Before running an AppImage, Open Maker asks the person to select the same file in Zenity or KDialog. The approval lasts until the file changes or Open Maker closes. Enabling an AI plugin does not install its desktop application. If no slicer is available, offer the 3MF download and the installation links.

The person must choose a matching filament printer in Open Maker and a printer, process and filament in their slicer. A custom build volume alone cannot identify a machine profile. A mismatch returns `slicing_wrong_printer`. An incompatible layer height returns `slicing_incompatible`.

## Background requests

Pass `"background": true` to an estimate, support comparison or native print preparation. The response gives a `ticket` when queued. Send it to `POST /api/slicing/status` as `{"ticket":"…"}`. While the state is `waiting` or `running`, keep the other checks visible. On `done`, use `result`. On `failed`, read `error.code` and `error.message`. Discard results when the design, version, plate or printer changes. A ticket never sends a file or starts a printer.

Open Maker runs one native job at a time and accepts up to eight unfinished requests. It keeps up to 32 tickets in memory. `slicer_busy` means the queue is full. Without the background option the caller waits for the same result. Each individual slicer process has five minutes.

## Local slice estimates

`POST /api/slicing/estimate` takes `design`, saved version `number`, and the installed `slicer` name. On Linux it also accepts the existing optional `appimage` path. Set `use` to `auto` or omit it to ask the selected AI. An optional `intent` gives a goal in up to 600 characters. Otherwise Open Maker uses the local request that made this version, when available.

The AI sees the shape checks, selected printer, nozzle and filament types, and the settings it can choose. It can select the slicer's process preset or a compatible `looks`, `every_day`, or `strong` preset. Open Maker applies the choice and determines supports and brim from the geometry. Send one of the three preset names or `profile` as `use` to slice without an AI request. The AI choice is cached in memory per model, request and shape. Each plate gets one plan.

The response includes `seconds`, `layers`, `grams`, `warnings`, the slicer `version`, `supports`, `brim`, and a `plan` with `source`, `use`, `reason`, and `settings`. The settings are the process values Open Maker passes to the slicer. Some values come from an inherited profile and may be absent from the response. If the AI is unavailable or returns an invalid answer, the request fails before slicing and the caller can offer a manual preset.

The following request estimates the saved version with the selected AI. Show the person when an action will involve their AI. A manual preset is suitable for a local estimate without a model call.

```json
{"design":"lid-123456","number":1,"slicer":"Bambu Studio","use":"auto","intent":"A snap-on lid","background":true}
```

For one plate the result includes `plate` (counting from 1) and its `parts`. A design spread over multiple plates returns `plates`, total `seconds`, total `grams`, summed `layers` and combined `warnings`. Each plate has its own measurements. Pass `plate` to request one plate.

## Resin slicing

Select the exact Saturn 4 Ultra model with `POST /api/printer`. The [12K](https://global.elegoo.com/products/saturn-4-ultra-12k-10inch-monochrome-lcd-resin-3d-printer) and [16K](https://us.elegoo.com/products/saturn-4-ultra-16k-10inch-monochrome-lcd-resin-3d-printer) have different screen resolutions and bed sizes. Pass `design` to `POST /api/slicing/slicers` to include a design's printer override. For resin, `installed` requires both PrusaSlicer and UVtoolsCmd. Check `prusa` and `uvtools` individually to see which is missing.

Send this body to `POST /api/slicing/estimate` with an existing design and version. Poll the usual status route.

```json
{"design":"lid-123456","number":1,"slicer":"PrusaSlicer","plate":1,"background":true}
```

The result names the printer, parts, plate, total plates (`plates_total`), layer count (`layers`), layer height (`layer_mm`), check `rows`, `warnings` and a local `download` URL. GET that URL in the same session to save the .goo file before slicing the next plate. The latest file stays in memory and expires when a new resin slice replaces it or Open Maker closes. Each plate must be requested separately.

`POST /api/check` and the AI check show islands, trapped resin and suction for the last measured design version. The heights include supports. Each row stays marked for review until every plate has a measurement. Changing the mesh, print orientation or printer invalidates the measurements for that setup.

Tested with PrusaSlicer 2.9.8 and UVtoolsCmd 7.2.4. The trial profile uses 0.05 mm layers, automatic supports, a pad around the object and exposure times of 30 seconds for bottom layers and 2.5 seconds for normal layers. Verify the exposure settings for the resin before printing. For the hardware check, open a 20 × 20 × 1 mm block on the matching Saturn and compare the displayed layer count against the returned count of 20. Previewing the file is enough for this check.

## Support differences

First call `POST /api/check` as usual. When `hangs` or `hangs-N` says `look`, call `POST /api/check/supports` with the same `design`, `number` and `background: true`. A comparison reuses the last successful preset for this printer, design version and plate. Without an earlier estimate it tries Every day. Optional `slicer`, `use`, `intent`, `appimage` and `plate` select a specific setup. Only explicit `use: "auto"` can ask an AI on this endpoint.

A single part gives `supports` with the measured difference in `seconds`, `grams` and the `part` name. A selected setup also gives `use` and `slicer`. For several parts, read the `parts` array. Each measured part includes its check `row`, `plate`, name in `part`, `seconds`, `grams`, `slicer` and `use`. Each is measured alone, lying as it will print. Shared supports make those costs unsuitable for adding together.

Keep the original warning for a null or missing measurement. Below 120 seconds show a good row. Above 300 seconds offer to ask for a design that needs less, including the part and both measurements. No support check changes a design by itself.

## Prepare a native print

Open a printer plugin with `POST /api/printing/open`. Send the estimate request to `POST /api/printing/slice` with that `panel` ID. For multiple plates, choose one with `plate` first. Open Maker prepares a fresh private 3MF for the printer. A file supplied by the page or left beside a shared design is never the source of the native print job.

Check the returned job's `printer`, `design`, `number`, `plate`, measurements and `plan`. Use its `id` as `job` for send, confirm and start. Replacing the job, changing printers or closing the panel invalidates the previous confirmation. The caller must obtain the person's confirmation before starting.

## Try the simulated flow

Run `uv run pytest -q tests/test_printing.py tests/test_printing_routes.py tests/test_slicing.py tests/test_support_cost.py`. The tests run through slicing and sending a fixture file, the start confirmation, and a ten-second simulated print. They also exercise all ten faults, a crashed or silent plugin, and the hosted and AI boundaries. The in-app Print panel is in [issue #69](https://github.com/afterlight-engineering/open-maker/issues/69).

## Printing a Saturn plate

Use the authenticated desktop session on a trusted local network. Discovery runs only on request. SDCP v3 uses unencrypted LAN traffic. Anyone who can impersonate a printer on the network could see the file. Check the name and address against the machine before sending.

1. POST `/api/printing/discover` with `{}`. Open Maker broadcasts once on UDP 3000 and listens for two seconds. Each entry in `printers` has an opaque `id`, `name`, `model` and `address`. The next search replaces these IDs and they expire after two minutes. Discovery accepts private IPv4 replies for the Saturn 4 Ultra.
2. POST `/api/printing/open` with `{"saturn":"<id>"}`. Check `panel.printer` against the design's chosen printer. The screen resolution determines the 12K or 16K profile. The connection uses port 3030.
3. POST `/api/printing/slice` with the panel ID and the resin estimate fields above, including `"slicer":"PrusaSlicer"`. A background job uses the usual slicing ticket. The returned `job` includes the checks, warnings, plate, layers and download URL. Review the trial profile and the UVtools findings. Changing the printer, replacing the resin slice or changing the saved geometry invalidates the plate.
4. POST `/api/printing/send` with `panel` and `job`. This sends the plate from Open Maker's memory. The request can take several minutes. Poll `GET /api/printing` to see the panel state. Closing the panel cancels the remaining chunks.
5. After the person checks the machine, POST `/api/printing/confirm` with both IDs and three booleans set to true, `plate_empty`, `enough_resin` and `lid_on`. POST `/api/printing/start` with the IDs and the returned `word`. Each word works once for up to two minutes. Open Maker sends one start command, then waits up to 60 seconds for the Saturn to report that file as active or complete. If confirmation is lost, inspect the machine before taking any further action.
6. Poll `GET /api/printing` for layer, total layers, progress and seconds left. Use the usual `/pause` and `/go-on` routes. `/stop` also requires `confirmed: true`. On completion, `panel.after` lists the six steps in order, beginning with gloves. Each new plate needs its own slice and manual confirmations.

The [SDCP v3 specification](https://github.com/cbd-tech/SDCP-Smart-Device-Control-Protocol-V3.0.0) and [Saturn 4 Ultra device notes](https://github.com/alfiedennen/sdcp-saturn-4-ultra) describe the messages. The local simulator exercises the wire format. Hardware acceptance still needs a captured exchange and a small print sent from Open Maker on a real Saturn.
