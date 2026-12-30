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

| | Have we tried it? |
| --- | --- |
| **Claude Code** | Yes, with version 2.1.355 on 23 December 2026 |
| **Codex CLI** | Yes, with version 0.160.1 on 27 December 2026 |
| **Cursor,** called Grok Build since November 2026 | Yes, with its agent in the Terminal, version 2026.12.23, on 27 December 2026. We haven't tried the app itself. It asks before it uses one of Open Maker's tools: choose to allow them |
| **OpenCode** | It reads the setting, but we haven't made a design from there yet |
| **Claude Desktop, VS Code with GitHub Copilot, GitHub Copilot CLI, OpenClaw, Antigravity, Cline, Kimi CLI, Kiro, Pi, Mistral Vibe CLI, Hermes, DeepSeek Reasonix, Raven, Gemini CLI, Goose** | Not yet, but they should work |
| **Trae, DeepSeek Harness** | Not yet. For these, Open Maker prints the lines and you paste them in yourself |
