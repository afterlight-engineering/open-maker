# Open Maker core roadmap

## Decision

Keep restricted Python, build123d and Open CASCADE. Give small models a short contract for clear parameters, independent measurements, bounded corrections and reusable operations. Keep the original program editable. A new language or second geometry kernel would require its own importer, sandbox, debugging and migration story. Revisit a declarative layer only if it wins the same blind tests below. A shared kernel cannot by itself deliver more accurate designs.

Keep all work on local worktrees. No publication, printer access or slicer integration during this experiment. The original checkout and the previously tested typed controls are rollback points. No saved library is migrated in place.

## Local implementation checkpoints

These branch numbers track snapshots. The roadmap phases below describe product goals. They overlap.

| Local branch | Change | Limits |
| --- | --- | --- |
| phase0-kernel | New pinned kernel, saved-program adapters and typed counts | Baseline speed tests use a simple vessel. Run the original vase separately. |
| phase1-relationships | Linked limits, transaction checks and accessible feedback | The author supplies the relationships. Automatic discovery remains open. |
| phase2-verification | Grouping, pins, final-mesh dimensions, part counts and a range sweep | A pin protects the numeric input. It cannot guarantee a feature survives. |
| phase3-live | Per-turn measurement protection, bounded preview cache and live helix estimates | Shape estimates are display-only. Unsupported topologies still need a worker. |
| phase4-profiles | Improve radial estimates and delay costly rough work while dragging dense meshes | Check frame gaps and actual draw submissions on the target GPU before claiming smoothness. |
| phase5-features | Fixed-coordinate vertical through paths, editable mounting recipe, verified measurements in sweeps, preservation of typed settings and precise mesh closure | Fixed points and exact part names cannot identify arbitrary faces across topology changes. |
| phase6-step | Separate experiment from phase5-features. Mesh serially during STEP generation to reduce the peak. | Keep all STL and metadata gates. Verify timing, byte parity and reimport before adopting. |
| phase7-motion | Separate experiment from phase5-features. Check intermediate bends, saved angles and a moving parent’s children against obstacles. Give the separation slider a full-width track. | Preserves the regular STEP path. Finite samples can miss collisions and do not certify continuous motion. |
| phase7-drag | Rendering experiment based on phase7-motion. For saved meshes of at least 100,000 triangles, lower the canvas pixel ratio during a drag. | Keep all vertices. Restore normal resolution immediately on release. Compare frame gaps, flicker, input accuracy and final geometry before selecting it. |
| **phase8-core** | **Single local candidate.** Combines phase7-drag with unrestricted named part counts, faster assembly checks, part lists that follow changed geometry and clearer resource errors. | Excludes the slower serial STEP experiment. The drag image looks softer until release. Large assemblies remain subject to resource limits. |
| phase8-previous-kernel | Rollback rehearsal using the previous 0.11.1 lock, native adapters and dependency notices with the same core controls, named parts and web bundle. | No new-version API support. The application uses one kernel per environment. |

Apply only the cumulative phase8-core patch to a clean checkout of c6e2b1046b to evaluate the combined candidate. Earlier patches are alternative rollback points. Local iteration 8 is distinct from the roadmap’s manufacturing phase. Keep printer integration paused. Offline file tests can check slicer compatibility without touching a printer.

**Hold the kernel cutover.** With the archived original, the 0.11.1 baseline produced all eight selected final meshes. The 0.15.0 worker repeatedly stalled while rounding the inner rim at height 160 mm, height 235 mm with 35° twist and 35° twist with 5 mm ribs. At the saved input settings 76 of 151 overall Size stops tripped the 2 GiB guard. No tested stop above 139% passed. Use the previous-kernel snapshot as a separate comparison on the same clean base. Never stack these patches or retry a user program across kernels automatically. Require full replay of affected settings, explicit review of changed edges and a fresh regression run before selecting a new default.

### Required assembly checks in the same candidate

