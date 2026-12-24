# Contributing

You are welcome here, also if this is your first change to somebody else's program.

## Three things that fit into an afternoon

1. **A design to start from.** The designs on the start page come from our server, not from this repository. Yours is a program with two to six sizes that every size in its range can build. Post it in [Discussions](https://github.com/afterlight-engineering/open-maker/discussions) with a picture. Before one goes on the list, `tools/our_designs.py` draws it and looks whether it prints.
2. **An agent.** If yours speaks the Agent Client Protocol, add a small file to [`ai/agents`](open_maker/ai/agents): its name, how it is started, how one gets it. It has to ask before it does something of its own, or start without its own tools. Try it with three designs, and say in the pull request which model you used.
3. **A plugin for the list.** An entry in [`marketplace.json`](open_maker/marketplace/.claude-plugin/marketplace.json), with one exact commit. Say in its `metadata` which pages to take, and in at most 14 plain words what it does and what of it doesn't work here. We read these pages before it appears, and draw the same wish with it and without it: what was different goes into `tried`. One that can do nothing here yet, because it needs KiCad or a slicer, waits until it can.

For anything larger, open an issue first, so that nobody works in vain.

## How it is built

| Folder | Does | Knows nothing of |
| --- | --- | --- |
| `open_maker/engine` | Draws a program in the locked box, gives back a closed solid | AIs, pages, folders |
| `open_maker/parts` | A design in several parts: how they come apart, whether they fit, how they lie on the bed. See [docs/parts.md](docs/parts.md) | How anything is drawn |
| `open_maker/engine/box_windows.py`, `system.py` | What Windows does in its own way: the walls of the box, and locks, processes and paths | Everything else |
| `open_maker/box` | The one file that runs a design's program. Put nothing beside it | Everything else |
| `open_maker/box_reading` | The programs that read somebody's PDF or 3D file, in a box of their own (`engine/reading.py`) | Everything else |
| `open_maker/ai` | One small file for each way to an AI, and one with the facts for each agent in `agents`. All get the same instructions and tools | The page |
| `open_maker/connect.py`, `mcp_server.py` | The other way round: an agent that somebody sits in uses Open Maker's tools. Where each agent keeps its settings stands in one table | How anything is drawn |
| `open_maker/turn.py` | One message: the tools an AI has here, and the limits it can't change | Which AI it is |
| `open_maker/brought.py`, `folder_for_ai.py` | What a person brings along, all limits for it, and how far an AI may read in it | Which AI it is |
| `open_maker/designs.py`, `folder.py`, `plugins.py`, `settings.py` | Plain files on this computer | |
| `open_maker/github.py`, `jobs.py` | Fetches a plugin's files and compares them with their commit; says how far each one is | What is in them |
| `open_maker/filaments` | The colours of real filaments, finding one, and the tool for it. `tools/filaments.py` writes its file, and [docs/filaments.md](docs/filaments.md) says how good it is | How anything is drawn |
| `open_maker/server.py` | The page and its few addresses, for this computer alone | |
| `web` | The page, in React and three.js. It is built into `open_maker/page`. `src/shell` is the window: the list, its pages, the settings. `src/bring` is the plus: its menu, the cards, the commands. All sizes stand in `src/sizes.css`. `src/atwork` is what one sees while something is being made: it moves and says only what the AI really does. A theme is a small file like those in `src/themes/ready`, and a new colour in a stylesheet is worked out for all of them in `src/themes/work-out.ts` | How anything is drawn |
| `desktop` | The app: a window around Open Maker, which installs it like everybody does. Its [README](desktop/README.md) says more | Everything in the window |
| `install.sh`, `start`, `open_maker/updates.py` | Installing and updating. No shell script here deletes anything, and a test looks after that | Designs |

## Work on it

```sh
uv sync --group dev                 # once
uv run pytest                       # the tests; they reach no AI and no internet
uv run ruff check .
./start                             # Open Maker itself. On Windows: start.cmd
```

The page, in a second window while Open Maker runs. This needs [Node](https://nodejs.org) 22 or newer:

```sh
cd web
npm ci
npm run dev                         # http://127.0.0.1:5173
npm run typecheck && npm run lint && npm test
npm run build                       # before you commit: the built page belongs to the repository
```

A release is one command, `uv run python tools/release.py 0.2.0 --what "What is new, in a sentence"`. It tests, builds, signs, and installs the result once in a folder of its own. It publishes nothing: that is a step of its own, for the few who may.

## What GitHub looks at

Everything is checked in your pull request, and it can be merged once **All checks** is green. That takes a few minutes. After the merge nothing runs a second time, so your branch has to contain the newest `main`: if it doesn't, press *Update branch* on the page of your pull request.

You only wait for what your change can break. `tools/what_changed.sh` decides that:

- **Always:** ruff, the Python tests that don't draw anything, and your commits. You can check your commits yourself with `python3 tools/commits.py origin/main`. No AI may be named as an author, and our name has to be complete: Afterlight Engineering or Afterlight Studio.
- **When you change the page:** its tests, and whether the built page matches its source.
- **When you change a library:** whether the list of licences is complete.
- **When you change anything that runs:** all tests on a Mac, including the ones that draw and the ones that try to get out of the locked box. Four Macs share them. If one stays "queued" for a long time, GitHub has no Mac free at the moment. That's not your fault.
- **Nothing runs on Windows there yet.** If you change `engine/box_windows.py` or `system.py`, run the tests on a computer with Windows, `tests/test_box.py` and `tests/test_windows.py` above all.
- **When you change code:** GitHub's own search for security holes. It reports what it finds, but it doesn't block the merge.

Once a week we run all of it on `main`, because GitHub's computers change even when our code doesn't. Once a week and after every release, `tools/from_zero.sh` also installs the published version on a Mac that has never seen Open Maker, draws something and removes it again.

If you add or change a library, run `uv run python tools/third_party.py`, too. It writes the list of licences.

## What we look at

- **Does it work for somebody who only read the README?**
- **Is there a test that fails without your change?** Above all in `engine/box.py`, `plugins.py` and `server.py`.
- **Plain words.** On the page, in errors and in comments: short sentences that say what happens and what to do next.
- **Nothing is counted and nothing is sent,** unless the person pressed something that says so.
- **No weapons and no parts of weapons,** neither as an example nor as a plugin.

Did an AI help you? Fine, it helped us too. Say so in the pull request, read every line yourself, and answer for it. That is why it isn't named as an author in a commit.

## Your rights and ours

By sending a change you say that it is yours to give. You agree that everybody gets it here under the [LICENSE.md](LICENSE.md), and that Opus Aether Private Limited, trading as Afterlight Engineering, may also use it in its own service and apps, and include it in the licences that it sells to businesses. You keep your rights to it.
