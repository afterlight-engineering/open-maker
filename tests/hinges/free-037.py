from build123d import *
import math

PARAMS = {
    "width": {"value": 80, "min": 56, "max": 140, "step": 1, "label": "Width"},
    "depth": {"value": 50, "min": 36, "max": 100, "step": 1, "label": "Depth"},
    "height": {"value": 30, "min": 26, "max": 60, "step": 1, "label": "Height, closed"},
    "wall": {"value": 2.8, "min": 2.8, "max": 4, "step": 0.2, "label": "Wall"},
    "gap": {"value": 0.5, "min": 0.4, "max": 0.7, "step": 0.05, "label": "Hinge gap"},
}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)
CORNER = 8
R = 4.5          # hinge knuckle radius
CONE = 2.2       # length of the hinge cones
FLOOR = 2.4
LIP = 2.4
TAB = 18


def build(p):
    w, d, h, wall, gap = p["width"], p["depth"], p["height"], p["wall"], p["gap"]
    axis = h / 2                 # the hinge axis is at half height
    rim = axis - 0.1
    off = R + gap                # from the axis to each back wall
    mid = off + d / 2

    def block(y, inset, z0, z1):
        s = RectangleRounded(w - 2 * inset, d - 2 * inset, CORNER - inset)
        return Pos(0, y, z0) * extrude(s, z1 - z0)

    def flutes(y, front, skip):
        z0, z1 = 3, rim - 4
        spots = []
        n = int((w / 2 - CORNER) / 4)
        for i in range(-n, n + 1):
            if abs(i * 4) >= skip:
                spots.append((i * 4, front))
        m = int((d / 2 - CORNER) / 4)
        for i in range(-m, m + 1):
            spots.append((w / 2, y + i * 4))
            spots.append((-w / 2, y + i * 4))
        sunk = 0.7
        rad = 1.6
        out = []
        for x, yy in spots:
            if yy == front:
                yy += (rad - sunk) * (1 if front > 0 else -1)
            else:
                x += (rad - sunk) * (1 if x > 0 else -1)
            out.append(Pos(x, yy, z0) * Cylinder(rad, z1 - z0, align=LOW))
        return out

    def shell(y):
        s = block(y, 0, 0, rim)
        s = chamfer(s.edges().group_by(Axis.Z)[0], 1)
        return s - block(y, wall, FLOOR, rim + 5)

    box = shell(mid) - flutes(mid, off + d, 0)
    lid = shell(-mid) - flutes(-mid, -off - d, TAB / 2 + 1.7)

    # step in the box rim, and the lip on the lid that goes into it
    box -= block(mid, wall / 2, rim - LIP - 0.3, rim + 5)
    lid += block(-mid, wall / 2 + 0.2, rim - 0.5, rim + LIP) - block(-mid, wall, rim - 1, rim + 5)

    # small ridge that clicks into a groove
    ry = -off - d + wall / 2 + 0.4
    rz = rim + 1.4
    lid += Pos(0, ry, rz) * Rot(0, 90, 0) * Cylinder(0.6, 16)
    box -= Pos(0, -ry, h - rz) * Rot(0, 90, 0) * Cylinder(0.8, 18)

    # thumb tab on the lid
    f = -off - d
    tab = Polygon((f + 0.5, rim), (f - 4, rim), (f - 4, rim - 1.5), (f + 0.5, rim - 6.6), align=None)
    lid += Plane.YZ.offset(-TAB / 2) * extrude(tab, TAB, dir=(0, 0, 1))

    # two V-shaped frames on the top of the lid, which lies on the bed
    for inset in (5, 8.5):
        a = extrude(RectangleRounded(w - 2 * inset, d - 2 * inset, 5), 0.9, taper=40)
        b = extrude(RectangleRounded(w - 2 * inset - 3.6, d - 2 * inset - 3.6, 3.2), 0.9, taper=-40)
        lid -= Pos(0, -mid, 0) * (a - b)

    # hinge: five knuckles, the box has 1, 3, 5 and the lid has 2, 4
    total = w * 0.7
    length = (total - 4 * gap) / 5
    q = R / math.sqrt(2)

    def knuckle(x, side):
        web = Polygon(
            (0, -0.3), (side * (off + 0.5), -0.3),
            (side * (off + 0.5), -q - 1.1 * (off + 0.5 + q)),
            (-side * q, -q), align=None)
        k = Pos(x, 0, axis) * Rot(0, 90, 0) * Cylinder(R, length, align=LOW)
        return k + Plane.YZ.offset(x) * (Pos(0, axis) * extrude(web, length, dir=(0, 0, 1)))

    def cone(x, way):
        pl = Plane(origin=(x, 0, axis), x_dir=(0, 1, 0), z_dir=(way, 0, 0))
        return pl * Cone(R - 1.3, 0.8, CONE, align=LOW)

    for i in range(5):
        x = -total / 2 + i * (length + gap)
        if i % 2 == 0:
            k = knuckle(x, 1)
            if i > 0:
                k -= cone(x, 1)
            if i < 4:
                k -= cone(x + length, -1)
            box += k
        else:
            lid += knuckle(x, -1) + cone(x, -1) + cone(x + length, 1)

    return Part() + [box, lid]
