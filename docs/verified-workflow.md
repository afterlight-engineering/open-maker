# Local CAD editing through V10

Select a saved, locally authored design. On a matched opt-in backend and page, choose **Edit locally** or type `/verify `. The composer sends a verified-only marker. A disabled or hosted backend with the V10 guard refuses that marked request before selecting a provider. Keep attachments and selections out of the local turn. Save manual drafts first. Use **Answer locally** for a missing value.

Only this turn stays on the local path. Normal chat still uses the chosen provider and can include the design and previous chat in its context. The older API without the verified-only marker routes even a prefixed message as normal chat when the flag is off. Always pair the page with a backend that implements the guard. Do not point the local composer at an older server.

## Examples on compatible designs

| Request | Behavior |
|---|---|
| `/verify Make the vase taller` then `/verify 60 mm` | Read only the last trusted local question for that same design and revision. |
| `/verify Could you make the vase 2 1/2 inches tall?` | Convert a mixed inch fraction to 63.5 mm. The denominator must be a power of two up to 64. |
| `/verify Increase the width by 20%` | Measure the existing width and request 1.2 times that finished value. |
| `/verify Drill a 6 mm hole at x 8 mm y 4 mm` | Create an editable vertical hole with the plate centre as the origin. |
| `/verify Cut a 14 mm by 6 mm center slot` | Create a through slot along X. Length includes the rounded ends. |
| `/verify Fit width to 70 mm` | Try a length slider. After one measurable miss use the original and trial observations for a single secant correction. |
| `/verify Minimize volume at widths 44, 50, 56 mm` | Build all listed widths privately. Compare signed mesh volumes and save the least-volume valid candidate once all pass. |
| `/verify Reuse width and depth from version 1` | Recheck dimensions from an older version of this same program and apply them at the current scale. |
| `/verify Repeat the last verified change` | Reconstruct a relative millimetre change from the current verified record and apply it again. |
| `/verify Reuse feature from version 2` | Rebuild an earlier generated cut on a compatible uncut plate. Reject a cut that no longer fits. |
| `/verify preview widen by 5 mm` | Build and measure privately. Return proposed slider values and check count. Leave design versions alone. |

Preview is a textual preflight. No candidate is cached for approval. To save, repeat the full request without “preview”. The candidate is built and checked anew against the shown version. An unclear preview needs a new full preview command. The local conversation still records the exchange.

## Boundaries

The earlier [English edit guide](verified-language.md) and [verified edit guide](verified-edits.md) describe constraints, pose, scale, exact commands and mesh sampling. The parser is a finite English grammar with no model calls. A bare reply is allowed only for a missing dimension or left/right port direction. Negation, unrecognized clauses, ambiguous controls and conflicting protection must stop. New cuts require an unscaled, centred Box with the supported width/depth/thickness controls or the width/fixed-depth/high tray template. Only the first cut is generated. The generator adds controls and keeps a 1 mm edge margin. This margin is a geometric guard, not a manufacturing recommendation. The part still needs engineering review.

The volume comparison accepts two to four distinct explicit widths on an unscaled solid with a direct width slider. It stops on an invalid candidate, a protection violation or an unavailable measurement. Each trial must stay within the CAD worker limits and the 100,000 triangle comparison cap. The minimum applies only to the supplied choices. Volume alone does not establish strength, manufacturability or material cost. Reuse is opt-in within one design. No background index, cross-design retrieval, model escalation or public service is involved.

## Reproduction

Use an isolated copy with the phase 8 CAD checks. The matching server, writer and web controls are included here. Set `OPEN_MAKER_VERIFIED_EDITS=1` in that private environment.

Run the V10 comparison with the locked CAD worker available and a temporary HOME, TMPDIR and report file. VCAD_PHASE selects the expected outcomes. The replay checks the review for each successful save.

```sh
export HAS_TO_DRAW=1 OPEN_MAKER_VERIFIED_EDITS=1
export VCAD_PHASE=10 VCAD_REPORT="$PWD/ten.jsonl"
python -m pytest -q tests/test_verified_progress.py
```

Set `VERIFIED_PHASE=V4` to include the unchanged eight structured control cases when running the full verified suite. The web component tests run under Vitest. Production UI validation uses the repository's typecheck and Vite build.

## Review saved design

With local edits enabled, open a settled local version and choose **Review saved design** beneath the conversation. Close and reopen the report to refresh it. The page drops the report when an edit starts or the version changes. The request goes to the local server and never becomes a chat message.

* **Design** shows the saved revision, its parent and how the request was interpreted. A regular save has no verified record. Undo can return to the earlier verified version.
* **Adjust** compares the proposed and saved slider values. A correction can change the slider needed to achieve a finished size. Volume trials measure solids in mm³.
* **Verify** repeats the checks on the saved STL in the saved pose. A section is a sampled edge, numbered from zero. The coordinates in parentheses are Y,Z along X, Z,X along Y and X,Y along Z. A sampled result does not establish physical fit. A protected check remains marked even when it also satisfies the edit.
* **Make** can show retained estimates from the plate review backend. Without that backend the same edit and geometry checks work. The normal report asks for the retained first plate. A total requires a complete batch. Opposite supports settings are compared only with a matching owner fingerprint and profile. The report never launches a slicer or checks the currently installed profile. Reslice when settings change.

The standard version file holds the original intent. New verified saves also bind that record and version metadata to the STL with a local review mark. Older V10 records can be measured again but have no bound print estimate. Opening a review writes no history or files.

The local API accepts POST /api/verified-review with design and integer shown. An optional batch identifier selects a complete retained plate set. Format 1 separates current or missing geometry from recorded, stale or missing print evidence. A mismatched version or inconsistent record fails closed. No price or surface quality is inferred from volume, weight or layer height.
