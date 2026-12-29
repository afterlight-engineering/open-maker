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
| `POST /slice` | Takes the `panel` ID, `design`, version `number`, `material`, `use`, `supports` and `brim`. Returns a `job` with an `id` and slice measurements. |
| `POST /send` | Takes the `panel` and `job` IDs and uploads the current sliced file. |
| `POST /confirm` | Takes the `panel` and `job` IDs plus `plate_empty: true`. Returns a one-use `word` for that upload. |
| `POST /start` | Takes the `panel` and `job` IDs and the `word`. The word expires after two minutes and is consumed before the command is sent. |
| `POST /pause`, `/go-on`, `/stop`, `/light` | Take the `panel` ID. The light also takes `on` as a boolean. |
| `POST /close` | Takes the `panel` ID and closes its plugin programs. |

If the start answer is lost, check the printer before confirming another start. Turning off a driver or revoking its permission closes the panel, ends the programs and discards the prepared job. Drivers inherit runtime variables such as PATH, home and temporary folders, plus the variables in their approved command. They still run with the person's rights.

## Try the simulated flow

Run `uv run pytest -q tests/test_printing.py tests/test_printing_routes.py`. The tests run through slicing and sending a fixture file, the start confirmation, and a ten-second simulated print. They also exercise all ten faults, a crashed or silent plugin, and the hosted and AI boundaries. The in-app Print panel is in [issue #69](https://github.com/afterlight-engineering/open-maker/issues/69).
