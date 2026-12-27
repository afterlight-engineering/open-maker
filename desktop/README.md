# Open Maker as an app

A window around Open Maker, and nothing else. The app installs Open Maker the way everybody does, starts it, and shows its page. So the app, the command in the Terminal and the page in a browser are the same Open Maker, and nobody needs the app to have all of it.

| File | Does |
| --- | --- |
| `src/main.ts` | The window, its menus, what is said, and the end |
| `src/installed.ts` | Open Maker in `~/.open-maker`: brings it the first time, and knows which version is the newest |
| `src/core.ts` | Starts Open Maker with a secret, asks whether it is at work, starts it anew after an update, and ends it |
| `src/new-app.ts` | A new app, when the window itself changes |
| `src/links.ts` | What stays in the window, and what opens in your browser |
| `src/kept.ts` | The size of the window, the port of the last time, and which new app was asked about |
| `src/start.html` | What one sees until the page is there, or when it can't be |
| `scripts/bring.mjs` | Puts together what the app brings along |
| `scripts/image.mjs` | The disk image that people download |
| `scripts/bring-windows.mjs`, `scripts/one-file.py` | What the app for Windows brings along: Open Maker, ready to run |

## One Open Maker, and its new versions

**The app brings a signed release along,** exactly the files that lie on GitHub, and beside it what the installer would fetch: `uv`, Python and the libraries. At the first start it runs `install.sh` with them. That needs no internet and takes about half a minute.

From then on:

- **The newest version is started,** whether it came with the app, by the button in the page, or by `open-maker update` in the Terminal. A version that somebody went back from is not brought again.
- **New versions come the same way for all.** Open Maker finds them in our signed list, and `install.sh` puts them beside the old one and tries them, quietly. *Relaunch to update* starts the new one as soon as the AI is done, and else the next start of the app does.
- **One that still doesn't start gives way to the one before it, at once,** and the app says so. It doesn't count when the port was taken or somebody quit while it started.

**A new app is only needed when the window changes.** Then `window` in `package.json` goes up by one. The checks of a pull request and `tools/release.py` look after that, because without it everybody keeps the old window, its old icon and its old Electron. The app looks for that in the same signed list, a minute after its start and every six hours, unless that is switched off in the settings, and when one asks in its menu. It asks before it fetches anything. Meanwhile the bar in the Dock and the menus say how far it is, and whoever asks once more is told. What it fetched has to have the checksum of the list, a signature that fits, our name and the right number, and it has to start here once, unseen. Then it takes the old one's place when that ends. If it doesn't start there, the old one comes back. One case is left over: when somebody quits and opens the new one later, only the trial speaks for it.

When the app can't take its own place, because it runs from the disk image, lies on another disk than the home folder, or macOS refuses, it says why and opens the page to download it. "Later" means in three days, and the menu asks at any time.

**Everything in `~/.open-maker` happens under the installer's own lock,** `.installing`, also what the app unpacks there. With a version in place nobody waits for the lock. The app takes away one that was left behind: from before the Mac was started, after an hour, or its own.

**An Open Maker that is too new for the window** (`API` in `server.py`) can only come from the Terminal. The app says so and offers the new app.

## What we learned about macOS, by trying

- `tar` passes the mark of a download (`com.apple.quarantine`) on to everything it unpacks, also when it reads the file as its input. Through a real pipe it doesn't. macOS starts nothing that has the mark and no signature of Apple's.
- `uv` asks PyPI again ten minutes after it fetched its list of packages, although everything is there. So the app sets `UV_OFFLINE`, and tries without it only when something is missing.

## On Windows

One file, `Open-Maker-…-windows-x64.exe`, installs the app for the person who starts it. It asks for no administrator. The window is the same as on a Mac. What differs:

