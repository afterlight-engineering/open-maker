# Local English edits in V5

With `OPEN_MAKER_VERIFIED_EDITS=1`, start each request on a saved local design with `/verify `. The rest can be English. Keep using that prefix for answers to questions. The enabled command never calls a model. The server refuses explicitly marked local messages when the flag is off. Ordinary chat can share history with the selected provider. See [the original command guide](verified-edits.md) for exact syntax, trust and version rules.

| Try this on an existing design | What gets checked |
|---|---|
| `/verify Make the vase 60 mm tall.` | The finished Z span matches the height control after manual scaling. |
| `/verify Increase width by 9 mm while keeping the height unchanged` | The finished X span grows by 9 mm. Z remains protected on the verified lineage. |
| `/verify Widen the bracket to 55 mm and enlarge the center hole to 8 mm.` | Check X, the vertical path through the origin and two perpendicular spans. A radius control would be set to 4 mm at normal scale. |
| `/verify Widen the enclosure to 72 mm while keeping the board mounts, port and lid gap unchanged.` | Check Base and Lid width, sampled mount edges, vertical paths, port edges and rim gap. |
| `/verify Move the port 2 mm to the right.` | Increase the front opening's X coordinate, if unprotected, while checking the other known enclosure controls. |
| `/verify Set the mounting hole spacing to 34 mm and the lid clearance to 2 mm.` | Move the two symmetric mounts and the lid together in a single candidate. |
| `/verify Extend the arm by 12 mm.` | Check the unique posed span matching the reach control of a jointed Arm. Retain its saved joint angle. |

## How it decides

1. Preserve the exact command and same-program version syntax first. Otherwise parse the entire English request, including clauses after “and” or “while”. Require units on each dimension. Convert mm, cm or inches into finished millimetres. Contradictory directions, unknown clauses, duplicate targets and missing units need clarification. Input is bounded to 512 ASCII characters after the prefix and surrounding whitespace.
2. Match a unique length control by key or label. Check its current interpretation against the saved mesh. Translate to slider units using the saved manual scale. Explicit “keep” constraints persist across verified saves. Other inferred enclosure safeguards apply to that edit only. A fresh manual or ordinary chat save starts outside the verified lineage.
3. Pass one request through the existing version guard, locks, linked controls, worker and final mesh checks. There is no approximate repair for English commands. A failure or unknown measurement blocks the entire save. Original exact fit commands retain their one measured retry.
4. A successful record includes `requested.operations` with feature, mode, normalized value, prior and target millimetres and control name. The existing requested checks and measured rows remain separate. Questions stay in chat. Earlier records remain readable.

## Limits

This deterministic grammar edits existing parameterized programs. It cannot synthesize arbitrary geometry, understand general design references or infer missing constraints. Object words such as “vase” refer to the selected design. Width, depth and height use world X, Y and Z. Jointed reach requires a unique projected axis at the saved pose. A bore is a single centred vertical path on an unpartitioned mesh. It must have two matching spans in the lowest material band. The clearance tolerance is −0.06 to +0.01 mm and the span edge tolerance is 0.04 mm.

Enclosures need fixed parts named Base and Lid and controls named port, pitch or gap for those operations. Right is positive X when viewed from low Y. The supported layout has one front opening, two X-symmetric mounts at Y zero, and a rim under the lid. Section edge limits are ±0.02 mm. The port check measures the X edges on one line, the gap check samples a single rim location and the mounts use sampled edges and vertical paths. These tests cannot establish roundness, full fit, free motion, manufacturing tolerances or clearance between samples. Unknown layouts, excess section counts and oversized meshes can be refused. No new dependency, tool, provider, UI or printing contract is required.

## Reproduce the comparison

Use two disposable patched copies of the same core and printing backend. For V4 add only `tests/verified_language_cases.py` and `tests/test_verified_language_replay.py` from V5. Use an isolated HOME and temp directory, with the repository's sandbox available. Use empty, distinct report paths because each run appends. Run serially.

```sh
export HAS_TO_DRAW=1 OPEN_MAKER_VERIFIED_EDITS=1 VERIFIED_PHASE=V4
export LANGUAGE_REPORT="$PWD/english.jsonl" VERIFIED_REPORT="$PWD/structured.jsonl"
# Only on the V4 control copy, set LANGUAGE_BASELINE=V4 in the environment.
python -m pytest -q tests/test_verified_language_replay.py tests/test_verified_replay.py
```

The V4 marker in the structured log selects the same legacy protocol on both implementations. The English baseline marker changes the expected test outcome and log label only. The English test uses real Maker.say events, forbids provider selection and metering, then checks saved controls, pose and geometry with separate fixture-specific assertions. Its ray calculations share core primitives with the production checks.
