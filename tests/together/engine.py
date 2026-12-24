# ruff: noqa: F405
"""A small engine to look at, in twelve parts: many that go in from all sides, and two pairs of equal ones."""

from build123d import *  # noqa: F403

PARAMS = {"room": {"value": 0.3, "min": 0.2, "max": 0.5, "step": 0.1, "label": "Room between the parts"}}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def along_x(radius, begins, ends, z=30, y=0):
    return Pos(begins, y, z) * Rot(0, 90, 0) * Cylinder(radius, ends - begins, align=LOW)


def build(p):
    air = p["room"]
    screws = [Pos(x, y, 0) for x in (-30, 30) for y in (-15, 15)]

    pan = Pos(0, 0, 0) * Box(70, 40, 14, align=LOW) - Pos(0, 0, 3) * Box(50, 30, 11, align=LOW)
    block = Pos(0, 0, 14) * Box(70, 40, 60, align=LOW) - along_x(12 + air, -35, 35)
    head = Pos(0, 0, 74) * Box(70, 40, 12, align=LOW)
    for x in (-30, 30):
        pan += Pos(x, 0, 14) * Cylinder(2.5, 3, align=LOW)
        block -= Pos(x, 0, 14) * Cylinder(2.5 + air, 4, align=LOW)
    for x in (-18, 18):
        block -= Pos(x, 0, 30) * Cylinder(10 + air, 44, align=LOW)
        head -= Pos(x, 11, 74) * Cylinder(3 + air, 12, align=LOW)
    for at in screws:
        block -= at * Pos(0, 0, 52) * Cylinder(1.3, 22, align=LOW)
        head -= at * Pos(0, 0, 74) * Cylinder(1.7, 12, align=LOW)

    crank = along_x(4, -52, -26) + along_x(4, -10, 10) + along_x(4, 26, 52)
    for x, up in ((-18, 6), (18, -6)):
        crank += along_x(12, x - 8, x - 4) + along_x(12, x + 4, x + 8) + along_x(3, x - 4, x + 4, 30 + up)

    def piston(x, up):
        foot = 33 + up + air
        return Pos(x, 0, foot + 18) * Cylinder(10, 12, align=LOW) + Pos(x, 0, foot) * Box(5, 6, 19, align=LOW)

    def plug(x):
        return Pos(x, 11, 76) * Cylinder(3, 10, align=LOW) + Pos(x, 11, 86) * extrude(RegularPolygon(5, 6), 5) + Pos(x, 11, 91) * Cylinder(2, 8, align=LOW)

    cover = Pos(0, -9, 86) * Box(64, 18, 12, align=LOW)
    front = along_x(18, -39, -35) + along_x(12, -35, -31) - along_x(4 + air, -39, -31)
    flywheel = along_x(22, 36, 44) - along_x(4 + air, 36, 44)
    fan = along_x(7, -48, -41) - along_x(4 + air, -48, -41)
    for turn in range(4):
        fan += Pos(-46, 0, 30) * Rot(90 * turn, 0, 0) * Pos(0, 0, 13) * Rot(0, 0, 30) * Box(2, 9, 14)

    return {
        "Pan": pan, "Block": block, "Crankshaft": {"shape": crank, "lies_on": "left"}, "Piston 1": piston(-18, 6), "Piston 2": piston(18, -6),
        "Head": head, "Plug 1": plug(-18), "Plug 2": plug(18), "Cover": cover, "Front": {"shape": front, "lies_on": "left"}, "Flywheel": {"shape": flywheel, "lies_on": "right"}, "Fan": {"shape": fan, "lies_on": "left"},
    }
