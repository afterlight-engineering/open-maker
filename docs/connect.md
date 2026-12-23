# From inside your own agent

Would you rather stay in Codex, Cursor or Claude Desktop? Then let that agent use Open Maker. Say there *"Design me a stand for my phone, in Open Maker"*, and the design is in Open Maker's window and folder, with its sliders.

```sh
~/.open-maker/open-maker connect             # the agents that it knows, and which are on this computer
~/.open-maker/open-maker connect codex       # lets Codex use it
~/.open-maker/open-maker disconnect codex    # takes that back
```

It shows you the lines that go into that agent's settings, asks once, and keeps a copy of the file. Nothing else in the file changes. If Open Maker isn't running, the agent starts it in the background. That one ends when nobody has used it for two hours, or when you start Open Maker yourself. Before you remove Open Maker, disconnect your agents.

| | |
| --- | --- |
| **Claude Code** | Tried by us, with version 2.1.355 on 23 December 2026 |
| **Codex CLI, OpenCode, Cursor** | They read the setting. We have not made a design from there yet |
| **Claude Desktop, VS Code with GitHub Copilot, GitHub Copilot CLI, OpenClaw, Antigravity, Cline, Kimi CLI, Kiro, Pi, Mistral Vibe CLI, Hermes, DeepSeek Reasonix, Raven, Gemini CLI, Goose** | Should work, not tried by us |
| **Trae, DeepSeek Harness** | It prints the lines, and you paste them |
