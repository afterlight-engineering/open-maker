from build123d import *
import math

PARAMS = {
    "length": {"value": 80, "min": 60, "max": 140, "step": 1, "label": "Length"},
    "depth": {"value": 50, "min": 35, "max": 100, "step": 1, "label": "Depth"},
    "height": {"value": 30, "min": 26, "max": 60, "step": 1, "label": "Height, closed"},
    "wall": {"value": 2, "min": 1.6, "max": 3, "step": 0.2, "label": "Wall"},
    "gap": {"value": 0.4, "min": 0.3, "max": 0.6, "step": 0.05, "label": "Hinge gap"},
}

LOW = (Align.CENTER, Align.CENTER, Align.MIN)


def prism(x0, width, pts):
    # Profile in Y and Z, pulled along X
    face = make_face(Polyline(*pts, close=True))
    return extrude(Plane.YZ.offset(x0) * face, width)


def shell(length, depth, height, wall, yc):
    outer = extrude(RectangleRounded(length, depth, 6), height)
    outer = chamfer(outer.faces().sort_by(Axis.Z)[0].edges(), 0.8)
    inner = extrude(RectangleRounded(length - 2 * wall, depth - 2 * wall, 6 - wall), height)
    inner = chamfer(inner.faces().sort_by(Axis.Z)[0].edges(), 1)
    return Pos(0, yc, 0) * (outer - Pos(0, 0, wall) * inner)


def build(p):
    L, D, wall, gap = p["length"], p["depth"], p["wall"], p["gap"]
    h = p["height"] / 2          # hinge axis: half the closed height
    r = 4.0                      # knuckle radius
    g = r + gap + 0.1            # axis to each back wall
    base_rim = h + 5
    lid_rim = h - 5.2
    yc = g + D / 2
    k = r / math.sqrt(2)
    low = h - (g + 1) - r * math.sqrt(2)

    base = shell(L, D, base_rim, wall, -yc)
    lid = shell(L, D, lid_rim, wall, yc)

    # Sunk diagonal V stripes on the lid, inside a plain frame
    stripes = Part()
    reach = L + D
    n = int(reach / 2 / 6)
    groove = prism(-reach * 0.75, reach * 1.5, [(-0.7, 0), (0.7, 0), (0, 0.8)])
    for i in range(-n, n + 1):
        stripes += Pos(i * 6, 0, 0) * Rot(0, 0, 45) * groove
    stripes = stripes & extrude(RectangleRounded(L - 12, D - 12, 3), 1)
    lid -= Pos(0, yc, 0) * stripes

    # Hinge: five knuckles, held by cones
    span = L - 20
    w = (span - 4 * gap) / 5
    cone_r, cone_l = 2.8, 2.4
    for i in range(5):
        x0 = -span / 2 + i * (w + gap)
        barrel = Plane.YZ.offset(x0) * Pos(0, h, 0) * Cylinder(r, w, align=LOW)
        if i % 2 == 0:
            web = prism(x0, w, [
                (-g - 1, h + r), (0, h + r), (0, h), (k, h - k), (-g - 1, low)])
            base += barrel + web
        else:
            web = prism(x0, w, [
                (0, h), (r, h), (r, lid_rim), (g + 1, lid_rim),
                (g + 1, low), (-k, h - k)])
            knuckle = barrel + web
            left = Pos(x0, 0, h) * Rot(0, 90, 0) * Cone(cone_r, cone_r - cone_l, cone_l, align=LOW)
            right = Pos(x0 + w, 0, h) * Rot(0, -90, 0) * Cone(cone_r, cone_r - cone_l, cone_l, align=LOW)
            lid += knuckle
            lid -= left
            lid -= right
            base += Pos(-gap, 0, 0) * left
            base += Pos(gap, 0, 0) * right

    # Snap catch at the front of the lid
    f = g + D
    cw = 24
    lid += prism(-cw / 2, cw, [
        (f - 1, lid_rim), (f + 0.3, lid_rim), (f + 0.3, lid_rim + 8),
        (f + 3.2, lid_rim + 8), (f + 3.2, lid_rim + 7.5), (f + 1.7, lid_rim + 6),
        (f + 1.7, lid_rim - 1), (f - 1, lid_rim - 3.7)])
    lid += prism(-6, 12, [
        (f + 0.6, h + 0.0), (f + 0.3, h + 0.3), (f - 0.4, h + 1),
        (f + 0.3, h + 1.7), (f + 0.6, h + 2.0)])
    base -= prism(-6.5, 13, [
        (-f - 0.4, h - 2), (-f + 0.6, h - 1), (-f - 0.4, h)])

    # Two tiny bridges that snap at the first opening
    body = base + lid
    for i in (0, 3):
        xm = -span / 2 + (i + 1) * w + i * gap + gap / 2
        body += Pos(xm, 0, h - 4.8) * Box(gap + 0.4, 0.8, 0.8)
    return body
