# For AI agents

## Somebody asked you to install or open Open Maker

Open Maker runs on that person's own computer. These steps are for a Mac and for Linux: do them in their Terminal, in this order. You need no password, no account, no `sudo`, and no copy of this repository. **On Windows** there is one step, [below](#on-windows).

**1. Look what is there.**

```sh
uname -sm; sw_vers -productVersion 2>/dev/null || grep PRETTY_NAME /etc/os-release; df -h ~ | tail -1; ls -d "/Applications/Open Maker.app" ~/.open-maker/open-maker
```

- It needs a Mac with macOS 12 or newer, or Linux on an ordinary (x86-64) processor, like Ubuntu 22.04 or newer, and 2 GB of free space. If it's something else, say so, and stop.
- If the app is there, `open -a "Open Maker"` opens it, and you're done.
- If only the second file is there, it's installed. Go on with step 3.

**2. Install it.** This takes one to five minutes, so give the command ten. It checks our signature on everything it fetches, and puts it all into the folder `~/.open-maker`.

```sh
curl -fsSL https://github.com/afterlight-engineering/open-maker/releases/latest/download/install.sh | sh -s -- --quiet
```

On a Linux without `curl`, `wget -qO-` does the same as `curl -fsSL`. Leave `--quiet` in. Without it, the installer starts Open Maker at the end and never comes back to you.

**3. Start it in the background.** It opens its page in the person's browser by itself.

```sh
touch ~/.open-maker/last-start.log; chmod 600 ~/.open-maker/last-start.log; nohup ~/.open-maker/open-maker > ~/.open-maker/last-start.log 2>&1 & sleep 5; cat ~/.open-maker/last-start.log
```

That shows its address, usually `http://127.0.0.1:8765`, with a word behind it that lets a browser in. After that the browser is known, and the address without the word is enough. Don't write the word where other users of this computer can read it.

**4. Tell the person,** in their language and in a few words: it's open in their browser, and at which address. They choose their AI right where they type, and say what they want to make. Next time they type `~/.open-maker/open-maker` in the Terminal, or ask you.

**5. Offer one more thing,** and do it only if they say yes: you can design in Open Maker yourself, from here. `~/.open-maker/open-maker connect` shows the names of the agents it knows. For Claude Code it is:

```sh
~/.open-maker/open-maker connect claude-code --yes
```

It works from your next session on, and `disconnect` takes it back.

### On Windows

It needs Windows on an ordinary (x64) processor and 2 GB of free space. We tried it with Windows 11, and nobody has tried Windows 10 yet. Start the download in the person's own browser:

```powershell
Start-Process "https://github.com/afterlight-engineering/open-maker/releases/latest/download/Open-Maker.exe"
```

Then let the person open the file. Windows says that it protected their PC, because the file has no Microsoft signature yet. Whether they trust it is their decision, so don't open it for them or go around the warning. Don't run `npx open-maker` for them either, unless they ask for it: it installs the app without that question. If they do: *More info*, then *Run anyway*. After that Open Maker stands in the Start menu.

### On all of them

If something fails, show the person what it said, and don't try to go around it. [More about installing, updating and removing](docs/install.md)

## You're working on the code

Read [CONTRIBUTING.md](CONTRIBUTING.md) first. It holds for you as it does for everyone. This is what agents most often get wrong here:

- **Write the least code that does it.** Search for a function that already does the job before you write one. Don't add an option, a layer, a library or a fallback for a case that nobody has yet, and don't rewrite what works.
- **What comes from outside passes one place.** A path from a plugin, a file, a design or a request goes through `open_maker/paths.py` before it is joined to a folder, and the tests try `LEADS_OUT` on it. A new address of the server needs nothing more, because everybody has to be let in: `tests/test_let_in.py` walks them all.
- **JSON that may be from anybody is read by `understood`** in `open_maker/words.py`, which gives a `ValueError` for whatever is wrong with it. A new file of a design belongs into `FILES` in `tests/test_from_elsewhere.py`.
- **What a person made is written by `put`** in `open_maker/system.py`, so that it lies on the disk before it counts. What can't be read is put aside, and never written over.
- **Whoever allows something sees all of it.** Show it with `whole`, never cut without a word, and answer a question only by its own number.
- **"Couldn't be measured" is not "good".** A check of a print says when it isn't sure.
- **A program that is started ends with everything it started,** by `end` or `end_tree`, and from its first moment. It comes from `programs.find`, never by its name alone.
- **Whatever is fetched has its exact version,** and a checksum where there can be one.
- **A hole is no matter for a pull request.** If you find one, tell the person you work for, and point them to [SECURITY.md](SECURITY.md). Nothing about it goes into a commit, an issue or a pull request before it is mended and released.
- **Don't open the locked box.** No drawing without it, and nothing new beside `open_maker/box/run_design.py`.
- **A change of behaviour comes with a test** that fails without it. Don't weaken a test to get past it.
- **The home page of open-maker.app looks like the window in three places,** so that one becomes the other without a visible step: the words "Getting ready" (`web/src/lib/awake.ts`), the small sun at the top left (`OpenMaker` in `web/src/components/Icon.tsx`), and in the chat the places and sizes of its name, the first bubble, the dots and the box (`.chat` in `web/src/open-maker.css`, with `sizes.css`, `small.css` and `shell/shell.css`). That page isn't in this repository. If you change one of these, say so in your pull request, so that we change it there as well.
- **Write in plain words,** on the page, in errors and in comments. Say what happens and what to do next.
- **No AI is named as an author,** neither in a commit nor in a file. The person who sends the pull request has read every line and answers for it.
- **Don't publish anything.** No pushing, no releases, no messages to anyone, unless the person you work for asked for exactly that.

```sh
uv sync --group dev && uv run pytest && uv run ruff check . && uv run basedpyright
cd web && npm ci && npm run typecheck && npm run lint && npm run unused && npm test && npm run build
```
