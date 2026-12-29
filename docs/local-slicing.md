# Slice a saved design locally

Open Maker can ask an installed OrcaSlicer or Bambu Studio to produce a sliced 3MF containing G-code. The model 3MF remains a separate editable export. Slicing requires no pairing, camera or printer on the network. These routes are unavailable on the hosted service.

## Where the settings come from

- [The saved printer](printers.md) supplies the model and build limits. A design override takes precedence over the workshop default. Supplying a different printer name in a slice request fails.
- `GET /api/printing` lists detected local engines in preference order, then [community slicers](slicer-plugins.md). With no explicit choice, Open Maker uses OrcaSlicer if installed, then Bambu Studio. A plugin always requires explicit selection and approval.
- Each native engine uses its own installed factory profiles. The model name must match. Open Maker prefers a 0.4 mm nozzle, otherwise the smallest listed nozzle. It uses the smaller limits of the saved printer and the machine profile on each axis. Custom dimensions alone cannot select a native machine.
- The selected engine supplies compatible filament profiles, plate types and any available colour swatches. The default is the first compatible PLA profile. A colour is a visual preference. The exported file can retain a different colour, which the adapter reports when detected.
- `POST /api/printing/open` with a slicer name returns its version and supported controls. Use only those keys and values for process overrides. An explicit request to `/api/printing/advice` can ask the chosen AI for one compatible preset and an explanation. This sends the goal and print facts to that provider. No slice calls an AI on its own.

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

1. Post the design, version and engine to `/api/printing/filaments`. Use an exact `filament_profile` name, `plate_type` and optional hex `colour` from that selection.
2. Post the settings to `/api/printing/plates` to see the nozzle, part names per plate and suggestions for supports and brim. Use the same settings when slicing. Explicit booleans override the suggestions. A brim can change the number of plates.
3. Post to `/api/printing/slice`. Choose one physical plate per request. A single plate may omit its number. The presets are `looks`, `every_day` and `strong`. Process edits override the preset.
4. With `background` enabled, post the returned `{"ticket":"…"}` to `/api/printing/status`. States are `waiting`, `running`, `done` and `failed`. A completed slice includes a job ID, plate, settings, layers, estimated seconds and grams, and warnings. Native results also include the resolved profile and engine version. Without background mode the call returns the result directly.
5. To compare support costs, post `{"job":"…"}` to `/api/check/supports`. This varies only supports. A design and version alone use the most recently reviewed setup for that plate when available. A null estimate means there is no measured comparison. It does not mean zero cost.

## Limits and verification

One worker handles at most eight outstanding requests. Four recently reviewed files stay in private temporary folders until eviction or shutdown. Tickets and file IDs have separate lifetimes. An expired file returns 404. Only backend code can read the file by ID. There is no download or send route in this change.

Native slicing supports rectangular beds with a zero origin, a single filament per plate and by-layer printing. The layout keeps print-in-place geometry together and places named parts in their print orientations. Unsupported layouts, mixed materials and reserved-area collisions need review in a slicer. Export a model 3MF in those cases.

The native adapter checks exported settings and printable object counts. Multiple objects must have distinct G-code labels. This does not certify every toolpath or establish print safety. A community adapter remains responsible for its own G-code.

Run `uv run pytest tests/test_local_slicing.py tests/test_slicing_plates.py tests/test_native_slicing.py` for isolated checks. On a Mac with both applications installed, run `OPEN_MAKER_TEST_SLICERS=yes uv run pytest tests/test_installed_slicers.py` to verify two objects, their orientation and placement, settings and G-code in both real outputs. This uses temporary settings and never sends a job.
