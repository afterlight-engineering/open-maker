# Using Open Maker from inside your own agent

Would you rather stay in Codex, Cursor or Claude Desktop? Connect it to Open Maker, then ask it there: *"Design me a stand for my phone, in Open Maker"*. You'll find the design in Open Maker's window and folder, sliders included.

```sh
~/.open-maker/open-maker connect             # shows the agents it knows, and which ones you have
~/.open-maker/open-maker connect codex       # connects Codex
~/.open-maker/open-maker disconnect codex    # disconnects it again
```

Before anything changes, Open Maker shows you the lines it wants to add to that agent's settings and asks you once. It keeps a copy of the file and doesn't touch anything else in it.

You don't have to start Open Maker first. If it isn't running, your agent starts it in the background. It stops again when nobody has used it for two hours, or when you start Open Maker yourself.

If you want to remove Open Maker, disconnect your agents first.

## Slice a saved design

With OrcaSlicer or Bambu Studio installed on the same computer, choose your filament printer in Open Maker and save the design. Here are three requests you can try.

- “Plan a slice of my tray for the Bambu Lab A1 in PLA. Which parts go on each plate? Stop after planning.”
- “Slice only plate 2 of my box and lid. Leave the design alone and show me the preview.”
- “Slice all plates of my stand. Tell me the time, grams and warnings. Leave the window closed.”

The agent uses the saved version and automatic placement. Tell it about a particular nozzle, material or plate surface you want. For copies, hand placements or a setup you saved in the browser, use [Prepare](local-slicing.md) instead. Checking the installed slicer's version can start it. Slicing runs locally. Your agent can see the printer model, setup, part names, estimates and warnings, just as it can see the design you ask it to read.

The preview opens on the computer that sliced the file, in the app or a browser. If you're busy, use the notice when you're ready. Download the result while it's open. Agent slices are temporary. Nothing goes to the printer.

The [agent guide](../open_maker/ai/how-to-slice.md) is available as the MCP resource `open-maker://how-to-slice`. If your agent can draw but doesn't have `plan_slice`, `slice` and `slice_status`, update Open Maker, restart it and start a new agent session.

## Which connections we've tried

These results cover connecting and designing. They predate the slicing tools.

| | Have we tried it? |
| --- | --- |
| **Claude Code** | Yes, with version 2.1.355 on 23 December 2026 |
| **Codex CLI** | Yes, with version 0.160.1 on 27 December 2026 |
| **Cursor,** called Grok Build since November 2026 | Yes, with its agent in the Terminal, version 2026.12.23, on 27 December 2026. We haven't tried the app itself. It asks before it uses one of Open Maker's tools: choose to allow them |
| **OpenCode** | It reads the setting, but we haven't made a design from there yet |
| **Claude Desktop, VS Code with GitHub Copilot, GitHub Copilot CLI, OpenClaw, Antigravity, Cline, Kimi CLI, Kiro, Pi, Mistral Vibe CLI, Hermes, DeepSeek Reasonix, Raven, Gemini CLI, Goose** | Not yet, but they should work |
| **Trae, DeepSeek Harness** | Not yet. For these, Open Maker prints the lines and you paste them in yourself |
