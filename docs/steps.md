# How a design is put together

A design in two or more parts has a button in the bar under it, *Put it together*. It opens the steps at the right and a line of time below. Each step moves one part, or a few equal ones, from beside the design to its place. *What you need* lists what to buy, the tools, and each printed part with its filament. The list can be copied, or saved as a text file.

- **An AI writes the steps as plain data,** with the tool `steps`: `{do, parts, from, says, careful, needs}`. `do` is put, slide, press, screw, glue or fasten. A part that is screwed in turns. With fasten no part moves: something bought holds what is there already. `from` is a direction with millimetres, such as `{"up": 40}`, or slanted, `{"along": [0.95, 0.31, 0], "by": 40}`. `needs` are things to buy and tools. The page adds them up.
- **Nothing of it is believed unread** (`open_maker/steps/said.py`). Every part comes in exactly one step, by its name, and all words and numbers have limits. When a part that is there already is in the way of the next one, the steps are kept, and the AI hears which side is freer.
- **If no AI has written any, an order is worked out from the shapes** (`order.py`). The design is taken apart in the mind, one part at a time, so that the rest always hangs together. The other way round is the order. It has no sentences, and one press lets the AI write them.
- **How far away a part begins** is worked out for the version that is shown, clear of everything that is there by then. So it is right for other sizes too.
- **The steps lie in `steps.json` beside their version.** An older Open Maker leaves that file alone. A version without one takes the steps of the last version before it that has some, and says so, with one press to bring them up to date. Parts that are gone are left out, and new ones come at the end.
- **On the page** (`web/src/steps`), `walk.ts` knows where one is and where each part is at that moment. It lives outside of React, so only the line and the 3D view are drawn anew. What is there stands on the table. It is lifted while something comes from below. The eye steps back once, and is calm after that. Only when a part comes in from a side that the eye doesn't see, like a charger into the back of a stand, does it go round to that side (`Walk.faces`, `turned` in `web/src/parts/spread.ts`), and it stays there. Whoever has *Reduce motion* on sees each part at its place at once.

- **What is bought goes in too.** A bought part, such as a light, comes in a step of its own, with a cart beside it and what it is: “Bought part: Battery LED puck light, 71 mm”. Where nobody wrote a step for it, it goes in last, after the printed parts, unless something closes over it. An AI may write its step, at most once, but not the first one.

What it doesn't do: it shows no screws, only the part that they go into. Bought parts are drawn simply, as their program has them, and their fit is not checked. It knows the ways along x, y and z, and a slant only where a part's `opens` names it. It doesn't turn the design over. And it doesn't stop an AI that says something wrong in its sentences.

## What it touches elsewhere

| File | What |
| --- | --- |
| `open_maker/turn.py`, `mcp_server.py` | The tool, for the AI in the window and for agents from outside |
| `open_maker/server.py` | The address `/api/designs/<design>/<number>/steps` |
| `open_maker/ai/instructions.md` | One line on when to use it, and three words on bought things |
| `open_maker/parts/measure.py`, `apart.py` | `Measured.how` keeps what was found out anyway, and `until_clear` has no underscore any more |
| `open_maker/designs.py`, `CONTRIBUTING.md` | One line each, which names the file and the folder |
| `web/src/App.tsx`, `viewer/Stage.tsx` | The button, the list, the line, and what the list needs to know |
| `web/src/parts/useParts.ts`, `Several.tsx` | `walk`: while it is there, it says where the parts are, and not the slider |
| `tests/test_ai.py`, `test_mcp.py` | One tool more |