- **Open Maker is inside, ready to run,** in `resources\open-maker`: `python` with the libraries, and `app` with Open Maker itself. Nothing is unpacked or fetched at the first start. There is no `~/.open-maker`, because `install.sh` is for the Mac.
- **New versions come by themselves,** as on a Mac: found in our signed list, tried in the background, and started with *Relaunch to update*. `update_windows.py` does what `install.sh` does there. Only Open Maker itself is fetched, a few megabytes, and lies in `%LOCALAPPDATA%\Open Maker\program`. [`windows/open_maker_where.py`](windows/open_maker_where.py) says which version runs. If a new one doesn't start, the one before it does, and the one inside the app is always there.
- **Python, the libraries and the window belong to the app.** A version with other libraries says that it needs a new app. *Get the newest version* in the *Help* menu opens the page to download it, and installing it over the old one keeps designs and settings.
- **It goes into the person's own folder for programs,** `%LOCALAPPDATA%\Programs`. Open Maker writes there who may read Python, so that the locked box can (`engine/box_windows.py`). In the folder for everybody's programs it would change nothing, and draw nothing.
- **Few files.** Windows looks through every file that is installed: 25,000 of them took eight minutes. So the tests of the libraries are left out, and the large ones that are nothing but Python lie together in `libraries.zip`.
- **To remove it,** use *Installed apps* in the settings of Windows. Designs and settings stay.
- **It isn't signed,** so Windows warns before it starts the downloaded file: *More info*, then *Run anyway*.

## On Linux

A `.deb` for Ubuntu and Debian. Inside it is what the Mac app has: a signed release, and beside it `uv`, Python and the libraries, which `install.sh` puts into `~/.open-maker` at the first start. New versions of Open Maker come the same way as on a Mac. A new window is fetched by hand, as on Windows.

It is no AppImage: since 23.10, Ubuntu lets a program put its pages into a box of their own only when it was installed properly. `npm run linux` makes it, on a Linux, from a signed release. For each pull request GitHub makes one that is only for trying, installs it and removes it again (`.github/workflows/linux-installer.yml`).

## How the two talk

- The app starts `~/.open-maker/open-maker --stop-with-parent --ready-json` and gives it a secret, new at every start. Open Maker answers only requests that carry it, and ends when the app is gone, also after a crash.
- When somebody presses *Relaunch to update*, Open Maker says `{"again": true}` and ends, and the app starts the new version with a new secret.
- The page is an ordinary web page in a locked window. It reaches nothing of the computer but what Open Maker gives it. It knows from the browser's name, `OpenMakerApp`, that the window's own buttons need room, and from `OpenMakerWindow` which window it is in.
- A menu tells the page what was asked with an event called `open-maker`: `new`, `designs`, `settings` or `list`. With the event the page does what its own list does. A notice, when a design is ready, is the page's own as well.
- Designs and settings are where Open Maker always keeps them. Only the window's own things are in the folder `window` beside the settings.
- What isn't a release calls itself "Preview of" and the day it was built. A release has Open Maker's number, set with `OPEN_MAKER_RELEASE=1`.
- A closed window on a Mac doesn't stop a drawing. Ten minutes after the last one, Open Maker rests until there is a window again.

## Work on it

`uv sync` in the folder above, `npm ci && npm run build` in `web`, and then here:

```sh
npm ci
node node_modules/electron/install.js
npm start           # with the Open Maker of this folder, not an installed one
npm test            # shows no window, reaches no internet, and works in folders of its own
```

`tests/versions.test.mjs` has the real installer and small stand-ins for the versions. `tests/new-app.test.mjs` does the same for the app, in real disk images. A case that can go wrong belongs there.

To pack it, there has to be a signed release, in `dist` or where `OPEN_MAKER_SIGNED` says:

```sh
npm run mac         # the app and its disk image, in release.noindex
```

On Windows it needs [uv](https://docs.astral.sh/uv) and git. It takes about ten minutes:

```sh
npm run win         # the app and its installer, in release.noindex
```

It has to have a release inside, or it would never look for a new version: `python tools/release.py --code <folder>` makes one of your commit, and `OPEN_MAKER_RELEASE` names the folder for `npm run win`. For an app that is only for you, say `OPEN_MAKER_PREVIEW=1` instead. `.github/workflows/windows-installer.yml` makes the one for everybody, for each pull request, and installs, tries and removes it there.

`tools/release.py` does all of it for a release, with `release.sh`. The list is signed twice: without the app, for the app to carry, and then with it, for everybody.

## What isn't there yet

- **Microsoft's signature,** and Windows on other processors. The installer is only for ordinary (x64) ones. Without a signature Windows warns before it starts the downloaded file.
- **Macs with Intel.** The app is only made for Apple silicon. It needs macOS 13. In the Terminal, Open Maker runs from macOS 12 on.
- **Apple's signature.** Without it macOS doesn't open a downloaded app at once. The person has to allow it, in *System Settings*, *Privacy & Security*, with *Open Anyway* and then *Open*. [Apple says how](https://support.apple.com/en-us/102445). That is once, for the first app: the ones that the app brings by itself have no mark of a download.
