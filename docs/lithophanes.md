# Lithophanes

A lithophane is a photo pressed into a thin panel: thick where the photo is dark, thin where it is light. Lit from behind, the photo shows. Open Maker makes the panel itself, from the photo, and a design only says where it stands and how big it is.

## What is there

- **The photo's brightness** comes out of the locked box like everything else that is read (`reading.grey`). On a Mac `sips` makes the photo smaller and writes it as a BMP, on Windows `box_reading/photo.py` does. The BMP is a plain list of pixels, read without any library. The middle of the photo is taken, as wide as the panel's window, and a photo that the camera marked as turned is turned first.
- **The panel** is made in `open_maker/relief.py`, from those numbers alone: dark is thick, light is thin, along a straight line between them, as LithophaneMaker does. It is a closed mesh, made in a twentieth of a second.
- It stands where a design draws it: **the light at the origin, the picture towards -Y**, seen from -Y. Curved, it goes round the light. Flat, its smooth back stands `distance` in front of it. Its foot is at `z`.
- A strip at its foot and at each end keeps the full thickness, for the slot that holds it. So its outside is exactly that of a plain panel of the full thickness, whatever the photo is.
- **The strips are as wide as on our printed lamps**, whose generator measures them in whole steps of a 0.2 mm grid: 2.598 mm at each end and 5.991 mm at the foot of the small lamp, 2.598 and 6.000 of the medium one. So the picture one sees is exactly as big: 115.06 by 90.26 mm (1.2747 wide by high) and 151.88 by 119.00 mm (1.2763). A photo prepared for those lamps fits without being stretched.
- **How fine:** a point every 0.25 mm in the picture, LithophaneMaker's own grid. Between the strip and the picture is one such step. The strips only have as many points as their curve needs. The small lamp's panel has 355,252 triangles (17.8 MB as an STL) and the medium one 607,018 (30.4 MB). It is made outside the box, so the box's 25 MB doesn't apply to it. A larger panel gets its points further apart, so that it stays near 700,000.
- **The seam:** a slicer starts each layer somewhere, and leaves a small mark there. On our lamps it goes on the end at the viewer's left, which sits in the slot. `Lithophane.seam()` says how many triangles that end has, and they come first, so that whoever writes a 3MF can paint them (`paint_seam`). Nothing is painted here.

Compared with the generator behind our printed lamps (0.2 mm, Pillow), the same photo came out 0.007 to 0.031 mm apart on average, on a 0.3 mm grid with the strips not yet measured that way. At sharp edges in the photo it can be up to 1.2 mm, where the two programs make the photo smaller in their own ways.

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

The photo is chosen like a size, with a new kind in `PARAMS`:

```python
"photo": {"label": "Photo", "lithophane": "Lithophane"}  # which part it goes into
```

It is kept like a text that only picks: the number of one of My lithophanes (twelve letters of 0-9 and a-f), or "" for none. `build(p)` never gets it. Two photos may not go into the same part, and the part has to say its `relief`.

The page shows it as **My lithophanes**: the photos that the person has made lithophanes of, each as a small lit picture, and a button to add one. A photo is cropped to the window of the panel, and the person sees it lit before it is kept. The photos lie in a folder beside the designs, so the next design can take the same one.

Still to do: the page's chooser and *My lithophanes*, and the photo's own filament (a lithophane is always white).

| File | What |
| --- | --- |
| `open_maker/engine/reading.py` | `grey`: the photo's brightness, out of the box |
| `open_maker/box_reading/photo.py` | The same on Windows, with `bmp` |
| `open_maker/relief.py` | `lithophane` checks what a design says; `triangles` makes the closed panel |
| `open_maker/engine/native.py` | `_with_photos`: the photo's panel in place of the part's shape |
| `tests/test_lithophane_part.py` | The photo in PARAMS, `relief` on a part, the panel in its place without the box, shown, checked and saved |
| `tests/test_relief.py`, `tests/test_windows.py` | Closed, thick and thin, upright and not mirrored, in the place of the plain band, as big as on our lamps, the seam's end first, refused in plain words |
| `tests/test_stl.py` | STL written and read all at once, with the same bytes and numbers as one by one |
