from build123d import *
import math

PARAMS = {
    "width": {"value": 80, "min": 60, "max": 160, "step": 1, "label": "Width"},
    "depth": {"value": 50, "min": 35, "max": 110, "step": 1, "label": "Depth"},
    "height": {"value": 30, "min": 28, "max": 70, "step": 1, "label": "Height, closed"},
    "wall": {"value": 2, "min": 1.6, "max": 3, "step": 0.2, "label": "Wall"},
    "gap": {"value": 0.5, "min": 0.4, "max": 0.7, "step": 0.05, "label": "Hinge gap"},
}

R = 6.0      # outside corner radius
KR = 4.0     # knuckle radius
E = 4.6      # hinge axis to each back wall
CONE = 2.7   # cone pin radius and length
STEP = 4.0   # the base rim is this far above the axis, the lid rim below


def shell(w, d, h, t, yc):
    outer = extrude(Pos(0, yc, 0) * RectangleRounded(w, d, R), amount=h)
    outer = chamfer(outer.faces().sort_by(Axis.Z)[0].edges(), 1.0)
    inner = extrude(Pos(0, yc, t) * RectangleRounded(w - 2 * t, d - 2 * t, R - t), amount=h)
    return outer - inner


def prism(points, x0, length):
    plane = Plane(origin=(x0, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    face = make_face(Polyline(*[plane.from_local_coords((a, b, 0)) for a, b in points], close=True))
    return extrude(face, amount=length, dir=(1, 0, 0))


def xcyl(x0, length, z):
    return Plane(origin=(x0, 0, z), x_dir=(0, 1, 0), z_dir=(1, 0, 0)) * Cylinder(
        KR, length, align=(Align.CENTER, Align.CENTER, Align.MIN))


def xcone(x0, side, z, r1, r2, length):
    return Plane(origin=(x0, 0, z), x_dir=(0, 1, 0), z_dir=(side, 0, 0)) * Cone(
        r1, r2, length, align=(Align.CENTER, Align.CENTER, Align.MIN))


def build(p):
    w, d, h, t, g = p["width"], p["depth"], p["height"], p["wall"], p["gap"]
    ax = h / 2                 # both halves lie open, the axis is at half height
    base_h = ax + STEP
    lid_h = ax - STEP - 0.2    # 0.2 of air between the rims
    yb = E + d / 2
    yl = -yb

    base = shell(w, d, base_h, t, yb)
    lid = shell(w, d, lid_h, t, yl)

    # thumb lip on the front of the lid, 45 degrees underneath
    yf = -E - d
    lip = prism([(yf + 0.8, lid_h), (yf - 3, lid_h), (yf - 3, lid_h - 1.4),
                 (yf + 0.8, lid_h - 5.2)], -11, 22)
    lid = lid + lip

    # diagonal V grooves in the lid's top, which lies on the bed
    window = extrude(Pos(0, yl, 0) * RectangleRounded(w - 14, d - 14, 3), amount=1)
    reach = (w + d) * 1.5
    n = int((w + d) / 2 / 5) + 1
    groove = prism([(-0.7, 0), (0.7, 0), (0, 0.8)], -reach / 2, reach)
    for i in range(-n, n + 1):
        lid = lid - ((Pos(i * 5, yl, 0) * Rot(0, 0, 45) * groove) & window)

    # five knuckles: lid, base, lid, base, lid
    run = w - 2 * R - 4
    k = (run - 4 * g) / 5
    q = KR / math.sqrt(2)
    s = KR * math.sqrt(2)
    o = E + 0.8
    base_arm = [(-q, ax - q), (o, ax - o - s), (o, ax), (0, ax + KR * 0.8), (0, ax)]
    lid_arm = [(q, ax - q), (-o, ax - o - s), (-o, ax - STEP - 0.5),
               (-KR, ax - STEP - 0.5), (-KR, ax), (0, ax)]
    play = g + 0.1
    for i in range(5):
        x0 = -run / 2 + i * (k + g)
        x1 = x0 + k
        if i % 2:
            base = base + (prism(base_arm, x0, k) + xcyl(x0, k, ax))
            base = base + xcone(x1 - 0.01, 1, ax, CONE, 0.4, CONE - 0.4)
            base = base + xcone(x0 + 0.01, -1, ax, CONE, 0.4, CONE - 0.4)
        else:
            kn = prism(lid_arm, x0, k) + xcyl(x0, k, ax)
            m = CONE + play - g
            if i > 0:
                kn = kn - xcone(x0, 1, ax, m, 0.1, m - 0.1)
            if i < 4:
                kn = kn - xcone(x1, -1, ax, m, 0.1, m - 0.1)
            lid = lid + kn

    return Compound(children=[base.solids()[0], lid.solids()[0]])
