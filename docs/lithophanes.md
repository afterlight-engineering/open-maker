# Lithophanes

A lithophane is a photo pressed into a thin panel: thick where the photo is dark, thin where it is light. Lit from behind, the photo shows. Open Maker makes the panel itself, from the photo, and a design only says where it stands and how big it is.

## What is there

- **The photo's brightness** comes out of the locked box like everything else that is read (`reading.grey`). On a Mac `sips` makes the photo smaller and writes it as a BMP, on Windows `box_reading/photo.py` does. The BMP is a plain list of pixels, read without any library. The middle of the photo is taken, as wide as the panel's window, and a photo that the camera marked as turned is turned first.
- **The panel** is made in `open_maker/relief.py`, from those numbers alone: dark is thick, light is thin, along a straight line between them, as LithophaneMaker does. It is a closed mesh, made in a twentieth of a second.
- It stands where a design draws it: **the light at the origin, the picture towards -Y**, seen from -Y. Curved, it goes round the light. Flat, its smooth back stands `distance` in front of it. Its foot is at `z`.
- A strip at its foot and at each end keeps the full thickness, for the slot that holds it. So its outside is exactly that of a plain panel of the full thickness, whatever the photo is.
- **How fine:** a point every 0.3 mm. A 0.4 mm nozzle draws no finer. The small lamp's panel has 260,000 triangles and the medium one 441,000, under the 25 MB of an STL that the box allows. A larger panel gets its points further apart, so that it stays under 450,000.

Compared with the generator behind our printed lamps (0.2 mm, Pillow), the same photo comes out 0.04 mm apart on average. At sharp edges in the photo it can be up to 1.2 mm, where the two programs make the photo smaller in their own ways.

## How a design will use it (not built yet)

A design gives the part that the photo goes into, and says so:

```python
"Lithophane": {
    "shape": plain_band,  # what is shown until there is a photo, and in a print check without one
    "on": "Lamp base",
    "relief": {"style": "curved", "inner_radius": 76.554, "arc": 90, "height": 96.25, "thin": 0.8, "thick": 3.0, "z": 8.0},
}
```

`relief` is checked by `relief.lithophane`. When the person has chosen a photo, its panel takes the place of `shape`: in the view, in the print check, in the files and in the steps. The program never sees the photo, and a new photo draws nothing in the box.

The photo is chosen like a size, with a new kind in `PARAMS`:

```python
"photo": {"label": "Photo", "lithophane": "Lithophane"}  # which part it goes into
```

The page shows it as **My lithophanes**: the photos that the person has made lithophanes of, each as a small lit picture, and a button to add one. A photo is cropped to the window of the panel, and the person sees it lit before it is kept. The photos lie in a folder beside the designs, so the next design can take the same one.

Still to do, in this order: the part key and the `PARAMS` kind (`parts/named.py`, `engine/program.py`), putting the panel in place of `shape` (`designs.py`, where a version is written), the page's chooser and *My lithophanes*, and the photo's own filament (a lithophane is always white).

| File | What |
| --- | --- |
| `open_maker/engine/reading.py` | `grey`: the photo's brightness, out of the box |
| `open_maker/box_reading/photo.py` | The same on Windows, with `bmp` |
| `open_maker/relief.py` | `lithophane` checks what a design says; `triangles` makes the closed panel |
| `tests/test_relief.py`, `tests/test_windows.py` | Closed, thick and thin, upright and not mirrored, in the place of the plain band, refused in plain words |
