# Add a printer

A printer plugin lets Open Maker send a reviewed slice to a printer, start it after the person said yes, and see how far it is. It works like [a slicer plugin](slicer-plugins.md), with the same permission: its program runs on your computer with your rights, is kept out of the AI's tools, and ends when the plugin is switched off.

**There is no window for it yet.** The addresses below work, and nothing in Open Maker shows them. The panel is [issue 69](https://github.com/afterlight-engineering/open-maker/issues/69).

## What a plugin declares

Put an `open-maker.json` at the root of the repository, beside the usual `.mcp.json`. `server` is the name of its MCP server, and on the right stand the names of its tools.

```json
{
  "fills": "printer",
  "server": "local",
  "calls": {"state": "status", "loaded": "filament", "can": "controls", "send": "upload", "start": "print", "pause": "pause", "go_on": "resume", "stop": "stop", "light": "light"}
}
```

`state`, `loaded`, `can`, `send` and `start` have to be there. The other four may be left out, and then they get no button.

| Call | It gets | It answers |
| --- | --- | --- |
| `state` | Nothing | `state`: `ready`, `heating`, `printing`, `paused`, `done`, `failed` or `unseen`. `done` from 0 to 1, `layer`, `layers`, `seconds_left`, `nozzle_c`, `bed_c`, and `error`. What it doesn't know is null |
| `loaded` | Nothing | A list with `slot`, `material` and `colour` for each filament |
| `can` | Nothing | Which of `pause`, `stop` and `light` this printer has |
| `send` | `file`, the path of the sliced file | The name that the file has on the printer. The path is gone after the answer, so copy the file first if it takes longer |
| `start` | That `name`, and the `word` of this yes | Anything |
| `pause`, `go_on`, `stop` | Nothing | Anything |
| `light` | `on` | Anything |

An `error` has a `kind`, a `code` and a sentence in `says`. The kinds are `filament_out`, `filament_stuck`, `nozzle_clogged`, `came_loose`, `temperature`, `door_open`, `plate_wrong`, `storage`, `no_answer` and `other`.

Use MCP structured content, wrapping a list or a single value in `{"value": ...}`, or one text item containing JSON. **Answer within ten seconds.** After that the printer counts as `unseen`, the program is ended, and nothing is sent a second time by itself. The person opens the printer again.

## What the local app can ask

All of it is a `POST` below `/api/printing`, and unavailable on the hosted service. `GET /api/printing` lists the printers that are switched on, and starts nothing.

| Address | What it takes and does |
| --- | --- |
| `/open` | `{"printer": "plugin-name"}` starts its program. The answer has an `id` for everything below. One printer is open at a time |
| `/state` | `{"printer": id}` |
| `/send` | `{"printer": id, "job": job}`, with the job of a [reviewed slice](local-slicing.md) of one plate. The printer gets exactly these bytes. The same job is sent once |
| `/confirm` | The same, and `"plate_empty": true`. It answers with a `word` for this file. The word counts once and for two minutes |
| `/start` | The same, and the `word`. It is used up before the printer hears of it, so a lost answer can't start a second print |
| `/pause`, `/go-on`, `/stop`, `/light` | `{"printer": id}`, and for the light also `on` |
| `/close` | `{"printer": id}` ends the program. A print goes on by itself |

If the design, its version or the chosen printer changed since the slice was reviewed, `send`, `confirm` and `start` refuse it.

## Try the contract

Run `uv run pytest tests/test_prints.py`. It prints from start to end on `tests/pretend.py`, a printer that needs ten seconds and can fail in each of the ten ways. No printer is required.
