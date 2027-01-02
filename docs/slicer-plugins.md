# Add a local slicer

The [printer choice](printers.md) describes the space a design has to fit. A slicer decides whether it has a matching machine, material and process profile. A printer in the catalogue alone does not establish that.

## Two ways to supply a slicer

- A built-in adapter implements [Slicer](../open_maker/printing/sockets.py). Register a factory under a stable name in [Registry](../open_maker/printing/registry.py). It creates one adapter per session. A built-in name takes precedence over an installed plugin with the same name.
- A community plugin supplies a local MCP server in its usual `.mcp.json`. Put the following `open-maker.json` at the root of the plugin repository. Set `server` to its MCP server name and change the three tool names on the right to match the server.

```json
{
  "fills": "slicer",
  "server": "local",
  "calls": {"here": "info", "settings": "choose", "slice": "run"}
}
```

A plugin runs on your computer with your permissions. Only allow one you trust. Its program is reserved for slicing and is kept out of the AI's tools. Changing the command or tool map requires approval again. Turning off, removing or disallowing the plugin closes the session.

## What the local app can ask

`GET /api/printing` lists enabled slicers and whether they are allowed. It starts nothing. `POST /api/printing/open` with `{"slicer":"plugin-name"}` opens one, reads its name, version and settings, then closes it. Both addresses are unavailable on the hosted service.

The [local slicing API](local-slicing.md) accepts a saved design and plate number. Model paths stay inside the backend. A slicer never sends a file to a printer: that is for [a printer plugin](printer-plugins.md), after the person said yes.

## The three calls

1. **here** takes no arguments. Return a name and version, or null if unavailable. Without capabilities, the input is a model 3MF and only preset settings are used. To accept an STL and individual edits, return for example

   ```json
   {
     "name": "Example",
     "version": "1.0",
     "capabilities": {"schema": 1, "input": "stl", "options": ["wall_loops", "fuzzy_skin"]}
   }
   ```

   Declare only settings the adapter can apply. Open Maker exposes the intersection with [its supported controls](../open_maker/printing/process.py). Unknown keys are hidden. Unknown schemas are rejected. Schema 1 always sends a printer object, including for STL.

2. **settings** receives the saved printer for this design, the material and one of `looks`, `every_day` or `strong`. A plugin gets `process` only when there are edits. Native adapters receive an empty dictionary for no edits. Here is one example.

   ```json
   {
     "printer": {"name": "Bambu Lab A1", "size": [256, 256, 256], "kind": "filament"},
     "material": "PLA",
     "use": "every_day",
     "process": {"wall_loops": 4}
   }
   ```

   Return the ID of the resolved settings. Refuse an unsupported combination. Never silently substitute another printer. A custom printer can have an empty name. A missing printer or a resin printer cannot be used for filament slicing.

3. **slice** receives `files` (one model path), `settings` (that ID), and the booleans `supports` and `brim`. Write a separate file inside the job folder. Return for example

   ```json
   {"file": "plate.gcode", "seconds": 2220, "layers": 74, "grams": 18.4, "supports_seconds": 12, "warnings": []}
   ```

   Write the output on each call. Open Maker rejects an unchanged file left in the job folder by an earlier slice. The file must be nonempty, have at least one layer and report no more time for supports than for the whole print. The adapter is responsible for the contents and the settings actually used. A model 3MF and a sliced 3MF are different files.

Use MCP structured content, wrapping a scalar in `{"value": ...}`, or one text item containing JSON. A call times out after ten seconds, and `slice` after five minutes. Open Maker never retries a failed call automatically.

## Try the contract

Run `uv run pytest tests/test_slicers.py tests/test_slicer_stdio.py`. The examples use a stand-in native adapter and a local MCP subprocess. No slicer installation or printer is required.