1. Accept any positive number of named pieces that fits the existing resource protections. Reject empty designs, duplicate names, cyclic parent links, bad totals and invalid solids. Keep the separate limit of 12 simultaneous measurement requests. Count constraints must never borrow a distance ceiling.
2. Exercise 12, 13, 99, 100 and 101 pieces in warm previews and fresh builds. In a 101-piece grid verify identity, bounds, placement, checks for the last part, save and reopen, every STL route and ZIP member, 3MF placement, STEP product names and reimported solids. Count changes in the viewer must change both the submitted geometry and the parts panel before saving.
3. On memory, CPU, time or file failure, identify the resource, preserve the saved version and retry a valid edit. Never truncate the parts list or make the AI remove required parts to satisfy a fixed cutoff.
4. Prune only pairs that cannot share an axial ray. Preserve distant obstructions and exact boundary contacts. Reuse passing print checks within a report for identical translated shapes in the same orientation. Repeat failing checks to retain coordinates. Dense aligned or touching assemblies can still have quadratic pair work and more expensive removal planning.
5. Inspect the offline slicer's paths for every piece and layer. A successful generic slice does not establish hardware compatibility, dimensional accuracy on a printer or mechanical function.

The 50° twist at 180 mm high, body setting 100 and rib depth 4 is a permanent release check. The upgraded kernel rounds a second lip edge. The normal weld grid can merge distinct vertices there. When the normal check fails, accept original triangles only if all faces have finite area above the existing threshold, each edge pairs exactly in opposite directions, and no triangle repeats. Keep rejecting gaps. Replay STL, 3MF, save/reopen and STEP independently.

The first component recipe in `docs/component-recipes.md` places two bosses and aligns a removable cover. Reusable functions stay inside each saved program. For a measured through path use `clear_diameter_z` with the world x and y coordinates and a positive minimum. Measure against the named part or through the assembled design. A matching diameter cannot establish roundness, thread form or minimum wall.

For developer testing, `tools/parameter_sweep.py --draw --all-steps --corners` accepts `--requirements` with the same JSON list as `check`. It checks each pair of endpoints and probes linked limits at each controlling slider stop, including the next step above a limit when possible. Single-control coverage excludes these extra probes. Complete mesh coverage and passing measurements have separate flags. A rejected combination prevents a claim of complete coverage.

When measurements are requested, a failed single-axis or two-axis trial can suggest the nearest passing, unadjusted sample. Distance is the sum of absolute changes in slider steps. All unrelated inputs must match. The tool shows the old and proposed values and never applies them. Results exclude unsampled combinations, arbitrary typed values and saved manual edits. No on-screen range certification or automatic repair is enabled. A new program, slider contract, saved pose, manual edit, material condition or runtime requires a fresh check as applicable.

**Before adoption**, resolve or explicitly reject every failed original setting, review any changed lip rounding, repeat performance tests with the machine idle and assess memory cap failures. Keep feature and compatibility checks on previous saved versions as well as new designs. The measurements archive and regression record identify what ran. No live-model comparison has run.

## Phase 0 — upgrade and establish the baseline

| Candidate | Package and kernel | Decision |
| --- | --- | --- |
| Baseline | build123d 0.11.1, cadquery-ocp-novtk 7.9.3.1.1 | Preserve for replay |
| Intermediate | build123d 0.13.0, OCP 8.0.1.2.0 | Diagnostic comparison for the OCCT 8 transition |
| Local candidate | build123d 0.15.0, nanocct 8.0.2.2, OCCT 8.0.2 | Test for adoption |

