# Verified edits and exact commands

See the [local workflow](verified-workflow.md) for setup, English follow-ups and saved review.

## Exact local commands

Use the existing message request with the current design ID and shown revision. No attachment, selection or hosted execution is accepted. The command is case-sensitive. The local worker receives a saved, locally authored program and sizes. It never requests a model. **With the flag off, all text including the prefix follows ordinary chat routing.** A normal follow-up can reach the selected provider with normal conversation history. To stay on the local path each new message must use the command on an enabled instance.

| Example | Meaning |
|---|---|
| `/verify width 52 mm x keep z` | Set the named length slider. Require final X of 52 mm and retain the current measured Z on this verified lineage. |
| `/verify fit width 75 mm x` | Allow a different width slider value to achieve finished X of 75 mm. A proportional estimate gets at most one retry after a measured size miss. A scale of 150% in the test gives a 50 mm slider. |
| `/verify width from 1 x` | Read only that slider and measured X from version 1 of the same locally authored program. Rebuild on the shown revision with its other settings. |
| `/verify radius 4 mm clear-z 0 0 7.94 8.01` | Set radius to 4 mm. Require the core vertical path at world X and Y of zero to measure between 7.94 and 8.01 mm. Needs the phase 5 metric. |

An unclear command ends with the existing ask event. The question, message and revision explanation persist in local chat. No answer is inferred or automatically resubmitted. Accepted records contain the request, source, parent revision, any estimate and first observation, new measured rows, explicit protections and an empty unresolved list. Older versions with no record start with no constraints. Damaged or unknown records block reuse. A normal manual or AI save starts outside the verified lineage. It does not inherit these protections. Turn.check protections are included only for that turn. Disabling the feature leaves old and new designs readable by the existing loader.

The structured Python entry point is `edit(turn, capture(turn), request)`. A Request can supply multiple checks, fixed-section probes and persistent limits. The caller must supply the intended slider changes and checks separately from raw chat text. The four English benchmark prompts are labels for scripted structured requests. The command parser does not extract arbitrary intent from them. Section edges are ordered entry and exit coordinates with an exact expected count. They sample fixed parts only, up to 12 checks on at most 100,000 triangles. Identity is by name and world coordinates. Reject unknown crossings, ambiguous counts and moving sections. Clear vertical path does not establish circularity, wall thickness, thread form or assembled fit.

### Recovery and limits

Check the original design, version history, live drafts, locks, authored program, manual edits, joint settings, prior intent, stop state and transient protections before appending. Recheck after the writer refreshes under its ordinary gate and design lock. Use the exact final Drawing. A failed version or manifest write may leave an unlisted numbered folder. Never overwrite it. The next save skips it. This is logical rollback for a failed write. It is not power-loss recovery or proof against arbitrary external file modification.

No general feature tree, provider orchestrator, semantic memory index or automatic cheaper model was added. Reuse is explicit within the same design. An unsupported edit needs a new user request. Normal provider tools and the existing lighter rebuild path remain separate. Before wider use, agree on persistent constraint display, removal and inheritance through manual edits and copies. Add UI routing and clear local-mode feedback, integrate the selected printing stack with its own lock, then rerun packaged UI and platform tests.

### One optional length in a structured proposal

A caller with permission to drop one optional slider change can set
`restore_on_miss` to its name in a two-slider Request. A first drawing that passes is kept.
If exactly one measurement fails, retry once with that slider restored to the shown
version. All checks still apply, including locks, transient limits and inherited protections.
An unknown measurement, multiple failures or a second miss stops the edit. A successful
retry records both proposals and the failed observation separately from the final measurements.
Use `evaluate` for an unsaved preview. Only call `edit` for an authorized save.

The caller must explicitly identify the optional length. Never derive consent from
a failed measurement. This path excludes feature operations, program changes,
width comparisons and measured fitting. Chat and manual resize behavior are unchanged.
