# Push it: when does it slide, and when does it tip?

*Push it* stands in the bar under a design. One takes the design anywhere, with the mouse or a finger, and pushes or pulls it as on a table. It leans, slides, turns, tips and falls, and one press stands it up again. A small label beside the hand says with how many grams one pushes. Arrow keys push at the top, and low down with Shift. Esc or *Done* leads back.

The card says in one sentence what a push does, and what would help. *Ask for it* sends that wish to the AI. When the new version is there, the card says the same push again with its new number. It always says that this is our estimate and not a test. It never says how much a design carries, or that it is safe.

## How it is reckoned

All of it happens in the page, in `web/src/tryit`, without a new package. There are two ways, and they know nothing of each other:

- **The sentence** comes from sums (`tip.ts`). The foot is the outline of what touches the ground. A push `F` at the height `h` moves the spot where the weight `W` presses by `F · h / W`. At the edge of the foot it tips. If `F` is more than the ground holds (0.4 of the weight, for plastic on wood), it slides first.
- **What one sees** is a small simulation of one stiff body on a level ground (`table.ts`). Only its outermost corners can touch the ground. Each is held up, and holds on by friction, 500 times a second. It runs at 0.6 of the real speed, because a real fall takes a third of a second.

`sums.test.ts` compares both. With 6 of 100 less than the sums say, eight shapes stand on two grounds and from five sides. With 6 of 100 more they move. The sums themselves are compared with a cube, a cone and a leaning lamp, reckoned by hand. In the window a cone of 60 × 80 mm in PLA tips with 9 g (by hand 9.1), and a cube of 40 mm slides with 8 g (by hand 8.2).

- **The weight** (`weight.ts`) is a range. A skin of 0.8 to 1.3 mm counts as full, and the inside as 10 to 20 of 100 filled. The density is that of the chosen filament, for each part its own, and plain PLA where nobody says it.
- **Things on it** (`things.ts`): a phone, a plant in soil or pens, where the design has a place for them. A phone stands on its stand by itself, the others come with a press. They fall along as if they held on. In life they slip out sooner.
- **Several parts** (`pieces.ts`) move as one, with their joints as somebody left them. Pulled apart, nobody pushes them.
- **A hand** pulls level and never lifts. It twists a design only when it takes it well beside its middle, for in the picture one always takes it by the side that one sees. The label shows the whole pull: pulled to a corner, a part of it only presses against the friction of the ground.

No printed piece has been weighed or pushed yet. How full it is printed and how smooth the table is are guesses, and the numbers are as good as those.

## For a room

`useTryIt(built, { room, ground, things })`. `ground` is `{ friction }`. Each of the `things` is `{ id, says, grams, centre, corners, firm }`, in mm, z up, with the middle of the design at 0, 0 and the ground at z = 0. `says` is as in "a mug on it". Give the same objects each time, or it begins anew. Whoever gives things also draws them, and lays them down with `moved.piece`, the group around the design. With `things` of its own, a room is offered no phone and no pens. Walls, the edge of a desk and things beside the design don't stop a fall yet.

`saysWeight(weigh(mesh))` is "49 to 80 g", for other places.

## Loose parts

They don't move by themselves, because that is much more code. Against the level ground the outermost corners of a part are enough. Against each other they are not: a lid's rim is hollow, and a box is what lies between its walls. Each part would have to be cut into blocks without hollows, and each pair of blocks looked at in every step. A physics package such as Rapier does that, for one to two megabytes more. `onTable` could then stay for designs in one part.

## What it costs

Shut, nothing. Opening it takes 10 to 80 ms, and a third of a second for a very smooth bowl of 49,000 triangles. Half a second later it looks for places for a phone, pens and a plant, which takes 0.1 to 0.4 seconds, once for each new version. While something moves, the sums take 1 to 4 ms in each picture, and the shadow is drawn anew. Nothing is drawn while nothing moves.

## Files of others that were touched

- `web/src/viewer/View.tsx`: `moved` gives the group around the design away, with the press on it, lets its shadow follow, and hides the lines of the sizes. The eye's step back is a number now (`stands`) and no longer yes or no.
- `web/src/viewer/Stage.tsx`: the button, the card in place of the bar, and the scene inside the picture. *Reset view* rests while one pushes.
- `web/src/App.tsx`: `onAsk`, which sends the wish, and isn't there while something is being made.
