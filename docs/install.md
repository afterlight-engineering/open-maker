# Installing, updating and removing Open Maker

**Open Maker works on Macs today. Windows is next.** It can't draw on Windows or Linux yet, so please don't install it there.

**What you'll need:** a Mac with macOS 12 or newer, and 2 GB of free space. You won't be asked for your password.

There are three ways to get Open Maker: the [Mac app](#as-an-app), `npx open-maker` if you have Node.js, and the [line for the Terminal](#in-the-terminal). They all give you the same Open Maker.

## In the Terminal

```sh
curl -fsSL https://github.com/afterlight-engineering/open-maker/releases/latest/download/install.sh | sh
```

This line downloads Python and the drawing library, about 170 MB. Then it checks that Open Maker can draw on your Mac, and opens it in your browser.

- **Keep the Terminal window open** while you're using Open Maker. To stop it, press Ctrl+C there or close the window. Nothing keeps running after that.
- **To start it again later,** type `~/.open-maker/open-maker` in the Terminal. If the folder `~/.local/bin` is on your path, `open-maker` is enough, because the installer puts a link there.

## As an app

The app is for Macs with Apple silicon and macOS 13 or newer. It's the same Open Maker, in a window of its own. Everything it needs is already inside, so the first start works without internet and takes less than a minute.

1. [Download it](https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.dmg). Open the file and drag Open Maker into Applications.
2. Open the app. macOS will stop it, because we don't pay for Apple's signature yet. Go to *System Settings*, then *Privacy & Security*, scroll down, click *Open Anyway* and then *Open*. [Apple explains it here](https://support.apple.com/en-us/102445). You only have to do this once.

You can use the app and the Terminal on the same Mac. They share one Open Maker in `~/.open-maker`, with the same designs and the same version, and both update in the same way. Sometimes the app's own window gets an update, too. Then the app asks you before it downloads it.

To remove the app, type `~/.open-maker/open-maker remove` in the Terminal and drag the app to the Trash.

## Without running a script from the internet

You can read [install.sh](../install.sh) before you run it, or not use it at all. These lines just download the code into a folder and start it there. Next time, type `./start` in that folder. It's the same program, but it won't check for new versions.

```sh
curl -fsSL https://github.com/afterlight-engineering/open-maker/archive/refs/heads/main.tar.gz | tar xz && cd open-maker-main && ./start
```

## Updates

Open Maker updates itself. While you're designing, it checks for a new version, downloads it (about 3 MB) and tries it out in the background. The new version has to show its page and draw something on your Mac before you're offered it. If that doesn't work, you keep the version you have, and Open Maker tries again a day later.

When an update is ready, you'll see *Relaunch to update* at the bottom of the list on the left. If the list is folded away, its button gets a small mark. Click it, and Open Maker restarts with the new version. The same design is open, and the text you were typing is still there. If your AI is still working, Open Maker waits for it to finish. You don't have to click at all: the next time you start Open Maker, you'll have the new version anyway.

Your designs and settings stay as they are. The previous version stays on your Mac as well. If the new one won't start, start Open Maker again and you'll be back on the previous one.

**Would you rather decide for yourself?** Go to *Settings*, then *Updates*, and switch off *Download updates automatically*. After that, *Check now* looks for a new version and *Download* gets it.

| Type this in the Terminal | What it does |
| --- | --- |
| `~/.open-maker/open-maker update` | Gets the newest version |
| `~/.open-maker/open-maker back` | Goes back to the previous version |
| `~/.open-maker/open-maker remove` | Moves the program to the Trash and removes the link in `~/.local/bin`. Your designs and settings stay |
