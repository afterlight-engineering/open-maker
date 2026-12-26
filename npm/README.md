# Open Maker

**Design real things with your own AI, on your own computer.** Describe something you need. Your AI designs it, you see it in 3D and change what you like, and then you print it. Made by [Afterlight Engineering](https://afterlight.engineering).

```sh
npx open-maker
```

**For Macs and, as a beta, for Windows and Linux.** You'll need macOS 12 or newer, Windows 11, or Ubuntu 22.04 or newer, the last two with an ordinary (x64) processor, 2 GB of free space, and an AI on your computer, such as Claude Code. No AI yet? Open any design on the start page and play with its sliders.

**On a Mac and on Linux,** the first time, this command downloads Open Maker into the folder `.open-maker` in your home folder and opens it in your browser. After that, the same command just starts it. It never asks for your password.

**On Windows,** the first time, it downloads the app, about 220 MB, checks our signature, installs it and opens it in a window of its own. After that, the same command just starts it. New versions come by themselves, and you remove it under *Installed apps* in the settings of Windows. Windows needs its own OpenSSH client for the check. If that's missing, the command says so and installs nothing.

| | |
| --- | --- |
| `npx open-maker` | Installs it the first time, then starts it |
| `npx open-maker connect` | On a Mac or Linux: lets Codex, Cursor and other agents use Open Maker |
| `npx open-maker update` | On a Mac or Linux: gets the newest version |
| `npx open-maker back` | On a Mac or Linux: goes back to the previous version |
| `npx open-maker remove` | On a Mac or Linux: moves the program to the Trash and keeps your designs |

## What's in this package

Just one small file that downloads Open Maker and starts it. Open Maker itself comes from [our releases on GitHub](https://github.com/afterlight-engineering/open-maker/releases), and this file checks our signature before it runs anything. It has no dependencies, and npm runs nothing while installing it.

This package has the same number as the Open Maker that came out with it, but it always brings the newest one. After that, Open Maker updates itself. You'll find your version in its settings.

[The code, the full README and everything it can't do yet](https://github.com/afterlight-engineering/open-maker) · Licence: [AGPL-3.0](https://github.com/afterlight-engineering/open-maker/blob/main/LICENSE). It's open source and free to use. [Your designs are yours](https://github.com/afterlight-engineering/open-maker/blob/main/PERMISSIONS.md), and you can sell them.
