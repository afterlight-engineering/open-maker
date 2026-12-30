# Two mounting bosses and a removable cover

## Recipe 1, revision 1

Keep the functions in the saved program. Each design then carries its own editable copy. Earlier versions rebuild with the dimensions and construction they used at the time. The helper makes a fresh solid inside the normal worker.

```python
from build123d import *

PARAMS = {
    "height": {"kind": "length", "value": 10, "min": 8, "max": 12, "step": 2, "label": "Boss height"},
    "bore": {"kind": "length", "value": 4, "min": 3, "max": 5, "step": 1, "label": "Bore diameter"}
}

def boss(height, bore):
    ring = Cylinder(5, height) - Cylinder(bore / 2, height + 2)
    return Pos(0, 0, height / 2) * ring

def plate(centres, thickness, diameter):
    body = Box(40, 18, thickness)
    drill = Cylinder(diameter / 2, thickness + 2)
    for x in centres:
        body = body - Pos(x, 0, 0) * drill
    return Pos(0, 0, thickness / 2) * body

def build(p):
    centres = (-12, 12)
    h, d = p["height"], p["bore"]
    base = plate(centres, 3, d)
    post = boss(h, d)
    for x in centres:
        base = base + Pos(x, 0, 3) * post
    cover = Pos(0, 0, h + 3) * plate(centres, 2, d + 0.6)
    return {"Base": base, "Cover": {"shape": cover, "opens": {"up": 20}}}
```

The 10 mm posts sit 24 mm apart. A common pair of centres locates both posts and the holes in both plates. The cover touches the posts and lifts straight up. Its holes have 0.3 mm extra space on each side. This example omits fasteners.

## Checking a path before an edit

To keep the default mounting paths clear during an AI edit, call `check` with these limits. Use tolerances that suit the actual part. An assembled check includes the cover. Add `"part": "Base"` to check just the base.

```json
{
  "protect": true,
  "requirements": [
    {"metric": "clear_diameter_z", "x": -12, "y": 0, "min": 3.94, "max": 4.01},
    {"metric": "clear_diameter_z", "x": 12, "y": 0, "min": 3.94, "max": 4.01}
  ]
}
```

The check projects the final triangles onto XY in the saved pose. It measures the diameter of a vertical cylinder centred at the specified world point that clears the entire mesh. A cap or blind bottom blocks the path. A missing part or missing material in one of four directions gives an unresolved result. Part names must match exactly. Only a complete passing set can protect later edits in that message.

The diameter refers to the faceted mesh. It can be slightly smaller than the design diameter. A slot or several separated walls can also leave a clear path. Check roundness, wall thickness, thread form and the fit of actual hardware separately. The check cannot follow a hole that moves with a joint.
