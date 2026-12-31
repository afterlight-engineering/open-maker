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

## Recipe 2, revision 1 · Stepped tray

This shallow tray has a 2 mm rim and a raised shelf on the right. The outer height stays at 12 mm as the floor changes. The two cutouts share an edge. Each extends above the box to keep the tray open.

```python
from build123d import *

PARAMS = {
    "floor": {"kind": "length", "label": "Floor", "value": 3, "min": 2, "max": 4, "step": 0.5}
}

def tray(floor, step):
    body = Pos(0, 0, 6) * Box(32, 20, 12)
    for x, bottom in ((-7, floor), (7, floor + step)):
        body = body - Pos(x, 0, bottom + 6) * Box(14, 16, 12)
    return body

def build(p):
    return tray(p["floor"], 1.25)
```

At the default setting, send this to `check` before an edit that must preserve the two levels.

```json
{
  "protect": true,
  "requirements": [
    {"metric": "floor_thickness_z", "x": -7, "y": 0, "min": 2.99, "max": 3.01},
    {"metric": "floor_thickness_z", "x": 7, "y": 0, "min": 4.24, "max": 4.26}
  ]
}
```

Choose a world point in the saved pose. In an assembly give the exact `part` name. The check measures from that part’s lowest plane to the first exit along Z in the final mesh. Later crossings through a lid or a curved neck do not add to the result. The upper limit catches a filled cavity at the chosen point. The check protects only the current message.

Choose locations inside the floor, away from openings, steps and walls. Unsupported points, ambiguous crossings and overly dense groups of candidate faces remain unverified. A raised bottom above feet may miss the lowest plane. The measurement cannot establish a minimum over the entire base, normal wall thickness or an empty cavity above it.

## Recipe 3, revision 1 · Fitted tray with two pockets

Two matching ribs on the cover drop 7 mm into the tray. Each 16 × 20 mm pocket gives its rib 0.3 mm of room on each side. Changing the floor from 2 to 4 mm leaves 3 to 1 mm below the ribs. The plate seats on the rim. A common list of centres places both the cuts and their matching ribs.

```python
from build123d import *

PARAMS = {
    "floor": {"kind": "length", "label": "Floor", "value": 3, "min": 2, "max": 4, "step": 1}
}

def pocket_tray(centres, floor):
    tray = Pos(0, 0, 6) * Box(46, 24, 12)
    cut = Box(16, 20, 12)
    for x in centres:
        tray = tray - Pos(x, 0, floor + 6) * cut
    return tray

def ribbed_cover(centres):
    plate = Pos(0, 0, 1) * Box(46, 24, 2)
    rib = Box(15.4, 19.4, 7)
    for x in centres:
        plate = plate + Pos(x, 0, -3.5) * rib
    return plate

def build(p):
    centres = (-10, 10)
    tray = pocket_tray(centres, p["floor"])
    cover = Pos(0, 0, 12) * ribbed_cover(centres)
    return {"Tray": tray, "Cover": {"shape": cover, "opens": {"up": 16}}}
```

Use this request with `check` before editing. It protects the tray height, free depth at each centre and overall cover height during this message.

```json
{
  "protect": true,
  "requirements": [
    {"metric": "size_z", "part": "Tray", "min": 12, "max": 12},
    {"metric": "pocket_depth_z", "part": "Tray", "x": -10, "y": 0, "min": 8, "max": 10},
    {"metric": "pocket_depth_z", "part": "Tray", "x": 10, "y": 0, "min": 8, "max": 10},
    {"metric": "size_z", "part": "Cover", "min": 9, "max": 9}
  ]
}
```

The depth check starts at the highest Z of the named part in the saved pose. It goes straight down at the requested world point and stops at the first surface, even if a bridge hides the floor. A flush surface has zero depth. A through hole with no bottom or an ambiguous edge gives no measurement. A post taller than the rim changes the reference plane. The check excludes other parts, including the cover itself. Verify placement, side clearances, interference and actual printed fit separately.
