# Open Maker

**Design real things with your own AI, on your own computer.** Describe something you need. Your AI designs it, you see it in 3D and change what you like, and then you print it. Made by [Afterlight Engineering](https://afterlight.engineering).

```sh
npx open-maker
```

**For Macs, and as a beta for Windows and Linux.** You'll need macOS 12, Windows 11 or Ubuntu 22.04, or newer, 2 GB of free space, and an AI on your computer, such as Claude Code. No AI yet? Open any design on the start page and play with its sliders.

The first time, this command downloads Open Maker into the folder `.open-maker` in your home folder and opens it in your browser. After that, the same command just starts it. It never asks for your password.

**On Windows** it brings the app instead, with a window of its own, and later it starts that app. The other commands here are for Macs and Linux. New versions come by themselves, and you remove the app under *Installed apps* in the settings of Windows.

| | |
| --- | --- |
| `npx open-maker` | Installs it the first time, then starts it |
| `npx open-maker connect` | Lets Codex, Cursor and other agents use Open Maker |
| `npx open-maker update` | Gets the newest version |
| `npx open-maker back` | Goes back to the previous version |
| `npx open-maker remove` | Moves the program to the Trash and keeps your designs |

## What's in this package

Just one small file that downloads Open Maker and starts it. Open Maker itself comes from [our releases on GitHub](https://github.com/afterlight-engineering/open-maker/releases), and this file checks our signature before it runs anything. It has no dependencies, and npm runs nothing while installing it.

Open Maker updates itself, so this package hardly ever changes. Its version number is its own. You'll find your version of Open Maker in its settings.

[The code, the full README and everything it can't do yet](https://github.com/afterlight-engineering/open-maker) · Licence: [AGPL-3.0](https://github.com/afterlight-engineering/open-maker/blob/main/LICENSE). It's open source and free to use. [Your designs are yours](https://github.com/afterlight-engineering/open-maker/blob/main/PERMISSIONS.md), and you can sell them.
