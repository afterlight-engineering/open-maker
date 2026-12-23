from build123d import *
import math

PARAMS = {
    "width": {"value": 80, "min": 60, "max": 140, "step": 1, "label": "Width"},
    "depth": {"value": 50, "min": 35, "max": 100, "step": 1, "label": "Depth"},
    "height": {"value": 30, "min": 26, "max": 50, "step": 1, "label": "Height, closed"},
    "lid": {"value": 10, "min": 8, "max": 13, "step": 0.5, "label": "Lid height"},
    "wall": {"value": 2.4, "min": 2, "max": 4, "step": 0.2, "label": "Wall"},
    "gap": {"value": 0.45, "min": 0.3, "max": 0.6, "step": 0.05, "label": "Hinge gap"},
}

CORNER = 6.0     # outside corner radius
R = 4.5          # knuckle radius
D_AX = 5.0       # hinge axis to the back wall
CONE_R = 2.9     # hinge cone at its root
CONE_H = 2.5
COUNT = 5        # knuckles
UP = (Align.CENTER, Align.CENTER, Align.MIN)


def across(x):
    # sketch plane: first axis is Y, second is Z, normal is X
    return Plane(origin=(x, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))


def prism(pts, x, length):
    return extrude(across(x) * Polygon(*pts, align=None), amount=length, dir=(1, 0, 0))


def shell(w, d, h, wall, cy, front):
    body = extrude(RectangleRounded(w, d, CORNER), amount=h)
    body = chamfer(body.faces().sort_by(Axis.Z)[0].edges(), 0.8)
    # flutes on the front and both sides
    spots = []
    nx = int((w - 2 * CORNER) / 4)
    for i in range(nx + 1):
        spots.append(((i - nx / 2) * 4, front * (d / 2 + 0.7)))
    ny = int((d - 2 * CORNER) / 4)
    for i in range(ny + 1):
        for s in (-1, 1):
            spots.append((s * (w / 2 + 0.7), (i - ny / 2) * 4))
    flutes = Sketch() + [Pos(x, y) * Circle(1.4) for x, y in spots]
    body -= extrude(flutes, amount=h)
    inner = RectangleRounded(w - 2 * wall, d - 2 * wall, CORNER - wall)
    body -= Pos(0, 0, wall) * extrude(inner, amount=h)
    return Pos(0, cy, 0) * body


def build(p):
    w, d, h, wall, gap = p["width"], p["depth"], p["height"], p["wall"], p["gap"]
    za = h / 2                  # halfway up, so the open lid lies on the bed
    lid_h = p["lid"] - 0.2      # a hair of room where the rims meet
    base_h = h - p["lid"]
    cy = D_AX + d / 2

    base = shell(w, d, base_h, wall, -cy, -1)
    lid = shell(w, d, lid_h, wall, cy, 1)

    k = R * math.sqrt(0.5)
    inside = D_AX + 1.0         # the arms reach 1 mm into the wall
    span = w - 2 * CORNER - 4
    knuckle = (span - (COUNT - 1) * gap) / COUNT
    shift = gap * math.sqrt(2)  # same gap, square to the 45 degree cone

    for i in range(COUNT):
        x = -span / 2 + i * (knuckle + gap)
        if i % 2 == 0:
            low = za - k
            arm = prism([(k, low), (-inside, low - inside - k),
                         (-inside, za), (0, za)], x, knuckle)
        else:
            low = min(za - k, lid_h + 2.2)
            arm = prism([(-k, za - k), (-k, low - 0.01), (inside, low - inside - k),
                         (inside, lid_h), (R, lid_h), (R, za + 0.01), (0, za + 0.01)],
                        x, knuckle)
        arm += across(x) * Pos(0, za, 0) * Cylinder(R, knuckle, align=UP)
        if i > 0:
            deep = CONE_H + 0.6 - gap
            mouth = CONE_R + shift - gap
            arm -= across(x) * Pos(0, za, 0) * Cone(mouth, mouth - deep, deep, align=UP)
        if i < COUNT - 1:
            arm += across(x + knuckle) * Pos(0, za, 0) * Cone(
                CONE_R, CONE_R - CONE_H, CONE_H, align=UP)
        if i % 2 == 0:
            base += arm
        else:
            lid += arm

    # thumb lip on the front of the lid, 45 degrees underneath
    yf = D_AX + d
    lip = prism([(yf - 1, lid_h), (yf + 3.5, lid_h), (yf + 3.5, lid_h - 1.2),
                 (yf - 1, lid_h - 5.7)], -11, 22)
    lip &= Pos(0, yf - 1.5, 0) * extrude(RectangleRounded(22, 10, 3), amount=h)
    lid += lip

    return base + lid
