# Lithophanes

A lithophane is a photo pressed into a thin panel: thick where the photo is dark, thin where it is light. Lit from behind, the photo shows. Open Maker makes the panel itself, from the photo, and a design only says where it stands and how big it is.

## What is there

- **The photo's brightness** comes out of the locked box like everything else that is read (`reading.grey`). On a Mac `sips` makes the photo smaller and writes it as a BMP, on Windows `box_reading/photo.py` does. The BMP is a plain list of pixels, read without any library. The middle of the photo is taken, as wide as the panel's window, and a photo that the camera marked as turned is turned first.
- **The panel** is made in `open_maker/relief.py`, from those numbers alone: dark is thick, light is thin, along a straight line between them, as LithophaneMaker does. It is a closed mesh, made in a twentieth of a second.
- It stands where a design draws it: **the light at the origin, the picture towards -Y**, seen from -Y. Curved, it goes round the light. Flat, its smooth back stands `distance` in front of it. Its foot is at `z`.
- A strip at its foot and at each end keeps the full thickness, for the slot that holds it. So its outside is exactly that of a plain panel of the full thickness, whatever the photo is.
- **The strips are as wide as on our printed lamps**, whose generator measures them in whole steps of a 0.2 mm grid: 2.598 mm at each end and 5.991 mm at the foot of the small lamp, 2.598 and 6.000 of the medium one. So the picture one sees is exactly as big: 115.06 by 90.26 mm (1.2747 wide by high) and 151.88 by 119.00 mm (1.2763). A photo prepared for those lamps fits without being stretched.
- **How fine:** a point every 0.2 mm in the picture, the grid of the generator behind our printed lamps, so each point of the picture is one of its points. Between the strip and the picture is one such step. The strips only have as many points as their curve needs. The small lamp's panel has 552,966 triangles (27.6 MB as an STL) and the medium one 946,796 (47.3 MB), about as many as that generator makes. It is made outside the box, so the box's 25 MB doesn't apply to it. A larger panel gets its points further apart, so that it stays near 1,000,000. Its points are kept to a tenth of a micrometre, far finer than any printer, so that the page has fewer digits to read: 17.8 MB for the small panel and 29.9 MB for the medium one.
- **The seam:** a slicer starts each layer somewhere, and leaves a small mark there. On our lamps it goes on the end at the viewer's left, which sits in the slot. `Lithophane.seam()` says how many triangles that end has, and they come first, so that whoever writes a 3MF can paint them (`paint_seam`). Nothing is painted here.