Verify release behavior against [0.13](https://github.com/build123d/build123d/releases/tag/v0.13.0), [0.15](https://github.com/build123d/build123d/releases/tag/v0.15.0), [OCCT 8.0.2](https://github.com/Open-Cascade-SAS/OCCT/releases/tag/V8_0_2), [nanocct wheels](https://pypi.org/project/nanocct/8.0.2.2/) and the [binding’s notices](https://github.com/build123d/nanocct/blob/v8.0.2.2/NOTICE).

1. Update pyproject and the frozen lock together. Install in a new environment. Check native-library inventory, licence texts, desktop size and startup, including Pillow on macOS and the roughly 85 MiB compressed materials dependency. Check supported Python and OS combinations with clean package builds. A wheel in the lock alone cannot verify an OS.
2. Keep shapes within one binding. Adapt meshing, binary STL, STEP writer and reader, part transforms, and older positional calls inside disposable workers. Maintain the same OS sandbox, 2 GiB per-worker guard, file, triangle and time budgets. Do not load native shapes into the server or reuse the preview worker for final geometry.
3. Reproduce older failures before adding adapters. Exercise Circle alignment, sweeps, drill and arc modes, thicken, BuildLine, scaled multipart STEP, persisted joints, integer counts, recovery, edits and export. Recheck deprecated methods, vector and point semantics and conic arcs against additional archived programs before any release. An adapter only promises the signatures covered by regression cases.
4. Rebuild the same three drawings with each environment using tools/kernel_benchmark.py --runs 3. Keep the same Python, inputs and CPU, record raw samples and rerun with background work stopped before release. Each trial times the first draw, one preview after priming, and a final draw in an independent worker that may already be loaded. Verify dimensions within about 0.15 mm, closed bodies, material volume within 2%, through-hole count and part names. Measure the maximum of the sampled full-build worker peaks. This excludes aggregate app memory, graphics memory and short unsampled peaks.

### First comparison on macOS arm64, Python 3.14.9

Each cell shows median cold / warm preview / final milliseconds and maximum sampled MiB. Three trials per fixture per candidate are a smoke test.

| Fixture | 0.11.1 | 0.13.0 | 0.15.0 |
| --- | --- | --- | --- |
| Twisted octagonal test vessel, 80 → 100 mm | 1434 / 34.6 / 160.2 · 393 | 1966 / 28.5 / 161.2 · 372 | 1281 / 31.8 / 167.5 · 285 |
| Bracket, four → six holes | 1329 / 26.8 / 55.6 · 392 | 1297 / 31.2 / 91.8 · 371 | 1052 / 21.9 / 55.8 · 283 |
| Stand and arm, 90° → 0° | 1309 / 10.9 / 26.0 · 393 | 1163 / 6.0 / 27.1 · 374 | 1060 / 5.9 / 26.1 · 284 |

All 27 initial trials met these checks. Bracket and crank signatures matched. The test vessel retained its bounds and body count with volume changes up to 0.083% in preview and 0.008% in final meshes. Candidate peak was about 27% lower. Final builds were up to 4.5% slower. An intermediate cold start took about 39 seconds. A second 27-trial pass under concurrent load also met geometry checks, but cold times varied sharply, including 4.6 s for the candidate vessel. Treat speed as unsettled. Never extrapolate from this vessel to the real saved spiral vase.

**Roll back** by returning to the earlier worktree and its matching environment. For a packaged rollback restore the previous lock, pin, native adapters, notices and web assets as a unit in a separate tree, sync from that lock, then rerun saved-version fixtures. Avoid overwriting any user versions. Before publishing, require cross-platform desktop packaging, an independent archived-design replay, external STEP reader checks, all regression suites and an idle-machine comparison.

## Phase 1 — reliable editing

Keep legacy PARAMS and build(p). Add optional length, angle, percent, ratio and integral count controls. A step describes slider stops. Counts require integral input at every interface. Existing continuous typed values must survive. Report any automatic corner adjustment. Reject duplicate parameter declarations or keys on new submissions while keeping old files readable.

For linked upper bounds, use the lower of the fixed maximum and factor × another input + offset. Restrict references to compatible units. Evaluate against the simultaneous proposed values and floor whole counts. Check defaults, API edits, drafts, previews, AI retries, finals and exports. The same feedback must appear in the UI without silently changing a second control. Example uses include wall versus radius and floor versus height. Further work includes read-only derived measures, geometry-derived limits backed by successful rebuilds, and targeted suggestions for feasible pairs.

## Phase 2 — measurable requirements and trustworthy sliders

Check an explicit outer envelope, part count or named part on the actual final mesh in its saved pose. Give each finding a code, unit, measured value, requested interval, pass/fail/not_checked and correction. Keep the old print checks usable. Treat unmeasured requirements as unresolved. Add feature-specific measurements for holes, walls, clearances and cavity depth separately. Keep these distinct from bounding-box tests.

Group dimensions, appearance and structure accessibly. Let a person pin parameter values across AI changes while remaining free to move the sliders themselves. Check the model’s proposal before building and again at save time. Retain compatible manual values, scale, colours, version history and joints. A value pin alone cannot prove that rewritten code still uses it for the intended feature. Add feature verification in Phase 3.

### Verification before claiming a range

- Work only from private copies of the saved Celadon Spiral Bud Vase and its lighter variant. The original exposes height 150–235 by 5, body scale 86–110 by 2, twist 35–110 by 5, and rib depth 2–5 by 0.5. That is 18 + 13 + 16 + 7 = 54 per-control stops or 51 distinct designs when the shared default is drawn once. Width controls a formula, so measure its actual profile. Ten flutes, 2.8 mm radial inset and 3 mm base are fixed. Measure them at sampled sections without treating inset as guaranteed normal wall thickness. Keep any variant with more controls separate.
- Test every declared step including endpoints and defaults against the other defaults. Also test the saved combination, min/max pairs, exact linked boundaries and adjacent invalid values. Repeat on a patterned or curved solid, a drilled and filleted mechanical part, a fitted multipart enclosure and a moving mechanism. Report unique cases and per-control passes separately. These tests do not exhaust all simultaneous values or arbitrary continuous typing.
- Require a warm preview, independent fresh final, closed solid, body count, dimensions, original feature counts, empty cavity, base, clearances, stable part placement and export checks. Verify STEP separately from STL and 3MF. Record rounding notes and unexpected changes. Distinguish sampled joint contact from material overlap. Keep raw failed results and any rerun side by side.
- In a local rendered app use real pointer gestures, slow drags both ways, abrupt reversals, cross-slider changes and release. Measure animation frames and actual mesh or transform changes, including release-to-correct geometry, stale displays, flicker and disappearing parts. Include undo/reset, save and reopen, failure recovery and locks. Compare the settled mesh to a fresh build. Keep simulated events, kernel timings, headless rendering and human-visible display results separate.
- Only call a sampled range verified for its exact program, controls, other sizes, edits and runtime version. Invalidate results when any dependency changes. A failed, interrupted, skipped or unknown case precludes the badge. Keep the last valid result visible. Never save or export an approximation.

## Later phases and release criteria

| Phase | Next deliverable | Regression gate |
| --- | --- | --- |
| 3. Protected features | Stable user-owned identities for mounts, bores, mating faces and part instances. Compare measured changes before saving. | Rename, deletion, ignored slider, moved hole or lost clearance rejects the proposed edit while leaving the previous version intact. |
| 4. Reusable components | Tested, versioned primitive recipes for bosses, holes, ribs, shells and repeated placements. | Every recipe rebuilds independently and in assemblies, preserving ordinary saved Python. |
| 5. Valid combinations | Explore coupled constraints, invalid samples and repair choices. | Propose the nearest verified combination, show the delta and require explicit user choice for other controls. |
| 6. Interactive performance | Bound preview memory by bytes as well as count. Reuse only immutable outputs scoped to program, revision, edits and kernel. | No mutable cross-design shape cache. Benchmark frame pacing, visible updates, cancellation, peak memory and equivalence after optimization. |
| 7. Motion | Refine collision samples near contact and travel limits. Test parent chains, intended contact and clearance separately. | Never infer continuous collision freedom from a few samples. Check assembled and individual exports. |
| 8. Manufacturing feedback | Optional material, calibration coupon and local slicing observations with clear provenance and privacy controls. | Separate future project. Printer pairing, submission and hardware changes stay paused. |

## Differentiation and smaller models

Use deterministic edits for named numeric changes, small models for bounded construction or targeted repairs, and escalation for novel topology or unresolved constraints. Measure the cost of a **verified successful design** including failed attempts and repair calls. Compare on 100 fixed tasks, 20 decorative, 25 mechanical, 20 enclosures, 15 mechanisms, 10 assemblies and 10 edits. Repeat across model tiers with the same prompts, resources, timing, evaluation definitions and blind human grading. Track first-pass success, failure class, retries, token cost, p50/p95 latency, peak memory and manual correction. No paid model evaluation is part of this local run.

Targets to validate, not results, are 100% regression fixtures, at least 90% first-pass and 97% after repair, 99% valid sampled parameter combinations, half as many retries, 40% lower cost and repeated latency, and zero undisclosed geometry changes. The defensible advantage would be proof that the requested part still fits after edits, with local privacy and predictable cost. A competitive lead requires comparative evidence.

Borrow ideas from [text-to-cad’s parameter contract](https://github.com/earthtojake/text-to-cad/blob/main/skills/cad/references/model-contract.md), [inspection](https://github.com/earthtojake/text-to-cad/blob/main/skills/cad/references/inspection-and-validation.md) and [motion tooling](https://github.com/earthtojake/text-to-cad/blob/main/skills/cad/references/kinematics.md). Retain Open Maker’s restricted worker contract. Defer importing a second server, operation replay or persistent mutable CAD state. Before any direct reuse pin the exact source revision, audit licence and dependency coupling, and benchmark isolation and memory independently.
