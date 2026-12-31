# Recheck a local slider sweep

Run these commands from the repository with the project environment active. Use a standalone program with its editable `PARAMS` and `build(p)`. The example checks the two levels in [the stepped tray](component-recipes.md). Choose an unused file for the report.

```sh
checks='[{"metric":"floor_thickness_z","x":-7,"y":0,"min":1.99,"max":4.01},{"metric":"floor_thickness_z","x":7,"y":0,"min":3.24,"max":5.26}]'
python -m tools.parameter_sweep tray.py --all-steps --draw --requirements "$checks" > tray-report.json
python -m tools.parameter_sweep tray.py --verify tray-report.json --requirements "$checks"
```

The first command runs the ordinary isolated final build for each distinct input. It includes declared defaults, endpoints and every slider stop, varying one control at a time with the others at their defaults. To include endpoint pairs and linked boundaries, add `--corners` to both commands. That mode also probes above linked limits. Rejected points are visible and prevent a complete passing record. A run above 1,024 distinct trials is refused.

Only an unadjusted, complete measured sweep of a program with controls can include `evidence`. A successful process exit alone does not imply coverage. A sampled run can succeed and a valid rejection can be reported. Require a matching report before using a prior positive result.

The second command reads a local report of at most 32 MiB without starting CAD. It compares the program text including line endings, slider contract, defaults, ordered checks, scope, runtime versions, worker and validation code. It regenerates the trial list and checks coverage, results and a checksum. A missing or changed input, skipped case, adjustment, failed measurement or other mismatch returns a nonzero exit. Run the measured sweep again when inputs change. Source fingerprints are compared before and after drawing. Keep the working tree and environment stable during a run.

This is a local check against stale data or accidental edits. Anyone with access can rewrite the file and its checksum. Use only your own trusted reports. No saved design, pin, manual edit or pose override is loaded. Results apply to the listed checks at the recorded coordinates and trial settings. They do not certify arbitrary typed inputs, the full product of controls, whole-wall thickness, preview smoothness, exported files or printer performance.

## Measure one edit

For the stepped tray above, change the floor to 4 mm. This example checks each level separately.

```sh
python -m tools.design_benchmark tray.py --sizes '{"floor":4}' --requirements '[{"metric":"floor_thickness_z","x":-7,"y":0,"min":3.99,"max":4.01},{"metric":"floor_thickness_z","x":7,"y":0,"min":5.24,"max":5.26}]' --runs 3
```

Each trial starts an engine, builds the defaults, primes a rough preview, previews the edit, then builds and checks a fresh final. Compare the recorded sample times and hashes across revisions using the same computer, inputs and load. The reported peak covers the sampled full-build workers. It excludes the browser, parent process and preview worker. Three trials are useful for a quick comparison. Use many more before drawing conclusions about tail latency.

Require a successful exit and `ok`. If an edit has no effect, produces adjustment notes, loses parts, fails a check or yields inconsistent final signatures, examine the samples before interpreting timing. Never include private programs in a published test pack.