Compared with the generator behind our printed lamps (0.2 mm, Pillow's Lanczos), the same prepared photo comes out 0.002 mm apart on average for the small lamp and 0.005 mm for the medium one (99 % within 0.024 and 0.077 mm), on the same points. Both make the photo smaller with Lanczos (`lithophanes._sampled`): taking only the four nearest pixels, as before, left out most of a larger photo and made a checked shirt into specks, 0.014 mm apart on average and up to 0.9 mm.

STL files are written and read all at once with numpy, not one triangle at a time: for a medium panel 0.2 s each, instead of 0.4-0.6 s to write and 2-4 s to read.

## How a design uses it

A design gives the part that the photo goes into, and says so:

```python
"Lithophane": {
    "shape": plain_band,  # what is shown until there is a photo, and in a print check without one
    "on": "Lamp base",
    "relief": {"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25, "thin": 0.8, "thick": 3.0, "z": 8.0},
}
```

`relief` is checked by `relief.lithophane`, where the box's word about the parts is read (`parts/named.py`). When the person has chosen a photo, its panel takes the place of `shape` before anything else sees the part (`Native._with_photos`): in the view, in the print check, in the files and in the steps. The program never sees the photo, and a new photo draws nothing in the box: what the box drew is kept, and the panel of each photo, too. Without a photo the part is its `shape`. The STEP file still has the plain `shape`, because the box draws it.

In the print check the photo's face doesn't count as hanging in the air. Where the photo turns dark it steps out, and some of those steps look down steeply. But the face never stands out more than `thick - thin` from where it is thinnest, and up to `LEANS_MM` (3 mm, `checks.py`) a printer lays each layer a little further out on the one below. The check says how much of it leans out, and still counts every other face (`Lithophane.front`, `parts/look.py`).

The photo is chosen like a size, with a new kind in `PARAMS`:

```python
"photo": {"label": "Photo", "lithophane": "Lithophane"}  # which part it goes into
```

It is kept like a text that only picks: the number of one of My lithophanes (twelve letters of 0-9 and a-f), or "" for none. `build(p)` never gets it. Two photos may not go into the same part, a design has at most two (Open Maker makes each panel itself, up to a million triangles), and the part has to say its `relief`.

**Our sample.** Open Maker comes with one lithophane of its own, so that a lamp can be tried before anybody adds a photo: two dogs, a photo of ours (Afterlight Engineering's) that we print in our lamps, under Open Maker's licence like the rest of it (`open_maker/samples/lithophane.jpg`, 1600 pixels wide, without what the camera wrote into it). It comes into *My lithophanes* the first time a panel asks for the list, as `5a3b1e000001`, says `"sample": true`, stands after the person's own, goes into a panel of any kind and is framed as a photo one adds. Taken away, it stays away. A photo in `PARAMS` may start with it: `"start": "sample"`, so a new design opens with a lithophane in it, lit.

**Our lithophane lamp** comes with Open Maker, too, as a product line of ours (`open_maker/lines/lithophane-lamp/`): its program, as it draws the lamps we print and sell, and three pictures of it that we made from that program, under Open Maker's licence like the rest. It stands among our designs on the start page and in Community, first, with its tag *Product line*, without internet and also when designs of ours are turned off in Settings. Opened, it is drawn in the box once, into a new design of one's own, in the colours its program gives. One that nobody changed yet opens again instead of a second.

A lamp is made around its lithophane, so a photo may name the choice that sets how big its panel is: `"sized_by": "size"`, a choice that draws the design anew. That choice then stands with the photo, at the top of Adjust, and each lithophane keeps the size it was made at (`size` in `about.json`): choosing it sets that size again, as one step.

## In the view

- **Shaded smooth.** Each corner of a part that says its `relief` takes the normal of the triangles at it together, unless its own triangle leans more than 75 degrees from that, so the corners of the panel stay sharp (`viewer/solid.ts: smoothen`). Drawn flat, as machined parts are, each of its 0.2 mm triangles showed as a facet. Each triangle's own normal is kept as well (`flat`), for what one points at.
- **No lines over its photo.** Lines are drawn where a shape bends sharply, but a photo rises and falls steeply everywhere: a checked shirt as steeply as the corners of the panel. So no line is drawn between two of its triangles. Its shading shows its corners.
- **Light it**, in the bar under the design when it has a lithophane: the room goes dark, a lamp shines inside, and each lithophane is drawn lit from behind. Each place is as bright as light comes through it, `exp(-k × (thickness - thin))` with k 1.0, 1.15 and 1.45 per mm for red, green and blue, encoded for a screen as the lit pictures of My lithophanes are: thin is near white, 3 mm about a third as bright and a warm brown, as a photo of our printed lamp shows it. Its thickness is how far the place stands in front of the smooth back, so the graphics card needs nothing but its corners (`viewer/glow.ts`). It works while the parts are apart and in Put it together, and by night in **In use** the lithophane is lit the same way.

## My lithophanes

The lithophane comes first in Adjust, above everything else. **Make a lithophane** asks for a photo at once, and it is framed (below). **Choose lithophane** has "Plain" and two rows of My lithophanes, each as it looks lit, the chosen one always among them, and **Open full library** has all of them, to choose, frame again or take away. Then its size, if it says one. A photo is brought the way any picture is, with the same limits (`/api/files`, `brought.py`): made smaller and without place, time and camera. It may be dropped onto it as well. Choosing one draws it at once.

They lie beside the settings, so that the next design can take the same one (`open_maker/lithophanes.py`):

```
<settings>/lithophanes/<id>/photo.jpg      the photo, as Open Maker keeps what is brought
<settings>/lithophanes/<id>/grey.npy       how bright it is, read once in the locked box (reading.whole_grey)
<settings>/lithophanes/<id>/about.json     its name, when it was made, the panel it was made for, and how it is framed
<settings>/lithophanes/<id>/lit.png        what it looks like on that panel with the light on
```

- **The panel it was made for** is kept as lithophane-geometry.v1 says it: `style`, `inner_radius` and `arc_degrees` or `width`, `height`, `thickness` and `min_thickness`. Its framing is kept as parts of the photo, so it fits every panel of the same kind: in a larger lamp the same photo is framed the same way for the larger window. Those of another kind, flat ones for a curved lamp, say "Made for another kind of lamp" and can't be chosen. So a flat lamp later gets its own flat ones. A panel of sizes that aren't saved yet, like a lamp just made medium, is the one drawn with them (`sizes` beside `photo`, `Maker._panel`).
- **Lit** is how light comes through: it fades in the plastic, `exp(-k × (thickness - thin))`, blue first, so thin is bright, and the picture is encoded for a screen as the maker of our lamps does it. It is tinted the warm white of a lamp.
- The photo is only read in the box, once. Framing it is done on its grey numbers.

## Make a lithophane

A photo that is added is framed first (as below, with both on), over the page, and one in the library can be framed again. There are four things to do, and the panel is seen lit beside the photo as they change (`/api/lithophanes/look`, nothing kept). **Generate** makes it and chooses it, **Choose another photo** takes a photo that was just added away again and asks for another, and so does closing it:

- **The frame**: the panel's window over the photo, moved by dragging it or with the arrow keys, and zoomed. It stays on the photo.
- **Fill the sides**: the frame takes all of the photo, a portrait too, and beyond the photo its background goes on: each row as its outermost strip is on average, and each column. That is what we did by hand for our lamps, instead of cutting off the top of the head.
- **Grey background**: what is near white (0.85 or lighter) and reaches the top or a side of the window becomes an even mid-grey. Not from the bottom: there a portrait is the person, and a white shirt that reaches it is no background. White is the thinnest a panel gets, and glares. A white collar inside the photo stays white. Next to that background nothing stays lighter than the grey, so the soft edge round somebody's hair leaves no bright rim. With the sides filled, a coat that reaches the edge of the photo goes on dark beyond it, as we did by hand, and nothing beyond the photo is lighter than the grey, so the rows where a shoulder meets the wall leave no light band.

Both are on at first, and the frame is as large as it can be: the whole photo is in the panel and nothing is cut off, as the generator behind our lamps does (it refuses to cut a photo unless told to). That is how we prepared our clients' photos by hand. A photo without a white background keeps its sides as they were filled.
- **Levels**: what is this dark becomes black, and this light white.

Its framing is kept with it (`framing` in `about.json`: `x`, `y`, `zoom`, `fill`, `grey`, `low`, `high`), and its lit picture made anew for the panel it was framed in, with that size. A photo that was just added is kept as it is framed. One that a version may have already is kept as another lithophane beside it, so that the version stays as it was.

| File | What |
| --- | --- |
| `open_maker/engine/reading.py` | `grey`: the photo's brightness, out of the box |
| `open_maker/box_reading/photo.py` | The same on Windows, with `bmp` |
| `open_maker/relief.py` | `lithophane` checks what a design says; `triangles` makes the closed panel |
| `open_maker/engine/native.py` | `_with_photos`: the photo's panel in place of the part's shape |
| `open_maker/lithophanes.py` | My lithophanes: kept, listed for a panel, lit, and given to the engine |
| `web/src/components/PhotoChoice.tsx` | The photo in Adjust |
| `web/src/components/LithophaneEditor.tsx` | Make a lithophane |
| `web/src/viewer/solid.ts`, `web/src/viewer/geometry.ts` | Shaded smooth, without lines over its photo |
| `web/src/viewer/glow.ts` | Lit from behind: Light it, and In use by night |
| `web/src/viewer/relief.test.ts` | Smooth, no lines, and as bright lit as the lit pictures |
| `tests/test_framing.py` | Framed, filled, grey and levelled in numbers, seen lit, kept |
| `tests/test_lithophanes.py`, `web/src/components/photo.test.tsx` | Kept with their panel and size, fit every panel of their kind, listed with those for another kind of lamp, made first, two rows and the library, added like any picture |
| `tests/test_lithophane_part.py` | The photo in PARAMS, `relief` on a part, the panel in its place without the box, shown, checked and saved |
| `tests/test_relief.py`, `tests/test_windows.py` | Closed, thick and thin, upright and not mirrored, in the place of the plain band, as big as on our lamps, the seam's end first, refused in plain words |
| `open_maker/product_lines.py`, `tests/test_product_lines.py` | Our product lines that come with Open Maker: listed, their pictures, opened as one's own design from their program |
| `tests/test_stl.py` | STL written and read all at once, with the same bytes and numbers as one by one |
