# A design in several parts

A program may give back a `dict`, each part with its name: `{"Box": box, "Lid": {"shape": lid, "lies_on": "top", "opens": {"up": 40}}}`. An AI gets that right the first time. A label on a build123d `Compound` is lost as soon as a part is cut or joined, and a key is not.

- Each part is drawn where it sits when everything is put together, and has to be closed by itself. `lies_on` is the side that lies on the bed. `opens` is a direction with millimetres, or `{"turn": 110, "round": [(x, y, z), (x, y, z)]}` with two points on the hinge. One shape goes on as before.
- `on` names the part that carries this one, so it goes along. `bends` is a joint that stays where one leaves it: `{"round": [(x, y, z), (x, y, z)], "from": -30, "to": 70, "at": 10, "label": "Lower arm"}`, in degrees from how it is drawn. The page gets these numbers and nothing else, and turns the parts with them (`posesOf` in `web/src/parts/pose.ts`, `posed` in `parts/apart.py`). When somebody pulls the parts apart, the joints first go straight. `check` looks at each joint at both of its ends, the others as they stand at first.
- When somebody makes the whole design larger, `open_maker/edits/shape.py` multiplies every length in `opens` and `bends`, in the box, after `build(p)`. Degrees stay as they are. So `version.json` always says where a joint is in the shape beside it.
- `part.stl` holds all parts one after the other, and `version.json` says which triangles are whose. An older Open Maker opens such a design as a whole.
- What a program says about its parts is read in `parts/named.py`, and nothing of it is believed unread: only names, numbers and a few words come through.
- `open_maker/parts` measures with straight lines through the meshes: which way a part comes off and in which order, where two are in the same place, and how much air is between them. 0.2 to 0.4 mm on every side is good. It knows only the ways along x, y and z, so a thread or a snap takes the way with the least in it.
- The 3MF has each part as an object with its name. What doesn't fit on the bed lies beside it. The bed is `BED_MM` in `checks.py`, and a parameter everywhere else. The STEP file has each part as a product with its name.
- `web/src/parts` is the page's side: `useParts` knows what is hidden, lit, open and apart, `Several` puts the parts there, `PartsCard` is the list. All parts share the corners of the whole on the graphics card (`each.ts`), so the design moves along with a slider as one in one part does.
- Our own designs in several parts stand in the signed list under `in_parts`, which an Open Maker without parts doesn't read.

# Several pieces in one print

A shape may also be several solids, with no names: a lid on its hinge, a chain, four feet. `Compound([box, lid])` or a list is enough. `open_maker/pieces.py` counts them and measures the air between them where it is narrowest: from straight lines through all of them to the nearest places, and from there back and forth between both surfaces. It warns about three things only: a piece that nothing carries, a crumb that nobody meant, and air that is too narrow to come free (less than 0.35 mm). A hinge that is stuck is one piece with a pin in it that has narrow air on both sides, along two axes. `tests/hinges` has four boxes that an AI drew for the same sentence, one of them stuck.
