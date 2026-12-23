# Installing, updating, removing

**Works on Macs today. Windows is next.** On Windows and Linux Open Maker doesn't draw yet, so please don't install it there.

**What you need:** a Mac with macOS 12 or newer and 2 GB of room. Nobody asks for your password. The line in the README fetches Python and the drawing library, about 170 MB, tries whether it draws on your Mac, and opens Open Maker in your browser.

- **Keep the Terminal window open** while you use it. To stop, press Ctrl+C there or close the window. Then nothing of it keeps running.
- **Next time,** type `~/.open-maker/open-maker` in the Terminal. If the folder `~/.local/bin` is on your path, `open-maker` is enough: the installer puts a link there.

## As an app

There is an app for Macs with Apple silicon and macOS 13 or newer. It is the same Open Maker in a window of its own, and it brings everything along: the first start takes about half a minute and needs no internet.

1. Open the disk image `Open-Maker-…-mac-arm64.dmg` from [the newest release](https://github.com/afterlight-engineering/open-maker/releases/latest), and drag Open Maker into Applications.
2. Open it. macOS stops it, because we don't pay for Apple's signature yet. Go to *System Settings*, *Privacy & Security*, scroll down, press *Open Anyway* and then *Open*. [Apple says the same](https://support.apple.com/en-us/102445). You do that once.

Whoever has the app and the command in the Terminal has one Open Maker, in `~/.open-maker`, with the same designs and the same version. New versions come with the same button. When the window itself changes, the app asks whether it may bring a new one of itself.

To remove it, type `~/.open-maker/open-maker remove`, and drag the app into the Trash.

## Without a script from the internet

Read [install.sh](../install.sh) before you run it, or do without it. These lines only fetch the code into a folder and start it there. Next time, type `./start` in that folder. It's the same program, but it doesn't look for new versions.

```sh
curl -fsSL https://github.com/afterlight-engineering/open-maker/archive/refs/heads/main.tar.gz | tar xz && cd open-maker-main && ./start
```

## A new version

It comes by itself. While you design, Open Maker looks for one, fetches it (about 3 MB) and tries it in the background. It has to show its page and draw something on your Mac first. One that can't is never offered, and tried again a day later.

When it's ready, *Relaunch to update* stands at the bottom of the list at the left. While the list is folded away, its button has a small mark. One press, and Open Maker starts again with the new version: the same design is open, and what you typed is still there. If your AI is at work, it waits for it. Without that press you get the new version when you start Open Maker the next time.

Your designs and settings stay as they are, and the version before stays on your Mac. If the new one doesn't start after all, start Open Maker once more in the Terminal: then the one before it comes back by itself.

**You would rather decide yourself?** Switch *Download updates automatically* off, in the settings under *Updates*. Then *Check now* looks for a new version, and *Download* fetches it.

| In the Terminal | Does |
| --- | --- |
| `~/.open-maker/open-maker update` | Brings the newest version |
| `~/.open-maker/open-maker back` | Goes back to the version before |
| `~/.open-maker/open-maker remove` | Puts the program into the Trash, and takes the link in `~/.local/bin` away. Your designs and settings stay |
