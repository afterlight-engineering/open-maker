# Open Maker

**Design real things with your own AI, on your own computer.** Say what you want, see it in 3D, change it, and get it made. By [Afterlight Engineering](https://afterlight.engineering).

```sh
npx open-maker
```

**Works on Macs today. Windows is next.** You need macOS 12 or newer, 2 GB of room, and an AI on your computer, such as Claude Code. No AI yet? Open one of our designs on the start page and pull at the sliders.

The first time, this fetches Open Maker into the folder `.open-maker` in your home folder, and opens it in your browser. After that the same line starts it. It never asks for your password.

| | |
| --- | --- |
| `npx open-maker` | Brings it the first time, and starts it |
| `npx open-maker connect` | Lets Codex, Cursor and other agents use it |
| `npx open-maker update` | Brings the newest version |
| `npx open-maker back` | Goes back to the version before |
| `npx open-maker remove` | Puts the program into the Trash. Your designs stay |

## What this package is

One small file that brings Open Maker and starts it. Open Maker itself isn't in it: it comes from [our releases on GitHub](https://github.com/afterlight-engineering/open-maker/releases). Before anything of that is run, this file checks our signature. It has no dependencies, and nothing runs while npm installs it.

Open Maker brings its own updates, so this package hardly ever changes, and its number is its own. Which version of Open Maker you have stands in its settings.

[More about Open Maker, its code and its limits](https://github.com/afterlight-engineering/open-maker) · Licence: [PolyForm Shield 1.0.0](https://polyformproject.org/licenses/shield/1.0.0), free to use, except for a product that competes with ours. What you design is yours, and you may sell it.
