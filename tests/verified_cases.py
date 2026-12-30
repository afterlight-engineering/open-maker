"""Four fixed source programs and edit requests. Geometry is generated only by the locked worker."""

from typing import NamedTuple


class Case(NamedTuple):
    name: str
    program: str
    prompt: str
    slider: str
    target: int
    wrong: dict[str, float]
    metric: str
    part: str = ""


def program(sliders, body):
    params = {
        name: {"value": value, "min": low, "max": high, "step": 1, "label": name.title()}
        for name, (value, low, high) in sliders.items()
    }
    return f"from build123d import *\nPARAMS = {params!r}\n\ndef build(p):\n{body}"


VASE = program(
    {"height": (45, 35, 80)},
    """
    h = p["height"]
    rings = [Pos(0, 0, z*h/4) * Rot(0, 0, z*18) * RegularPolygon(18, 7) for z in range(5)]
    return loft(rings, ruled=True) - Pos(0, 0, h/2 + 2) * Cylinder(13, h)
""",
)
BRACKET = program(
    {"width": (44, 36, 70), "radius": (3, 2, 5)},
    """
    foot = Box(p["width"], 26, 4)
    upright = Pos(0, 11, 10) * Box(p["width"], 4, 22)
    return (foot + upright) - Cylinder(p["radius"], 10)
""",
)
CASE = program(
    {"width": (60, 52, 92), "port": (3, -8, 8), "pitch": (30, 20, 40), "gap": (1, 0, 3)},
    """
    w = p["width"]
    base = Pos(0,0,10)*Box(w,44,20) - Pos(0,0,13)*Box(w-4,40,22)
    for x in [-p["pitch"]/2, p["pitch"]/2]:
        base += Pos(x,0,4)*Cylinder(4,6)
        base -= Pos(x,0,4)*Cylinder(1.5,10)
    base -= Pos(p["port"],-21,11)*Box(10,6,6)
    lid = Pos(0,0,21+p["gap"])*Box(w,44,2)
    lid += Pos(0,0,19+p["gap"])*Box(w-5,39,3)
    return {"Base": base, "Lid": {"shape": lid, "opens": {"up": 30}}}
""",
)
ARM = program(
    {"reach": (24, 15, 50)},
    """
    arm = Pos(p["reach"]/2,0,5)*Box(p["reach"],4,4)
    return {"Foot": Box(12,12,4), "Arm": {"shape": arm, "on": "Foot",
            "bends": {"round": [(0,0,0),(0,0,1)], "from": 0, "to": 120}}}
""",
)

CASES = [
    Case("spiral-vase", VASE, "Set height to 60 mm. Verify finished Z is 60 mm.", "height", 60, {"height": 52}, "size_z"),
    Case(
        "bracket",
        BRACKET,
        "Widen to 55 mm. Keep the 6 mm centre opening at the specified sections.",
        "width",
        55,
        {"width": 55, "radius": 2},
        "size_x",
    ),
    Case(
        "enclosure",
        CASE,
        "Widen the base to 72 mm. Preserve the mount, port and lid gap sections.",
        "width",
        72,
        {"width": 72, "port": 5},
        "size_x",
        "Base",
    ),
    Case(
        "assembly",
        ARM,
        "Set reach to 36 mm. Keep the two parts and 90 degree pose. Verify Arm Y is 36 mm.",
        "reach",
        36,
        {"reach": 30},
        "size_y",
        "Arm",
    ),
]


def sections_for(name):
    """Fixed reference planes. Distinct from the mesh query points used by the replay oracle."""

    def point(axis, u, v, count, edge, at, part="", tol=0.055):
        return {
            "metric": "section",
            "axis": axis,
            "u": u,
            "v": v,
            "count": count,
            "edge": edge,
            "min": at - tol,
            "max": at + tol,
            **({"part": part} if part else {}),
        }

    if name == "bracket":
        return [
            point(axis, *uv, 4, i, at)
            for axis, uv in (("x", (0.037, 1.17)), ("y", (-1.17, 0.037)))
            for i, at in [(1, -3), (2, 3)]
        ]
    if name == "enclosure":
        # Two board mount bores and their four external edges, port, and two sides of the rim gap.
        return [
            *(point("x", 0.031, 4.37, 12, i, at, "Base") for i, at in enumerate([-19, -16.5, -13.5, -11, 11, 13.5, 16.5, 19], 2)),
            point("x", -21.1, 10.31, 4, 1, -2, "Base"),
            point("x", -21.1, 10.31, 4, 2, 8, "Base"),
            point("z", 0.41, 21.3, 2, 1, 20, "Base"),
            point("z", 0.41, 21.3, 2, 0, 21, "Lid"),
        ]
    return []
