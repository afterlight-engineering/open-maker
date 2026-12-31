# Installing, updating and removing Open Maker

**Open Maker works on Macs and, as a beta, [on Windows](#on-windows) and [on Linux](#on-linux).**

**What you'll need on a Mac:** macOS 12 or newer, and 2 GB of free space. You won't be asked for your password.

There are three ways to get Open Maker on a Mac: the [Mac app](#as-an-app), `npx open-maker` if you have Node.js, and the [line for the Terminal](#in-the-terminal). They all give you the same Open Maker.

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
2. Open the app. The first time, your Mac asks whether you want to open an app from the internet. Press *Open*.

You can use the app and the Terminal on the same Mac. They share one Open Maker in `~/.open-maker`, with the same designs and the same version, and both update in the same way. Sometimes the app's own window gets an update, too. Then the app asks you before it downloads it.

To remove the app, type `~/.open-maker/open-maker remove` in the Terminal and drag the app to the Trash.

## Without running a script from the internet

You can read [install.sh](../install.sh) before you run it, or not use it at all. These lines just download the code into a folder and start it there. Next time, type `./start` in that folder. It's the same program, but it won't check for new versions.

```sh
curl -fsSL https://github.com/afterlight-engineering/open-maker/archive/refs/heads/main.tar.gz | tar xz && cd open-maker-main && ./start
```

## On Windows

This is the first version for Windows, and a beta. We tried it with Windows 11. It should run on Windows 10 from version 1809 on, but nobody has tried that. It needs an ordinary (x64) processor and 2 GB of free space, and you don't have to be the administrator.

There are two ways to get it, and both give you the same app.

**With [Node](https://nodejs.org),** paste this into the Command Prompt:

```bat
npx open-maker
```

It downloads the app, about 220 MB, checks our signature, installs it and opens it. When we tried it on Windows 11, it took about four minutes, and the blue warning from below didn't come up. The same line starts Open Maker again later, and so does the Start menu. For the check it needs the OpenSSH client that belongs to Windows. If that's missing, it says so and installs nothing. `connect`, `update`, `back` and `remove` are only for Macs.

It works in PowerShell, too, if your PC allows scripts there. If it says that running scripts is disabled, use the Command Prompt.

**Without Node,** download it yourself:

1. Download `Open-Maker.exe` from [the newest release](https://github.com/afterlight-engineering/open-maker/releases/latest) and open it.
2. Windows says that it protected your PC, because the file has no Microsoft signature yet. Press *More info*, then *Run anyway*. You only have to do this once.

Everything it needs is already inside. New versions come by themselves, a few megabytes each, and you start them with *Relaunch to update*. Only now and then a version needs a new app. Then *Get the new app* stands at the bottom of the list on the left, and leads to the page with the download. Open the new `Open-Maker.exe` like the first one: it installs itself over the one that you have, and your designs and settings stay. Windows may show its warning once more.

The first drawing after a start takes about ten seconds, because Windows looks through the drawing library. After that Open Maker keeps it ready while you work.

**What doesn't work on Windows yet:**

- An iPhone's HEIC pictures. Save them as a JPEG first.

**To remove it,** use *Installed apps* in the settings of Windows. Your designs stay in *Open Maker* in your home folder, and the settings in `%LOCALAPPDATA%\Open Maker`.

## On Linux

This is the first version for Linux. It is made for Ubuntu 22.04 and newer, on an ordinary (x86-64) processor, with 2 GB of free space.

**The app:** download [Open-Maker.deb](https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.deb) and open it with the program for software, or type this in the folder where it lies. For that Ubuntu asks for your password.

```sh
sudo apt install ./Open-Maker.deb
```

New versions of Open Maker come by themselves. To remove the app, type `sudo apt remove open-maker-app`, and then what stands below.

**In the Terminal,** without a password:

```sh
wget -qO- https://github.com/afterlight-engineering/open-maker/releases/latest/download/install.sh | sh
```

It is the same line as on a Mac, with the program that Ubuntu brings. What stands under [In the Terminal](#in-the-terminal) and [Updates](#updates) counts here, too, and `npx open-maker` works as well.

- **The locked box** needs Linux 5.13 or newer, with Landlock switched on. Ubuntu has that since 22.04. Where it is missing, Open Maker says so and draws nothing.
- **The window to choose a folder** comes from your desktop: `zenity` on GNOME and so on Ubuntu, `kdialog` on KDE.
- **An iPhone's HEIC pictures** can't be read yet. Save them as a JPEG first.

**To remove it,** type `~/.open-maker/open-maker remove`. It goes into the Trash. Your designs stay in *Open Maker* in your home folder, and the settings in `~/.config/open-maker`.

### On Windows, from the source

It's the same program, but it doesn't look for new versions.

**What you need:** [uv](https://docs.astral.sh/uv/getting-started/installation/), 2 GB of room, and an AI on your computer. You need no administrator.

1. [Download the code](https://github.com/afterlight-engineering/open-maker/archive/refs/heads/main.zip) and unpack it into a folder of its own, not into *Documents* itself or onto the desktop.
2. Start `start.cmd` in that folder. The first time it fetches Python and the drawing library, which takes some minutes, and then it opens Open Maker in your browser. Keep its window open while you use it.

**What it changes on your computer.** On Windows a folder says itself who may read it. So that the locked box can read Python and the drawing library, Open Maker adds two lines to the permissions of four places, all of them in its own folder: Python in `.open-maker`, the libraries in `.venv`, the file `.venv\pyvenv.cfg`, and `open_maker\box`. One line lets in programs with a right that only Open Maker gives, and the other one lets the users of this computer read there, if they can't already. Your home folder, *Documents* and the folders of Windows are never changed. This shows the lines, and takes them out again:

```bat
.venv\Scripts\python -m open_maker.engine.box_windows
.venv\Scripts\python -m open_maker.engine.box_windows --undo
```

Start it with `start.cmd` and not with `uv run`: that one could use a Python that other programs use as well, and then that folder would get the lines.

**To remove what you started from the source,** delete its folder. Your designs are in *Open Maker* in your home folder, and the settings in `%LOCALAPPDATA%\Open Maker`.

## Updates

Open Maker updates itself. While you're designing, it checks for a new version, downloads it (about 3 MB) and tries it out in the background. The new version has to show its page and draw something on your computer before you're offered it. If that doesn't work, you keep the version you have, and Open Maker tries again a day later.

When an update is ready, you'll see *Relaunch to update* at the bottom of the list on the left. If the list is folded away, its button gets a small mark. Click it, and Open Maker restarts with the new version. The same design is open, and the text you were typing is still there. If your AI is still working, Open Maker waits for it to finish. You don't have to click at all: the next time you start Open Maker, you'll have the new version anyway.

Your designs and settings stay as they are. The previous version stays on your computer as well. If the new one won't start, start Open Maker again and you'll be back on the previous one.

**Would you rather decide for yourself?** Go to *Settings*, then *Updates*, and switch off *Download updates automatically*. After that, *Check now* looks for a new version and *Download* gets it.

| Type this in the Terminal | What it does |
| --- | --- |
| `~/.open-maker/open-maker update` | Gets the newest version |
| `~/.open-maker/open-maker back` | Goes back to the previous version |
| `~/.open-maker/open-maker remove` | Moves the program to the Trash and removes the link in `~/.local/bin`. Your designs and settings stay |

### Going back safely

Close all windows and Terminal sessions of Open Maker before switching versions. Keep a private backup of the whole design library, all additional design folders and their matching settings together. The settings contain private keys. Preserve a copy of newer work, too.

On Mac and Linux the updated `back` command checks your configured folders, including recoverable designs, before switching to a version without the new reader. Reconnect any missing drives. If a project needs newer features, the command stops with the current version still selected. To use an older version, restore a separate backup made by that version in a separate account or environment.

Open Maker 0.3.2 can read plain assemblies with more than twelve parts. Renaming one keeps its original format. The managed launcher stops a downgrade if a design has more than twelve parts and the previous release predates 0.3.2 or its version cannot be confirmed.

Once saved with locks, typed or linked sizes, new shape helpers or the faster rounded loft, a project requires the newer reader for its whole history. Older releases may omit such projects from the list. Reopen them with the newer version. They are still on disk.

A custom launcher, a running older window, a separate checkout or a library selected only with command-line flags can bypass the check. Never point an older version at your only copy. Automatic recovery after a failed first start remains available.
