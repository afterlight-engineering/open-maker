# Limiting one slider by another

This plate needs at least 2 mm of material between the centred hole and each side. Its radius must stay below half the width by at least 2 mm. A fixed maximum of 15 mm keeps the hole clear of the ends.

```python
from build123d import *

PARAMS = {
    "width": {"kind": "length", "value": 20, "min": 8, "max": 60,
              "step": 1, "label": "Width"},
    "radius": {"kind": "length", "value": 5, "min": 1, "max": 15,
               "step": 0.5, "label": "Hole radius",
               "max_from": "width", "max_factor": 0.5, "max_offset": -2},
}

def build(p):
    return Box(p["width"], 40, 2) - Cylinder(p["radius"], 6)
```

At a width of 20 mm, the largest radius is 8 mm. At 10 mm, it is 3 mm. To narrow the plate to 10 mm, reduce the radius first or choose **Edit linked sizes** in Adjust, enter both values and press **Apply**. Undo and Redo treat them as one edit. The AI can submit both changes in one `resize`.

## What a limit means

The upper bound is the smaller of `max` and `max_factor * p[max_from] + max_offset`.

- `max_from` names one other slider of the same kind. Sliders without a kind count as lengths.
- `max_factor` defaults to 1 and must be positive. `max_offset` defaults to 0 and uses the slider’s units. Both are finite literal numbers.
- A count still takes whole numbers only. Its limit rounds down.
- Every limit checks the same proposed values. A limit never computes a missing size or adjusts another slider. If the limit falls below the minimum, increase the size named by `max_from`.

Open Maker checks both program defaults and edited sizes before drawing. A failed check leaves the saved version unchanged. This check only covers the stated dimensions. It cannot verify the part’s strength or printability.

## Existing designs

Older designs need no changes. New submissions require one `PARAMS` declaration, unique slider names and unique fields within each slider. Saved versions with duplicate entries can still rebuild. Remove duplicates when submitting revised code. Versions of Open Maker that predate these optional fields cannot rebuild programs that use them.
