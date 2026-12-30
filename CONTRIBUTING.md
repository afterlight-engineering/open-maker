# Contributing

You're very welcome here, even if you've never contributed to someone else's project before.

## Three things you can do in an afternoon

1. **Add a starter design.** The designs on the start page come from our server, not from this repository. Yours should be a program with two to six sizes, and it has to work for every size you allow. Post it in [Discussions](https://github.com/afterlight-engineering/open-maker/discussions) with a picture. Before we add a design to the list, `tools/our_designs.py` draws it and checks whether it will print.
2. **Add an agent.** Does yours speak the Agent Client Protocol? Then add a small file to [`ai/agents`](open_maker/ai/agents) with its name, how to start it and where to get it. Leave its logo out, unless its makers allow us to show it. The agent has to ask before it does anything of its own, or it has to start without its own tools. Try it with three designs, and tell us in the pull request which model you used.
3. **Add a plugin to the list.** Write an entry in [`marketplace.json`](open_maker/marketplace/.claude-plugin/marketplace.json) that points to one exact commit. In its `metadata`, say which pages to take. Call it exactly what its author calls it (`displayName`), and never by a name of ours: people look for the one they know. In at most 14 plain words, say what the plugin does and which parts of it don't work here. We read those pages before the plugin appears. We also try the same request with and without it, and write the difference into `tried`. Write into `when` which words call for it, so that Open Maker can offer it to somebody who types them. If it starts a program, or needs one on the same computer, write down what to install first (`needs`) and set `needs_a_computer`.

Do you have something bigger in mind? Please open an issue first, so you don't put work into something we can't take.

## How the code is organised

| Folder | What it does | What it knows nothing about |
| --- | --- | --- |
| `open_maker/engine` | Draws a program in the locked box, gives back a closed solid | AIs, pages, folders |
| `open_maker/parts` | A design in several parts: how they come apart, whether they fit, how they lie on the bed. See [docs/parts.md](docs/parts.md) | How anything is drawn |
| `open_maker/engine/box_linux.py`, `ask_linux.py`, `trash_linux.py` | What Linux does in its own way: the walls of the box, the window for a folder, and the Trash | Everything else |
| `open_maker/engine/box_windows.py`, `system.py` | What Windows does in its own way: the walls of the box, and locks, processes and paths | Everything else |
| `open_maker/edits` | What somebody changed by hand after the program and its sizes. So far that is *Size*: all of it larger or smaller. `shape.py` goes into the locked box as text, together with the program. The page's side is `web/src/byhand` | AIs, pages, folders |
| `open_maker/steps` | How a design in several parts is put together, one step after the other, and what one needs for it. See [docs/steps.md](docs/steps.md) | How anything is drawn |
| `open_maker/box` | The one file that runs a design's program. Put nothing beside it | Everything else |
| `open_maker/box_reading` | The programs that read somebody's PDF or 3D file, in a box of their own (`engine/reading.py`) | Everything else |
| `open_maker/ai` | One small file for each way to an AI, and one with the facts for each agent in `agents`. All get the same instructions and tools | The page |
| `open_maker/connect.py`, `mcp_server.py` | The other way round: an agent that somebody sits in uses Open Maker's tools. Where each agent keeps its settings stands in one table | How anything is drawn |
| `claude-plugin` | What people add to Claude: a small file that finds the installed Open Maker and starts `open-maker mcp`, and a page on when to use it | How anything is drawn. It fetches and installs nothing |
| `open_maker/turn.py` | One message: the tools an AI has here, and the limits it can't change | Which AI it is |
| `open_maker/brought.py`, `folder_for_ai.py` | What a person brings along, all limits for it, and how far an AI may read in it | Which AI it is |
| `open_maker/designs.py`, `roots.py`, `folder.py`, `plugins.py`, `settings.py` | Plain files on this computer: the designs, the folders that they lie in, and moving them without losing any | |
| `open_maker/github.py`, `jobs.py` | Fetches a plugin's files and compares them with their commit; says how far each one is | What is in them |
| `open_maker/filaments` | The colours of real filaments, finding one, and the tool for it. `tools/filaments.py` writes its file, and [docs/filaments.md](docs/filaments.md) says how good it is | How anything is drawn |
| `open_maker/server.py` | The page and its few addresses, for this computer alone | |
| `web` | The page, in React and three.js. It is built into `open_maker/page`. `src/shell` is the window: the list, its pages, the settings. `src/bring` is the plus: its menu, the cards, the commands. All sizes stand in `src/sizes.css` and all colours in `src/look.css`: a rule that needs a number of its own usually needs one of those. `src/atwork` is what one sees while something is being made: it moves and says only what the AI really does. A theme is a small file like those in `src/themes/ready`, and a new colour in a stylesheet is worked out for all of them in `src/themes/work-out.ts` | How anything is drawn |
| `desktop` | The app: a window around Open Maker, which installs it like everybody does. Its [README](desktop/README.md) says more | Everything in the window |
| `install.sh`, `start`, `open_maker/updates.py` | Installing and updating. No shell script here deletes anything, and a test looks after that | Designs |

## Working on the code

```sh
uv sync --group dev                 # once
uv run pytest                       # the tests; they don't contact any AI or the internet
uv run ruff check .
uv run basedpyright                 # whether the kinds of values fit together
./start                             # Open Maker itself. On Windows: start.cmd
```

To work on the page, open a second Terminal window while Open Maker is running. You'll need [Node](https://nodejs.org) 22 or newer:

```sh
cd web
npm ci
npm run dev                         # http://127.0.0.1:5173
npm run typecheck && npm run lint && npm run unused && npm test
npm run build                       # before you commit, because the built page is part of the repository
```

If you add or change a library, please run `uv run python tools/third_party.py` as well. It updates the list of licences.

Everything that we take from others is locked to one version and to the checksum of its file. npm takes no package that is younger than a week, because most of those that somebody has tampered with are found within days. `tests/test_packages.py` looks after that.

## What GitHub checks

Everything is checked in your pull request, and it can be merged once **All checks** and **Your rights and ours** are green. The second one only looks whether you ticked the last box of the pull request, as [Your rights and ours](#your-rights-and-ours) says. That takes a few minutes. After the merge nothing runs a second time, so your branch has to contain the newest `main`: if it doesn't, press *Update branch* on the page of your pull request.

Somebody else reads every pull request before it is merged, so please make that easy: say what is different now, and show it with a screenshot or a small diagram.

It goes onto `main` as one single commit, and the title and the text of your pull request become what people read there later. So several people who work together send a pull request each, and everybody is the author of their own.

You only wait for what your change can break. `tools/what_changed.sh` decides that:

- **Always:** ruff, the kinds of values (basedpyright), the workflows themselves (zizmor), the Python tests that don't draw anything, and your commits. You can check your commits yourself with `python3 tools/commits.py origin/main`. No AI may be named as an author, and our name has to be complete: Afterlight Engineering or Afterlight Studio.
- **When you change the page:** its tests, and whether the built page matches its source.
- **When you change a library:** whether the list of licences is complete, and whether anybody knows of a hole in one that we ship.
- **When you change anything that runs:** all tests on a Mac, including the ones that draw and the ones that try to get out of the locked box. Four Macs share them. If one stays "queued" for a long time, GitHub has no Mac free at the moment. That's not your fault.
- **When you change the app or anything it shows:** the app's own tests on two more Macs, on Windows and on Linux. They don't open a window. The installer for Windows and the package for Linux are made, installed, tried and removed again, too. You can run them yourself with `npm ci && node node_modules/electron/install.js && npm test` in `desktop`.
- **And all tests on Linux and on Windows,** for the same changes, on four more computers each. If you change `engine/box_windows.py` or `system.py` and have Windows yourself, `tests/test_box.py` and `tests/test_windows.py` tell you the most, and sooner.
- **When you change code:** GitHub's own search for security holes. It reports what it finds, but it doesn't block the merge.

Once a week we run all of it on `main`, because GitHub's computers change even when our code doesn't. Once a week and after every release, `tools/from_zero.sh` also installs the published version on a Mac that has never seen Open Maker, draws something and removes it again.

## New code is checked strictly, old code step by step

When basedpyright came, it found 192 places in the code that was there. They stand in `.basedpyright/baseline.json`, and only what is new stops a pull request. So nothing new comes in, and nobody has to mend everything at once. If you change an old place, please mend it, and run `uv run basedpyright --writebaseline`: that list may only get shorter. The same holds for `OWN` in `tests/test_standard.py` and for what `web/knip.json` leaves out.

[AGENTS.md](AGENTS.md) has the rules that the tests hold: what comes from outside, what is kept, and what somebody allows. They hold for people, too.

## What we look for

- **Does it work for someone who has only read the README?**
- **Is there a test that fails without your change?** This matters most in `engine/box.py`, `plugins.py` and `server.py`.
- **Is it in plain words?** On the page, in error messages and in comments, we use short sentences that say what's happening and what to do next.
- **Does it respect people's privacy?** We don't collect statistics, and nothing is sent unless someone clicks something that says so.
- **No weapons, and no parts of weapons,** neither as an example nor as a plugin.

Did an AI help you? That's fine, it helped us too. Say so in the pull request, read every line yourself, and take responsibility for it. That's also why we don't name an AI as the author of a commit, nor at the end of a pull request, where some programs write it by themselves.

## Making a release

This part is for the few of us who can publish. `main` only accepts pull requests, so a release starts with one. Describe what's new in CHANGELOG.md, under the new number, and let `uv run python tools/release.py 0.2.0 --number` write that number into the code.

Once that's on `main`, the release itself is one command: `uv run python tools/release.py 0.2.0 --run <run> --tried <checksum> --tried-linux <checksum> --what "What is new, in a sentence"`. The run is the one on GitHub that made the installer for Windows and the package for Linux, and the checksums are those of the two files that somebody tried. It tests whatever GitHub hasn't tested for exactly these files already, builds and signs everything, and installs the result once in a separate folder. It doesn't publish anything. At the end it tells you how to do that. Once it's published, GitHub puts the same number on npm by itself, for `npx open-maker`. It takes that small package out of the archive that was signed.

## Your rights and ours

By sending a change you say that it is yours to give, and you agree to two things:

1. **Everybody gets it under Open Maker's own terms:** the [AGPL-3.0](LICENSE), with [the permissions that come on top](PERMISSIONS.md).
2. **We may also use it and pass it on under other terms.** “We” is Opus Aether Private Limited, trading as Afterlight Engineering. That covers our own apps and our web version, licences for companies that can't use the AGPL, and another open licence later. You give us this right for good, for the whole world and free of charge, together with any patents of yours that your change needs, and we may pass it on to others.

Your change stays yours. You keep your copyright and may use it elsewhere in any way you like. What people have received under the AGPL stays under the AGPL, whatever we do.

**You agree by ticking the last box of your pull request:** “It is mine to give”. A check called *Your rights and ours* stays red until you do, and turns green by itself once you save the text. If your pull request has no such box, the check says which line to add.

### Why we ask for the second point

Many open projects don’t ask for it, so here is why we do.

- **Open Maker is paid for by things we sell:** our apps, our web version, and licences for companies whose rules don't let them use the AGPL. Without this right we couldn't put your change into them, and we would have to keep a version of Open Maker without it.
- **We could change the licence one day,** for example to a more permissive open one. Without this right we would have to find and ask everybody who ever sent a change, or take their work out.
- **It is not a transfer.** Your copyright stays yours, and you may do with your change whatever you like, also give it to somebody else.
- **What is out stays out.** Every version that people received under the AGPL stays under the AGPL for them. Nothing we do takes that back.

Have a question about it, or does your employer have to agree first? Ask us before you send the change: hello@afterlight.engineering.
